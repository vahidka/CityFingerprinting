"""Assemble exact per-city analysis outputs into the Excel export interchange.

No measurements are read from the released reference workbook. City features,
quantiles, finite-node degree/hop joints and pooled distributions are rebuilt
from local CSV output. Expected-hop results must exist or be explicitly computed.
Legacy supplementary sketch experiments are not invented by this adapter.
"""
from collections import Counter
from pathlib import Path
import argparse
import csv
import json
import math
import os

from road_fingerprinting.expected_h import ModelConfig, evaluate_city, isotonic, motif_laws

ROOT=Path(__file__).resolve().parents[1]
PERCENTILES=list(range(10,100,5))+[99]


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    temporary.replace(path)


def analysis_pointer(directory,output):
    """Prefer relocatable references, allowing Windows cross-drive local builds."""
    try:return Path(os.path.relpath(directory,output)).as_posix()
    except ValueError:return str(Path(directory).resolve())


def read_summary(path):
    """Read the leading summary without retaining the full large node payload."""
    decoder=json.JSONDecoder();text=''
    with Path(path).open(encoding='utf-8-sig') as stream:
        while True:
            chunk=stream.read(65536)
            text+=chunk
            location=text.find('"summary"')
            if location>=0:
                start=text.find('{',location)
                try:return decoder.raw_decode(text[start:])[0]
                except json.JSONDecodeError:pass
            if not chunk:raise ValueError(f'Missing or incomplete summary in {path}')


def quantile(counts,percentile):
    population=sum(counts.values())
    if not population:raise ValueError('Cannot calculate a quantile without finite observations')
    rank=(int(percentile)*population+99)//100;cumulative=0
    for value,count in sorted(counts.items()):
        cumulative+=count
        if cumulative>=rank:return value
    raise ValueError('Invalid histogram')


def collect_city(directory,entry):
    directory=Path(directory)
    summary=read_summary(directory/'drive_results.json')
    degree_counts=Counter();hop_counts=Counter();joint=Counter();seen=set();clustering_sum=0.0
    with (directory/'drive_nodes.csv').open(encoding='utf-8-sig',newline='') as stream:
        for row in csv.DictReader(stream):
            identifier=row['osmid']
            if identifier in seen:raise ValueError(f"Duplicate node ID for {entry['slug']}")
            seen.add(identifier)
            degree=int(row['degree']);degree_counts[degree]+=1
            clustering_sum+=float(row['local_clustering'])
            raw_hop=row['minimum_unique_hop']
            if row['status']=='unique':
                if not raw_hop or int(raw_hop)<1:raise ValueError('Unique status lacks a positive minimum hop')
                hop=int(raw_hop);hop_counts[hop]+=1;joint[degree,hop]+=1
            elif raw_hop and int(raw_hop)>0:
                raise ValueError('A nonunique status carries a positive minimum hop')
    n=sum(degree_counts.values());m=summary['edges'];finite=sum(hop_counts.values())
    if n!=summary['nodes'] or sum(k*v for k,v in degree_counts.items())!=2*m:
        raise ValueError(f"Node CSV and graph summary disagree for {entry['slug']}")
    if not finite or finite!=summary['unique_nodes']:
        raise ValueError(f"Finite-hop population and summary disagree for {entry['slug']}")
    coverage=Counter()
    with (directory/'drive_hop_distribution.csv').open(encoding='utf-8-sig',newline='') as stream:
        for row in csv.DictReader(stream):coverage[int(row['hop'])]=int(row['new_unique_nodes'])
    if +coverage!=hop_counts:raise ValueError('Node CSV and hop coverage CSV disagree')
    probabilities={k:value/n for k,value in degree_counts.items()}
    mean_degree=2*m/n;second=sum(k*k*p for k,p in probabilities.items())
    feature={'slug':entry['slug'],'name':entry.get('name',entry['slug']),'nodes':n,'edges':m,
             'degree_counts':{str(k):v for k,v in sorted(degree_counts.items())},
             'degree_probabilities':{str(k):v for k,v in sorted(probabilities.items())},
             'mean_degree':mean_degree,'degree_second_moment':second,
             'degree_variance':second-mean_degree**2,
             'degree_entropy_nats':-sum(p*math.log(p) for p in probabilities.values()),
             'excess_degree_mean':(second-mean_degree)/mean_degree if mean_degree else None,
             'mean_local_clustering_all_nodes':clustering_sum/n,
             'finite_hop_nodes':finite,'finite_hop_mean':sum(k*v for k,v in hop_counts.items())/finite,
             'finite_hop_q99':quantile(hop_counts,99),
             'finite_hop_counts':{str(k):v for k,v in sorted(hop_counts.items())}}
    return feature,joint,summary


def validate_model(model,feature,config):
    if model.get('slug')!=feature['slug'] or model.get('nodes')!=feature['nodes'] or model.get('edges')!=feature['edges']:
        raise ValueError('Expected-hop result belongs to a different city or graph size')
    saved=model.get('model_config')
    requested=vars(config)
    if saved is None or any(saved.get(key)!=value for key,value in requested.items()):
        raise ValueError('Expected-hop result lacks matching particle/seed configuration, recompute it explicitly')
    if not math.isclose(model['experimental_mean_h'],feature['finite_hop_mean'],abs_tol=1e-12):
        raise ValueError('Expected-hop result refers to a different measured hop population')
    cases=model['C_scenarios']
    if [case['assumed_clustering'] for case in cases]!=[.02,.05,.08]:
        raise ValueError('Expected-hop result has different clustering scenarios')
    for case in cases:
        n,law,*_=motif_laws(feature,case['assumed_clustering'])
        saved_law=case['root_motif_law']
        if case['n']!=n or len(saved_law)!=len(law):raise ValueError('Model motif law does not match the degree histogram')
        for row,(s,t,p) in zip(saved_law,law):
            if row['s']!=s or row['t']!=t or not math.isclose(row['probability'],p,abs_tol=1e-12):
                raise ValueError('Model motif law does not match the degree histogram')
        if len(case['curves'])!=config.horizon:raise ValueError('Model horizon mismatch')
    raw=[sum(w*case['curves'][h]['raw_F_h'] for w,case in zip((1,4,1),cases))/6 for h in range(config.horizon)]
    mixed=isotonic(raw,[1e20]+[config.roots]*(config.horizon-1)).tolist()
    if len(model['prior_mixed_cdf'])!=config.horizon or any(not math.isclose(a,b,abs_tol=1e-12) for a,b in zip(mixed,model['prior_mixed_cdf'])):
        raise ValueError('Saved prior CDF mixture is inconsistent')
    if mixed[-1]<=0:raise ValueError('The conditional expected hop is undefined at this horizon')
    mean=config.horizon-sum(mixed[:-1])/mixed[-1]
    if not math.isclose(mean,model['previous_model_expected_h_approx'],abs_tol=1e-12):raise ValueError('Model conditional mean is inconsistent')
    if not math.isclose(mean-feature['finite_hop_mean'],model['difference'],abs_tol=1e-12):raise ValueError('Model difference is inconsistent')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--analysis-dir','--data-dir',dest='analysis_dir',type=Path,default=ROOT/'data/cities')
    parser.add_argument('--manifest',type=Path,default=ROOT/'config/study_manifest.json')
    parser.add_argument('--output-dir','--output',dest='output_dir',type=Path,default=ROOT/'generated/aggregate')
    parser.add_argument('--city',nargs='+',help='Explicit partial selection, otherwise every manifest city is required')
    parser.add_argument('--compute-expected',action='store_true',help='Run the reference model when expected_h.json is missing')
    parser.add_argument('--force-expected',action='store_true',help='Explicitly replace existing model results')
    parser.add_argument('--branches',type=int,default=50000)
    parser.add_argument('--roots',type=int,default=100000)
    parser.add_argument('--horizon',type=int,default=16)
    parser.add_argument('--repeat',type=int,default=2)
    parser.add_argument('--modularity',type=float,default=.95)
    args=parser.parse_args(argv)
    payload=read_json(args.manifest);entries=payload['cities'] if isinstance(payload,dict) else payload
    wanted=set(args.city or []);selected=[entry for entry in entries if not wanted or entry['slug'] in wanted]
    if wanted-{entry['slug'] for entry in selected}:parser.error('Unknown city in the requested partial selection')
    if not selected:parser.error('No city inputs selected')
    config=ModelConfig(args.branches,args.roots,args.horizon,args.repeat,args.modularity);config.validate()
    directories={entry['slug']:args.analysis_dir/entry['slug'] for entry in selected}
    if len(selected)==1 and (args.analysis_dir/'drive_nodes.csv').is_file():
        directories[selected[0]['slug']]=args.analysis_dir
    missing=[]
    for entry in selected:
        directory=directories[entry['slug']]
        for name in ('drive_results.json','drive_nodes.csv','drive_hop_distribution.csv'):
            if not (directory/name).is_file():missing.append(str(directory/name))
        if not (directory/'expected_h.json').is_file() and not (args.compute_expected or args.force_expected):
            missing.append(str(directory/'expected_h.json')+' (or use --compute-expected)')
    if missing:raise FileNotFoundError('Incomplete city inputs\n'+'\n'.join(missing))
    output=args.output_dir.resolve();output.mkdir(parents=True,exist_ok=True)
    features=[];models=[];quantiles=[];manifest=[];joint=Counter();pooled_hops=Counter()
    for entry in selected:
        directory=directories[entry['slug']].resolve()
        feature,city_joint,summary=collect_city(directory,entry)
        path=directory/'expected_h.json'
        if args.force_expected or not path.exists():
            model=evaluate_city(feature,config);write_json(path,model)
        else:model=read_json(path)
        validate_model(model,feature,config)
        features.append(feature);models.append(model);joint.update(city_joint)
        counts={int(k):v for k,v in feature['finite_hop_counts'].items()};pooled_hops.update(counts)
        quantiles.append({'slug':feature['slug'],'city':feature['name'],'nodes':feature['finite_hop_nodes'],
                          'max_hop':max(counts),'hop_quantiles':[quantile(counts,p) for p in PERCENTILES]})
        source=summary.get('source',{})
        manifest.append({**entry,'city':feature['name'],'included':True,'status':'analysis_complete',
                         'boundary_name':entry.get('study_area_name',source.get('boundary_name','Explicit study area')),
                         'download_snapshot':entry.get('snapshot',source.get('requested_osm_snapshot',source.get('source_osm_timestamp'))),
                         'analysis_directory':analysis_pointer(directory,output)})
        print(f"Aggregated {feature['slug']}: {feature['nodes']} nodes, {feature['finite_hop_nodes']} finite hops",flush=True)
    population=sum(pooled_hops.values());pooled_degrees=Counter()
    for (degree,hop),count in joint.items():pooled_degrees[degree]+=count
    if sum(pooled_degrees.values())!=population:raise ValueError('Pooled degree and hop populations differ')
    max_degree=max(pooled_degrees);q99=quantile(pooled_hops,99)
    pooled={'cities':len(features),'population':population,
            'hop_counts':{str(h):pooled_hops[h] for h in range(1,max(pooled_hops)+1)},
            'degree_counts':{str(d):pooled_degrees[d] for d in range(min(1,min(pooled_degrees)),max_degree+1)},
            'hop_3_to_5_percent':100*sum(pooled_hops[h] for h in (3,4,5))/population,
            'degree_3_to_4_percent':100*(pooled_degrees[3]+pooled_degrees[4])/population,
            'pooled_q99':q99,'cumulative_percent_at_hop7':100*sum(n for h,n in pooled_hops.items() if h<=7)/population,
            'displayed_hops':list(range(1,q99+1)),'displayed_degrees':list(range(min(1,min(pooled_degrees)),max_degree+1))}
    errors=[model['difference'] for model in models]
    theory={'model':'previous_degree_and_clustering_edge_triangle_motif_model',
            'assumed_C_prior':'Uniform [0.02,0.08], Simpson quadrature of CDF before conditioning',
            'assumed_Q':config.modularity,'Q_scope':'homogeneous latent communities, no leading local dependence',
            'observed_inputs':['n','m through degree consistency','full degree histogram'],
            'numerical_target':f'model mean conditional on uniqueness by {config.horizon}, used as finite expected hop approximation',
            'experimental_target':'mean minimum uniqueness hop from saved experimental population',
            'branches':config.branches,'roots':config.roots,'horizon':config.horizon,'repeat':config.repeat,
            'hops_used_to_fit_model':False,'cities':models,
            'mean_absolute_error':sum(abs(e) for e in errors)/len(errors),
            'root_mean_squared_error':math.sqrt(sum(e*e for e in errors)/len(errors)),
            'mean_signed_error':sum(errors)/len(errors),
            'maximum_numerical_horizon_difference':max([0]+[model['absolute_change_12_to_16'] for model in models if model.get('absolute_change_12_to_16') is not None])}
    feature_payload={'schema_version':1,'cities_count':len(features),
                     'features_population':'All retained graph vertices, including loops and parallel edges for degree.',
                     'hop_population':'Vertices with finite minimum uniqueness hop. Pooled degree uses this same finite population.',
                     'clustering_definition':'Mean local clustering over all vertices, with loops removed and parallel edges collapsed in the simple projection.',
                     'degree_consistency':'For every city the degree sum equals twice the multigraph edge count.',
                     'cities':features}
    write_json(output/'expected_h_city_features.json',feature_payload)
    write_json(output/'previous_expected_h_all_cities_comparison.json',theory)
    write_json(output/'city_hop_percentiles.json',{'percentiles':PERCENTILES,'quantile_method':'nearest rank: sorted_hops[ceil(p*n/100)-1]','cities':quantiles})
    write_json(output/'pooled_distribution_data.json',pooled)
    write_json(output/'all_cities_drive/city_manifest.json',manifest)
    with (output/'degree_hop_counts.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream);writer.writerow(['degree','minimum_unique_hop','node_count'])
        writer.writerows((degree,hop,count) for (degree,hop),count in sorted(joint.items()))
    write_json(output/'aggregation_status.json',{'city_count':len(features),'manifest_city_count':len(entries),
                                               'complete_manifest':len(features)==len(entries),
                                               'scope':'partial selection' if len(features)!=len(entries) else 'complete manifest',
                                               'all_graph_nodes':sum(f['nodes'] for f in features),'finite_hop_nodes':population,
                                               'model_repeat_is_seed_index':True})
    print(json.dumps({'cities':len(features),'all_nodes':sum(f['nodes'] for f in features),
                      'finite_nodes':population,'output_dir':str(output)},indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())

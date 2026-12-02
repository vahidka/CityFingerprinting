"""Accepted degree and clustering reference approximation.

The unordered edge and triangle recursion and all random sampling operations
match the study implementation. Candidate occupancy assumes independent
pattern types. This omits squares, overlapping neighbourhood dependence,
loops and parallel edges in the reference ensemble, while the empirical
analysis retains those connections. The reported expectation is conditional
on uniqueness by the finite numerical horizon, not an exact city law.
"""
from dataclasses import dataclass
from pathlib import Path
import collections
import json
import math
import time
import zlib
import numpy as np


@dataclass(frozen=True)
class ModelConfig:
    branches: int = 50000
    roots: int = 100000
    horizon: int = 16
    repeat: int = 2
    modularity: float = 0.95

    def validate(self):
        if self.branches<1 or self.roots<2 or self.horizon<1 or self.repeat<0:
            raise ValueError('Invalid particle count, numerical horizon or repeat')
        if not 0<=self.modularity<1:raise ValueError('Modularity must lie in [0,1)')


def multiplicity_penalty(codes):
    rows, width = codes.shape
    penalty = np.zeros(rows)
    for col in range(width):
        count = (codes == codes[:, col, None]).sum(axis=1)
        first = np.ones(rows, dtype=bool) if col == 0 else codes[:, col] != codes[:, col-1]
        for number in range(2, width+1):
            penalty[first & (count == number)] += math.lgamma(number+1)
    return penalty


def draw_types(rng, count, law, edge_ids, edge_logs, triangle_ids, triangle_logs):
    probabilities = np.array([prob for a,b,prob in law], dtype=float)
    probabilities /= probabilities.sum()
    roles = rng.choice(len(law), size=count, p=probabilities)
    output_ids = np.empty(count, dtype=np.int64)
    output_logs = np.empty(count)
    offset = 0
    for role_index, (a,b,_) in enumerate(law):
        rows = np.flatnonzero(roles == role_index)
        if not len(rows):
            continue
        log_probability = np.full(len(rows), math.log(probabilities[role_index]))
        key_parts = []
        if a:
            sampled = rng.integers(len(edge_ids), size=(len(rows),a))
            singles = np.sort(edge_ids[sampled], axis=1)
            log_probability += edge_logs[sampled].sum(axis=1)
            log_probability += math.lgamma(a+1)-multiplicity_penalty(singles)
            key_parts.append(singles)
        if b:
            sampled = rng.integers(len(triangle_ids), size=(len(rows),b,2))
            pairs = np.sort(triangle_ids[sampled], axis=2)
            log_probability += triangle_logs[sampled].sum(axis=(1,2))
            log_probability += (pairs[:,:,0] != pairs[:,:,1]).sum(axis=1)*math.log(2)
            _, inverse = np.unique(pairs.reshape(-1,2), axis=0, return_inverse=True)
            pair_codes = np.sort(inverse.reshape(len(rows),b), axis=1)
            log_probability += math.lgamma(b+1)-multiplicity_penalty(pair_codes)
            key_parts.append(pair_codes)
        if key_parts:
            keys = np.column_stack(key_parts)
            unique, inverse = np.unique(keys, axis=0, return_inverse=True)
            output_ids[rows] = offset+inverse
            offset += len(unique)
        else:
            output_ids[rows] = offset
            offset += 1
        output_logs[rows] = log_probability
    assert output_logs.max() <= 1e-8, output_logs.max()
    return output_ids, np.minimum(output_logs,0)


def isotonic(values, weights):
    blocks = []
    for index,(value,weight) in enumerate(zip(values,weights)):
        blocks.append([index,index,weight*value,weight])
        while len(blocks)>1 and blocks[-2][2]/blocks[-2][3] > blocks[-1][2]/blocks[-1][3]:
            right = blocks.pop()
            blocks[-1][1] = right[1]
            blocks[-1][2] += right[2]
            blocks[-1][3] += right[3]
    result = np.empty(len(values))
    for start,end,total,weight in blocks:
        result[start:end+1] = total/weight
    return result


def motif_laws(record, clustering):
    histogram = {int(k):int(v) for k,v in record['degree_counts'].items()}
    if not histogram or any(k<0 or v<0 for k,v in histogram.items()):
        raise ValueError('Degree counts must be nonnegative and nonempty')
    n = sum(histogram.values())
    if n<2:raise ValueError('The reference expectation requires at least two vertices')
    if 'nodes' in record and record['nodes']!=n:raise ValueError('Degree counts do not sum to nodes')
    if 'edges' in record and sum(k*v for k,v in histogram.items())!=2*record['edges']:
        raise ValueError('Degree total must equal twice the edge count')
    p_degree = {k:v/n for k,v in histogram.items()}
    mean_degree = sum(k*p for k,p in p_degree.items())
    capacity = sum(p*2*(k//2)/(k*(k-1)) for k,p in p_degree.items() if k>=2)
    if not 0 <= clustering <= capacity:
        raise ValueError(f'Clustering {clustering} exceeds degree-conditioned capacity {capacity}')
    z = clustering/capacity if capacity else 0
    root = []
    for degree,p in sorted(p_degree.items()):
        possible = degree//2
        for t in range(possible+1):
            probability = p*math.comb(possible,t)*z**t*(1-z)**(possible-t)
            if probability > 0:
                root.append((degree-2*t,t,probability))
    mean_s = sum(s*prob for s,t,prob in root)
    mean_t = sum(t*prob for s,t,prob in root)
    edge = [(s-1,t,s*prob/mean_s) for s,t,prob in root if s>0] if mean_s else [(0,0,1.0)]
    triangle = [(s,t-1,t*prob/mean_t) for s,t,prob in root if t>0] if mean_t else [(0,0,1.0)]
    recovered_c = sum(prob*2*t/((s+2*t)*(s+2*t-1)) for s,t,prob in root if s+2*t>=2)
    assert math.isclose(sum(prob for _,_,prob in root),1,abs_tol=1e-10)
    assert math.isclose(recovered_c,clustering,abs_tol=1e-10)
    return n,root,edge,triangle,{'triangle_assignment_probability':z,'clustering_capacity':capacity,
                               'recovered_mean_clustering':recovered_c,'mean_single_stubs':mean_s,
                               'mean_triangle_corners':mean_t,'mean_degree':mean_degree}


def conditional_mean(cdf, horizon):
    total = cdf[horizon-1]
    return float(horizon-sum(cdf[:horizon-1])/total) if total>0 else None


def run_city(record, clustering, args):
    slug = record['slug']
    args.validate() if hasattr(args,'validate') else None
    n,root_law,edge_law,triangle_law,parameters = motif_laws(record,clustering)
    if parameters['mean_degree']<=0:raise ValueError('The reference model requires positive mean degree')
    seed = zlib.crc32(slug.encode())+round(clustering*1e6)+7919+args.repeat*1000003
    rng = np.random.default_rng(seed)
    eids = tids = np.zeros(args.branches,dtype=np.int64)
    elogs = tlogs = np.zeros(args.branches)
    exact_f1 = sum(prob*(1-prob)**(n-1) for s,t,prob in root_law)
    curves = []
    for h in range(1,args.horizon+1):
        _,root_logs = draw_types(rng,args.roots,root_law,eids,elogs,tids,tlogs)
        with np.errstate(divide='ignore',invalid='ignore'):
            occupancy = np.exp((n-1)*np.log1p(-np.exp(root_logs)))
        value = float(occupancy.mean())
        se = float(occupancy.std(ddof=1)/math.sqrt(args.roots))
        if h==1:
            assert abs(value-exact_f1) <= max(8*se,.002),(slug,clustering,value,exact_f1,se)
        curves.append({'h':h,'raw_F_h':exact_f1 if h==1 else value,'sample_F_h':value,
                       'conditional_root_mc_standard_error':se})
        new_eids,new_elogs = draw_types(rng,args.branches,edge_law,eids,elogs,tids,tlogs)
        new_tids,new_tlogs = draw_types(rng,args.branches,triangle_law,eids,elogs,tids,tlogs)
        eids,elogs,tids,tlogs = new_eids,new_elogs,new_tids,new_tlogs
    cdf = isotonic([r['raw_F_h'] for r in curves],[1e20]+[args.roots]*(len(curves)-1))
    for row,value in zip(curves,cdf):
        row['isotonic_F_h'] = float(value)
    checkpoint_means = {str(h):conditional_mean(cdf,h) for h in [8,10,12,14,16] if h<=args.horizon}
    final_mean = conditional_mean(cdf,args.horizon)
    previous_mean = conditional_mean(cdf,args.horizon-2) if args.horizon>=3 else None
    last_gain = float(cdf[-1]-cdf[-3]) if len(cdf)>=3 else None
    q = args.modularity
    blocks = math.ceil(2/(1-q))
    eta = 1-q-1/blocks
    single_fraction = parameters['mean_single_stubs']/parameters['mean_degree']
    assert 0 <= eta <= single_fraction
    result = {'slug':slug,'n':n,'assumed_clustering':clustering,'seed':seed,'parameters':parameters,
              'root_motif_law':[{'s':s,'t':t,'probability':p} for s,t,p in root_law],
              'homogeneous_community_closure':{'assumed_planted_modularity':q,'blocks':blocks,
                 'intercommunity_edge_fraction':eta,'cross_fraction_of_single_edges':eta/single_fraction,
                 'local_law_Q_dependence':'none at leading order for identical community motif laws'},
              'curves':curves,'finite_horizon_conditional_mean':final_mean,
              'conditional_mean_by_horizon':checkpoint_means,'cdf_last_two_hop_gain':last_gain,
              'conditional_mean_last_two_hop_change':None if previous_mean is None or final_mean is None else final_mean-previous_mean,
              'approximate_finite_mean_if_tail_negligible':final_mean if last_gain is not None and last_gain<.002 else None,
              'actual_finite_hop_mean':record.get('finite_hop_mean')}
    return result



def evaluate_city(record, config=None):
    """Return the accepted three point prior comparison for one feature record.

    Simpson weights are applied to raw CDFs before monotonic correction and
    conditioning. Slug, repeat and C determine the reproducible random seed.
    """
    config=config or ModelConfig();config.validate()
    cases=[run_city(record,C,config) for C in (0.02,0.05,0.08)]
    raw=[sum(w*c['curves'][h]['raw_F_h'] for w,c in zip((1,4,1),cases))/6
         for h in range(config.horizon)]
    cdf=isotonic(raw,[1e20]+[config.roots]*(len(raw)-1)).tolist()
    expectation=conditional_mean(cdf,config.horizon)
    checkpoints={str(H):conditional_mean(cdf,H) for H in (8,10,12,14,16) if H<=config.horizon}
    counts={int(h):int(v) for h,v in record.get('finite_hop_counts',{}).items()}
    actual=(sum(h*v for h,v in counts.items())/sum(counts.values())) if sum(counts.values()) else record.get('finite_hop_mean')
    if actual is not None and record.get('finite_hop_mean') is not None:
        if not math.isclose(actual,record['finite_hop_mean'],abs_tol=1e-12):
            raise ValueError('Observed hop histogram disagrees with its saved mean')
    delta=None if expectation is None or actual is None else expectation-actual
    short=checkpoints.get('12')
    return {'city':record.get('name',record['slug']),'slug':record['slug'],
            'nodes':sum(int(v) for v in record['degree_counts'].values()),
            'edges':record.get('edges'),
            'previous_model_expected_h_approx':expectation,'experimental_mean_h':actual,
            'difference':delta,'expected_mean_by_horizon':checkpoints,
            'absolute_change_12_to_16':abs(expectation-short) if expectation is not None and short is not None and config.horizon==16 else None,
            'prior_mixed_cdf':cdf,'C_scenarios':cases,
            'model_config':{'branches':config.branches,'roots':config.roots,'horizon':config.horizon,
                            'repeat':config.repeat,'modularity':config.modularity},
            'numerical_target':'E[H | H <= horizon], an approximation to the mean finite hop only when the omitted tail is negligible',
            'not_fitted_to_observed_hops':True}


def features_from_analysis(payload, *, slug, name=None):
    """Summarize the exact analysis without mixing all-node and finite populations."""
    summary=payload['summary'];rows=payload['nodes'];n=summary['nodes'];m=summary['edges']
    if n!=len(rows) or n==0:raise ValueError('Invalid analysis node count')
    degrees=collections.Counter(int(row['degree']) for row in rows)
    if sum(k*v for k,v in degrees.items())!=2*m:raise ValueError('Inconsistent multigraph degrees')
    probabilities={k:v/n for k,v in degrees.items()}
    mean_degree=2*m/n;second=sum(k*k*p for k,p in probabilities.items())
    hops=collections.Counter(int(row['minimum_unique_hop']) for row in rows if row['minimum_unique_hop'] is not None)
    finite=sum(hops.values());q99=None
    if finite:
        rank=math.ceil(.99*finite);cumulative=0
        for h,count in sorted(hops.items()):
            cumulative+=count
            if cumulative>=rank:q99=h;break
    return {'slug':slug,'name':name or summary.get('city',slug),'nodes':n,'edges':m,
            'degree_counts':{str(k):v for k,v in sorted(degrees.items())},
            'degree_probabilities':{str(k):v for k,v in sorted(probabilities.items())},
            'mean_degree':mean_degree,'degree_second_moment':second,
            'degree_variance':second-mean_degree**2,
            'degree_entropy_nats':-sum(p*math.log(p) for p in probabilities.values()),
            'excess_degree_mean':(second-mean_degree)/mean_degree if mean_degree else None,
            'mean_local_clustering_all_nodes':sum(float(row['local_clustering']) for row in rows)/n,
            'finite_hop_nodes':finite,'finite_hop_mean':sum(h*v for h,v in hops.items())/finite if finite else None,
            'finite_hop_q99':q99,'finite_hop_counts':{str(k):v for k,v in sorted(hops.items())}}


def features_from_directory(directory, *, slug, name=None):
    directory=Path(directory)
    payload=json.loads((directory/'drive_results.json').read_text(encoding='utf-8'))
    feature=features_from_analysis(payload,slug=slug,name=name)
    feature.update(node_csv=str(directory/'drive_nodes.csv'),hop_distribution_csv=str(directory/'drive_hop_distribution.csv'))
    return feature


def features_from_workbook(path, *, slug, name=None):
    """Build model inputs from the supplied numeric node workbook alone."""
    from openpyxl import load_workbook
    book=load_workbook(path,read_only=True,data_only=True)
    nodes=[]
    try:
        sheet='Dugumler' if 'Dugumler' in book.sheetnames else 'Nodes'
        iterator=book[sheet].iter_rows(values_only=True);header=next(iterator)
        if sheet=='Dugumler':
            if len(header)!=23 or header[0]!='OSM dugum ID':raise ValueError('Unrecognized node workbook schema')
            node_column,degree_column,hop_column,clustering_column=0,3,2,14
        else:
            columns={str(value).lower():i for i,value in enumerate(header)}
            node_column=columns['osmid'];degree_column=columns['degree']
            hop_column=columns['minimum_unique_hop'];clustering_column=columns['local_clustering']
        for row in iterator:
            if row[node_column] is None:continue
            hop=row[hop_column]
            nodes.append({'degree':int(row[degree_column]),
                          'minimum_unique_hop':int(hop) if hop is not None and hop!='' and int(hop)>0 else None,
                          'local_clustering':float(row[clustering_column])})
    finally:
        book.close()
    degree_sum=sum(row['degree'] for row in nodes)
    if degree_sum%2:raise ValueError('Node workbook has an odd degree sum')
    feature=features_from_analysis({'summary':{'nodes':len(nodes),'edges':degree_sum//2,'city':name or slug},
                                    'nodes':nodes},slug=slug,name=name)
    feature['node_workbook']=str(path)
    return feature

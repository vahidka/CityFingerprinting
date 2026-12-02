"""Portable commands for source acquisition, exact analysis and model evaluation."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import json
import os
import re
import subprocess
import sys

from .analysis import analyze_graph
from .download import download_city, write_json
from .expected_h import ModelConfig, evaluate_city, features_from_analysis, features_from_directory, features_from_workbook
from .network import build_car_graph, graph_from_workbooks, topology_sha256


def _entries(config, cities):
    path=Path(config).resolve();payload=json.loads(path.read_text(encoding='utf-8'))
    records=payload['cities'] if isinstance(payload,dict) else payload
    selected=[];wanted=set(cities or [])
    for record in records:
        if not re.fullmatch(r'[A-Za-z0-9_-]+',record['slug']):raise ValueError('Unsafe city slug in manifest')
        if wanted and record['slug'] not in wanted:continue
        item=dict(record)
        if item.get('boundary_file'):
            boundary=Path(item['boundary_file'])
            item['boundary_file']=str(boundary if boundary.is_absolute() else path.parent/boundary)
        selected.append(item)
    missing=wanted-{item['slug'] for item in selected}
    if missing:raise ValueError('Unknown city slugs: '+', '.join(sorted(missing)))
    if not selected:raise ValueError('No cities selected')
    return selected


def _configuration(args):
    return ModelConfig(branches=args.branches,roots=args.roots,horizon=args.horizon,
                       repeat=args.repeat,modularity=args.modularity)


def _fetch_records(args):
    records=_entries(args.config,args.city);tasks=[]
    if getattr(args,'boundary_file',None) and len(records)!=1:
        raise ValueError('--boundary-file requires exactly one selected city')
    for record in records:
        source=Path(args.data_dir)/record['slug']/'source'
        boundary=getattr(args,'boundary_file',None) or record.get('boundary_file')
        manifest=download_city(record,source,boundary_file=boundary,user_agent=args.user_agent)
        tasks.append((record,str(manifest)))
        print(f"Fetched {record['slug']}: {manifest}",flush=True)
    return tasks


def _finish_analysis(graph, info, args, slug, city):
    info=dict(info);info['topology_sha256']=topology_sha256(graph)
    payload=analyze_graph(graph,info,args.output,city,checkpoint_dir=Path(args.output)/'checkpoints',
                          include_distances=not args.no_distances,validate=not args.no_validate,
                          progress=not args.quiet)
    feature=features_from_analysis(payload,slug=slug,name=city)
    write_json(Path(args.output)/'features.json',feature)
    if getattr(args,'expected',False):write_json(Path(args.output)/'expected_h.json',evaluate_city(feature,_configuration(args)))
    print(f"Analyzed {slug}: {payload['summary']['nodes']} nodes, {payload['summary']['edges']} edges",flush=True)
    return payload


def _run_city(task):
    record,manifest,data_dir,no_distances,no_validate,quiet,expected,configuration=task
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
        os.environ.setdefault(key,'1')
    graph,info=build_car_graph(manifest,city=record.get('name',record['slug']))
    folder=Path(data_dir)/record['slug']
    args=argparse.Namespace(output=folder,no_distances=no_distances,no_validate=no_validate,
                            quiet=quiet,expected=False)
    payload=_finish_analysis(graph,info,args,record['slug'],record.get('name',record['slug']))
    if expected:
        feature=json.loads((folder/'features.json').read_text(encoding='utf-8'))
        write_json(folder/'expected_h.json',evaluate_city(feature,configuration))
    return {'slug':record['slug'],'result':str(folder/'drive_results.json'),
            'nodes':payload['summary']['nodes'],'edges':payload['summary']['edges']}


def _analysis_flags(parser, expected=True):
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--no-distances',action='store_true',help='Skip descriptive distance metrics, preserving exact hop results')
    parser.add_argument('--no-validate',action='store_true',help='Skip additional sampled VF2 validation')
    parser.add_argument('--quiet',action='store_true')
    if expected:
        parser.add_argument('--expected',action='store_true',help='Also evaluate the degree and clustering reference model')
        _model_flags(parser)


def _model_flags(parser):
    parser.add_argument('--branches',type=int,default=50000)
    parser.add_argument('--roots',type=int,default=100000)
    parser.add_argument('--horizon',type=int,default=16)
    parser.add_argument('--repeat',type=int,default=2)
    parser.add_argument('--modularity',type=float,default=.95)


def make_parser():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    for command in ('fetch','run'):
        sub=commands.add_parser(command)
        sub.add_argument('--config',type=Path,default=Path('config/study_manifest.json'))
        sub.add_argument('--city',nargs='+',help='Manifest slugs, otherwise all study cities')
        sub.add_argument('--data-dir',type=Path,default=Path('data/cities'))
        sub.add_argument('--boundary-file',type=Path)
        sub.add_argument('--user-agent',default='CityFingerprintingResearch/1.0')
        if command=='run':
            sub.add_argument('--jobs',type=int,default=1)
            sub.add_argument('--no-distances',action='store_true')
            sub.add_argument('--no-validate',action='store_true')
            sub.add_argument('--quiet',action='store_true')
            sub.add_argument('--expected',action='store_true')
            _model_flags(sub)
    sub=commands.add_parser('build')
    sub.add_argument('--source',type=Path,required=True,help='OSM source manifest JSON')
    sub.add_argument('--boundary',type=Path)
    sub.add_argument('--name',default='Study area')
    sub.add_argument('--output',type=Path,required=True,help='Local output directory')
    sub=commands.add_parser('analyze')
    sub.add_argument('--graph',type=Path,required=True)
    sub.add_argument('--provenance',type=Path)
    sub.add_argument('--slug',required=True)
    sub.add_argument('--name')
    _analysis_flags(sub)
    sub=commands.add_parser('replay')
    sub.add_argument('--nodes-workbook',type=Path,required=True)
    sub.add_argument('--edges-workbook',type=Path,required=True)
    sub.add_argument('--slug',required=True)
    sub.add_argument('--name')
    _analysis_flags(sub)
    sub=commands.add_parser('expected')
    inputs=sub.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--features',type=Path)
    inputs.add_argument('--analysis-dir',type=Path)
    inputs.add_argument('--nodes-workbook',type=Path)
    sub.add_argument('--slug')
    sub.add_argument('--name')
    sub.add_argument('--city',nargs='+',help='Filter an input feature collection by slug')
    sub.add_argument('--output',type=Path,required=True)
    _model_flags(sub)
    sub=commands.add_parser('figures')
    sub.add_argument('--figure',type=int,nargs='+')
    sub.add_argument('--all',action='store_true')
    sub.add_argument('--numeric',action='store_true')
    sub.add_argument('--script',type=Path,default=Path('figures/run.py'))
    return parser


def main(argv=None):
    parser=make_parser();args=parser.parse_args(argv)
    try:
        if args.command=='fetch':
            _fetch_records(args)
        elif args.command=='run':
            if args.jobs<1:raise ValueError('--jobs must be positive')
            config=_configuration(args);config.validate()
            tasks=[(record,manifest,args.data_dir,args.no_distances,args.no_validate,args.quiet,args.expected,config)
                   for record,manifest in _fetch_records(args)]
            if args.jobs==1:
                for task in tasks:print(json.dumps(_run_city(task)),flush=True)
            else:
                with ProcessPoolExecutor(max_workers=args.jobs) as pool:
                    for row in pool.map(_run_city,tasks):print(json.dumps(row),flush=True)
        elif args.command=='build':
            import networkx as nx
            graph,info=build_car_graph(args.source,args.boundary,args.name)
            args.output.mkdir(parents=True,exist_ok=True)
            nx.write_graphml(graph,args.output/'drive_graph.graphml')
            info['topology_sha256']=topology_sha256(graph)
            write_json(args.output/'build_metadata.json',info)
        elif args.command=='analyze':
            import networkx as nx
            graph=nx.read_graphml(args.graph,node_type=int,force_multigraph=True)
            metadata=args.provenance or args.graph.parent/'build_metadata.json'
            info=json.loads(metadata.read_text(encoding='utf-8')) if metadata.exists() else {}
            _finish_analysis(graph,info,args,args.slug,args.name or str(graph.graph.get('city',args.slug)))
        elif args.command=='replay':
            city=args.name or args.slug
            graph,info=graph_from_workbooks(args.nodes_workbook,args.edges_workbook,city=city)
            _finish_analysis(graph,info,args,args.slug,city)
        elif args.command=='expected':
            if args.features:
                payload=json.loads(args.features.read_text(encoding='utf-8'))
                records=payload.get('cities',[payload]) if isinstance(payload,dict) else payload
            else:
                if not args.slug:raise ValueError('--slug is required for an analysis directory or node workbook')
                feature=(features_from_directory(args.analysis_dir,slug=args.slug,name=args.name) if args.analysis_dir
                         else features_from_workbook(args.nodes_workbook,slug=args.slug,name=args.name))
                records=[feature]
            if args.city:records=[record for record in records if record['slug'] in args.city]
            if not records:raise ValueError('No model input records selected')
            results=[evaluate_city(record,_configuration(args)) for record in records]
            write_json(args.output,results[0] if len(results)==1 else {'cities':results})
        elif args.command=='figures':
            command=[sys.executable,str(args.script)]
            for number in args.figure or []:command+=['--figure',str(number)]
            if args.all:command+=['--all']
            if args.numeric:command+=['--numeric']
            return subprocess.call(command)
    except (OSError,ValueError,KeyError) as error:
        parser.error(str(error))
    return 0


if __name__=='__main__':
    raise SystemExit(main())

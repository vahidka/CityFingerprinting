"""Refresh pattern and sketch inputs from current city graphs.

Per city caches contain complete exact canonical counters. Global ranking is
computed after all requested study cities have completed. The cache signature
includes the graph bytes and the algorithm version so stale inputs are rejected.
"""
from collections import Counter
import paths
from itertools import permutations
from pathlib import Path
import argparse
import hashlib
import json
import pickle
import igraph as ig
import networkx as nx
from graph_patterns import canonical_ball,graph_from_key
from pattern_matching import partial_sketch_mapping
from paths import CITIES,CACHE,OUTPUT,INPUTS,sheets

ALGORITHM_VERSION='exact-incidence-v2'

def progressive_counts(graph,reference):
    adj=graph.get_adjlist()
    neighbors=[set(a) for a in adj]
    edges={tuple(sorted(edge)) for edge in reference['pattern_edges']}
    root=reference['root']
    first={edge for edge in edges if root in edge}
    second=first|{(1,2),(2,3),(1,7),(2,7)}
    intermediate=second|{(0,3),(0,7)}
    query=nx.MultiGraph(sorted(edges))
    partial=nx.MultiGraph(sorted(intermediate))
    for graph_pattern in [query,partial]:
        nx.set_node_attributes(graph_pattern,{v:v==root for v in graph_pattern},'root')
    counts=[0]*5
    matches=[]
    samples=[[] for _ in range(5)]
    for candidate,row in enumerate(adj):
        if len(row)!=3 or len(neighbors[candidate])!=3 or candidate in row:
            continue
        counts[0]+=1
        samples[0].append(candidate)
        inside={candidate,*row}
        if not any(b in neighbors[a] and c in neighbors[b] for a,b,c in permutations(row)):
            continue
        counts[1]+=1
        samples[1].append(candidate)
        if not any(b in neighbors[a] and c in neighbors[b] and (neighbors[a]&neighbors[b])-inside for a,b,c in permutations(row)):
            continue
        counts[2]+=1
        samples[2].append(candidate)
        if sorted(len(neighbors[v]&neighbors[candidate]) for v in row)!=[1,1,2]:
            continue
        vertices=inside.union(*(neighbors[v] for v in row))
        if len(vertices)<len(partial):
            continue
        host=nx.MultiGraph()
        host.add_nodes_from((v,{'root':v==candidate}) for v in sorted(vertices))
        for v in sorted(vertices):
            host.add_edges_from((v,w) for w in adj[v] if w in vertices and v<w)
            host.add_edges_from((v,v) for _ in range(adj[v].count(v)//2))
        kwargs={'node_match':lambda a,b:a['root']==b['root']}
        if not nx.isomorphism.MultiGraphMatcher(host,partial,**kwargs).subgraph_is_isomorphic():
            continue
        counts[3]+=1
        samples[3].append(candidate)
        matcher=nx.isomorphism.MultiGraphMatcher(host,query,**kwargs)
        for hit in matcher.subgraph_isomorphisms_iter():
            inverse={p:v for v,p in hit.items()}
            if all(neighbors[inverse[v]]-hit.keys() for v in reference['open_nodes']):
                counts[4]+=1
                samples[4].append(candidate)
                matches.append(str(graph.vs[candidate]['id']))
                break
    assert counts==sorted(counts,reverse=True)
    return {'counts':counts,'root_ids':matches,'sample_indices':[rows[:10] for rows in samples],'sample_root_ids':[[str(graph.vs[index]['id']) for index in rows[:10]] for rows in samples]}

def analyse_city(slug,include_global=True):
    graph_path=CITIES/slug/'drive_graph.graphml'
    digest=hashlib.sha256(graph_path.read_bytes()).hexdigest()
    cache=CACHE/'pattern_counts'/f'{slug}.pkl'
    cache.parent.mkdir(parents=True,exist_ok=True)
    signature=(digest,ALGORITHM_VERSION,include_global)
    if cache.exists():
        with cache.open('rb') as stream:
            result=pickle.load(stream)
        if result['signature']==signature:
            return result
    graph=ig.Graph.Read_GraphML(str(graph_path))
    assert not graph.is_directed()
    adj=graph.get_adjlist()
    neighbors=[set(row) for row in adj]
    partial=[str(graph.vs[v]['id']) for v in range(graph.vcount()) if partial_sketch_mapping(v,adj,neighbors)]
    ref=json.loads((INPUTS/'road_sketch_8_nodes_unique.json').read_text(encoding='utf-8'))
    progressive=progressive_counts(graph,ref)
    global_counts=[]
    if include_global:
        if 'minimum_unique_hop' not in graph.vs.attributes():
            raise ValueError('Graph must include analysed minimum_unique_hop attributes.')
        roots=[v.index for v in graph.vs if int(float(v['minimum_unique_hop']))>0]
        for hop in range(1,6):
            counts=Counter(canonical_ball(adj,v,hop)[0] for v in roots)
            global_counts.append(counts)
            print(slug,'hop',hop,'patterns',len(counts),flush=True)
    result={'slug':slug,'signature':signature,'nodes':graph.vcount(),'partial_root_ids':partial,'progressive':progressive,'global_counts':global_counts}
    with cache.open('wb') as stream:
        pickle.dump(result,stream,pickle.HIGHEST_PROTOCOL)
    return result

def export_aggregate(results,target):
    target.mkdir(parents=True,exist_ok=True)
    totals=[Counter() for _ in range(5)]
    city_counts=[Counter() for _ in range(5)]
    partial=[]
    stage_counts=[{} for _ in range(5)]
    samples=[[] for _ in range(5)]
    for result in results:
        slug=result['slug']
        partial.append({'slug':slug,'city':slug.replace('_',' ').title(),'roots_tested':result['nodes'],'matches':len(result['partial_root_ids']),'root_ids':result['partial_root_ids']})
        for h,count in enumerate(result['progressive']['counts']):
            if count:
                stage_counts[h][slug]=count
            if result['progressive']['sample_indices'][h] and len(samples[h])<[10,7,5,3,1][h]:
                samples[h].append([slug,result['progressive']['sample_root_ids'][h][0]])
        for h,counter in enumerate(result['global_counts']):
            totals[h].update(counter)
            city_counts[h].update(counter.keys())
    patterns=[]
    for h,counter in enumerate(totals):
        for rank,(key,count) in enumerate(counter.most_common(3),1):
            graph,root=graph_from_key(key)
            patterns.append({'hop':h+1,'rank':rank,'count':count,'cities':city_counts[h][key],'root':root,'nodes':list(range(graph.vcount())),'edges':graph.get_edgelist()})
    stages={'networks':len(results),'roots_tested':sum(r['nodes'] for r in results),'stages':[{'locations':sum(c.values()),'cities':len(c),'by_city':c} for c in stage_counts]}
    names={'chigago':'Chicago','newyork':'New York','buenos_aires':'Buenos Aires','mexico_city':'Mexico City'}
    rows=sorted([[names.get(r['slug'],r['city']),r['matches']] for r in partial if r['matches']],key=lambda row:-row[1])
    files={'global_patterns.json':patterns,'road_sketch_2hop_four_open_ends_city_matches.json':partial,'sketch_matches_by_city_data.json':rows,'road_sketch_five_stages.json':stages,'layered_match_samples.json':samples,'pattern_status.json':{'corrected_copenhagen':len(results)==53 and any(r['slug']=='copenhagen' and r['nodes']==7137 for r in results),'cities':len(results),'global_complete':all(len(r['global_counts'])==5 for r in results),'algorithm':ALGORITHM_VERSION}}
    for name,value in files.items():
        (target/name).write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf-8')
    import openpyxl
    workbook=openpyxl.Workbook()
    workbook.remove(workbook.active)
    for name,header,rows_to_write in [('Global Patterns',['hop','rank','matches','cities'],[[r['hop'],r['rank'],r['count'],r['cities']] for r in patterns]),('Partial Sketch',['slug','nodes','matches'],[[r['slug'],r['roots_tested'],r['matches']] for r in partial]),('Progressive Sketch',['stage','slug','matches'],[[h+1,slug,n] for h,counts in enumerate(stage_counts) for slug,n in counts.items()])]:
        sheet=workbook.create_sheet(name)
        sheet.append(header)
        for row in rows_to_write:
            sheet.append(row)
        sheet.freeze_panes='A2'
        sheet.auto_filter.ref=sheet.dimensions
    workbook.save(target/'pattern_results.xlsx')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--city',action='append',help='Process selected cities and cache results without declaring a complete study.')
    parser.add_argument('--skip-global',action='store_true',help='Refresh sketch matching only.')
    parser.add_argument('--output',type=Path,default=OUTPUT/'refreshed_inputs')
    args=parser.parse_args()
    slugs=args.city or [r['slug'] for r in sheets()['City Results']]
    results=[analyse_city(slug,not args.skip_global) for slug in slugs]
    export_aggregate(results,args.output)

if __name__=='__main__':
    main()

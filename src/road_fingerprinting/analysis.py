"""Exact rooted induced multigraph neighbourhood uniqueness.

Ported from the analysis that produced the study outputs. Root colours,
parallel edge multiplicities and loops are preserved by incidence encoding.
"""
from pathlib import Path
import collections
import csv
import json
import math
import sys
import tempfile
import time
import networkx as nx
import igraph as ig
import numpy as np


def incidence_graph(graph, root=None):
    """Faithful simple colored encoding of an undirected multigraph."""
    n=graph.vcount();edges=[];colors=[0]*n
    if root is not None:colors[root]=1
    for u,v in graph.get_edgelist():
        e=len(colors);colors.append(3 if u==v else 2)
        edges.append((u,e))
        if u!=v:edges.append((v,e))
    result=ig.Graph(n=len(colors),edges=edges,directed=False)
    return result,colors

def canonical_ball(graph, vertex, hop):
    vertices=graph.neighborhood(vertex,order=hop)
    sub=graph.induced_subgraph(vertices)
    root=sub.vs['vid'].index(vertex)
    incidence,colors=incidence_graph(sub,root)
    incidence.vs['type_color']=colors
    permutation=incidence.canonical_permutation(color=colors)
    canonical=incidence.permute_vertices(permutation)
    key=(sub.vcount(),sub.ecount(),tuple(canonical.vs['type_color']),
         tuple(sorted((min(u,v),max(u,v)) for u,v in canonical.get_edgelist())))
    return key,sub.vcount(),sub.ecount()

def exact_orbits_reference(graph):
    incidence,colors=incidence_graph(graph);n=graph.vcount();parent=list(range(n))
    def find(a):
        while parent[a]!=a:parent[a]=parent[parent[a]];a=parent[a]
        return a
    generators=incidence.automorphism_group(color=colors)
    n_inc=incidence.vcount()
    edge_array=np.asarray(incidence.get_edgelist(),dtype=np.int64).reshape(-1,2)
    original=np.sort(np.minimum(edge_array[:,0],edge_array[:,1])*n_inc+np.maximum(edge_array[:,0],edge_array[:,1]))
    color_array=np.asarray(colors);identity=np.arange(n)
    verified=0
    for generator in generators:
        perm=np.asarray(generator,dtype=np.int64)
        assert np.array_equal(color_array,color_array[perm])
        mapped=perm[edge_array]
        assert np.array_equal(original,np.sort(np.minimum(mapped[:,0],mapped[:,1])*n_inc+np.maximum(mapped[:,0],mapped[:,1])))
        verified+=1
        for u in np.flatnonzero(perm[:n]!=identity):
            v=int(perm[u]);a,b=find(int(u)),find(v)
            if a!=b:parent[b]=a
    groups=collections.defaultdict(list)
    for u in range(n):groups[find(u)].append(u)
    return list(groups.values()),verified

from .orbits import exact_orbits

def solve(graph, progress=True):
    started=time.perf_counter();n=graph.vcount();orbits,generators=exact_orbits(graph,progress=progress)
    orbit_for={v:members for members in orbits for v in members}
    weights={min(m):len(m) for m in orbits};representatives=sorted(weights)
    results={v:{'minimum_unique_hop':None,'status':'never_unique' if len(orbit_for[v])>1 else 'pending',
        'automorphism_orbit_size':len(orbit_for[v]),'indistinguishable_witness':next((w for w in orbit_for[v] if w!=v),None),
        'ego_nodes_at_unique_hop':None,'ego_edges_at_unique_hop':None,'previous_hop_witness':None} for v in range(n)}
    pending=[representatives];trace=[];canonical_calls=0;hop=0;unique=0
    diameter_bound=max(graph.vcount()-1,1) # A finite safe bound, even for disconnected graphs.
    while pending:
        hop+=1;next_groups=[];new_unique=0;phase=time.perf_counter()
        for group in pending:
            partition=collections.defaultdict(list);sizes={}
            for v in group:
                key,nv,ne=canonical_ball(graph,v,hop);canonical_calls+=1
                partition[key].append(v);sizes[v]=(nv,ne)
            for members in partition.values():
                size=sum(weights[v] for v in members)
                if size==1:
                    v=members[0];witness=next((w for w in group if w!=v),None)
                    if hop==1:
                        zero_key=canonical_ball(graph,v,0)[0]
                        witness=next((w for w in group if w!=v and canonical_ball(graph,w,0)[0]==zero_key),None)
                    if witness is None: # Only possible for the one-node whole model.
                        witness=None
                    results[v].update(minimum_unique_hop=hop,status='unique',
                        ego_nodes_at_unique_hop=sizes[v][0],ego_edges_at_unique_hop=sizes[v][1],previous_hop_witness=witness)
                    new_unique+=1
                elif any(weights[v]==1 for v in members):next_groups.append(members)
                # If every member has a nontrivial global orbit, each is already
                # proved permanently ambiguous; no further canonicalization needed.
        unique+=new_unique
        trace.append({'hop':hop,'new_unique_nodes':new_unique,'cumulative_unique_nodes':unique,
                      'unique_fraction':unique/n,'remaining_nonunique_nodes':n-unique,
                      'iteration_seconds':time.perf_counter()-phase})
        if progress:print(f'hop={hop} new_unique={new_unique} total_unique={unique}/{n} pending_groups={len(next_groups)}',flush=True)
        pending=next_groups
        if hop>=diameter_bound and pending:raise AssertionError('Singleton global orbit did not resolve by finite bound')
    assert all(r['status']!='pending' for r in results.values())
    return results,trace,{'automorphism_generators_verified':generators,'automorphism_orbits':len(orbits),
        'canonical_ball_calls':canonical_calls,'analysis_seconds':time.perf_counter()-started,
        'orbit_strategy':'exact stable-refinement anchored regions; local canonical forms and verified local generators; no full-city generator matrix','last_evaluated_hop':hop,'algorithm':'exact Bliss canonical forms of root-colored incidence graphs; refinement by previous-hop classes; exact global automorphism orbits'}

def nx_rooted_match(nx_graph,u,v,k):
    a=nx.ego_graph(nx_graph,u,radius=k);b=nx.ego_graph(nx_graph,v,radius=k)
    nx.set_node_attributes(a,{x:x==u for x in a},'is_root');nx.set_node_attributes(b,{x:x==v for x in b},'is_root')
    return nx.isomorphism.MultiGraphMatcher(a,b,node_match=lambda x,y:x['is_root']==y['is_root']).is_isomorphic()

def self_tests():
    checks=0
    for nxg in [nx.MultiGraph(nx.cycle_graph(12)),nx.MultiGraph(nx.path_graph(5)),
                nx.MultiGraph(nx.frucht_graph()),nx.MultiGraph(nx.disjoint_union(nx.path_graph(3),nx.path_graph(3)))]:
        ids=list(nxg);edges=[(ids.index(u),ids.index(v)) for u,v in nxg.edges()]
        graph=ig.Graph(n=len(ids),edges=edges);graph.vs['vid']=list(range(len(ids)))
        result,_,_=solve(graph,False)
        for v in range(len(ids)):
            expected=None
            for k in range(1,len(ids)):
                if all(not nx_rooted_match(nxg,ids[v],w,k) for w in ids if w!=ids[v]):expected=k;break
            assert result[v]['minimum_unique_hop']==expected
            checks+=1
    # Parallel edges and loops must distinguish otherwise identical rooted shapes.
    a=ig.Graph(n=3,edges=[(0,1),(0,1),(1,2),(2,2)]);a.vs['vid']=[0,1,2]
    for u in range(3):
        for v in range(3):
            nxg=nx.MultiGraph();nxg.add_nodes_from(range(3));nxg.add_edges_from(a.get_edgelist())
            assert (canonical_ball(a,u,2)[0]==canonical_ball(a,v,2)[0])==nx_rooted_match(nxg,u,v,2)
            checks+=1
    return checks

def _analyze(nxgraph,info,output,city,checkpoint_dir=None,include_distances=True,validate=True,progress=True):
    ids=sorted(nxgraph);index={u:i for i,u in enumerate(ids)}
    graph=ig.Graph(n=len(ids),edges=[(index[u],index[v]) for u,v in nxgraph.edges()]);graph.vs['vid']=list(range(len(ids)))
    from .checkpoints import atomic_pickle,read_pickle,graph_fingerprint,distance_store
    checkpoint_dir=Path(checkpoint_dir) if checkpoint_dir else None
    fingerprint=graph_fingerprint(ids,graph,[nxgraph.nodes[u]['boundary_cut'] for u in ids])
    cached=read_pickle(checkpoint_dir/'uniqueness.pkl',fingerprint) if checkpoint_dir else None
    if cached is None:
        tests=self_tests() if validate else 0;results,trace,algorithm=solve(graph,progress=progress)
        if checkpoint_dir:atomic_pickle(checkpoint_dir/'uniqueness.pkl',{'fingerprint':fingerprint,'value':(tests,results,trace,algorithm)})
    else:
        tests,results,trace,algorithm=cached
        if progress:print('RESUMED completed uniqueness calculation',flush=True)
    # Independent VF2 checks: previous-hop positive witnesses for a deterministic
    # sample, and full candidate searches for a smaller deterministic sample.
    unique=[v for v,r in results.items() if r['status']=='unique'] if validate else [];rng=np.random.default_rng(20261024)
    selected=sorted(rng.choice(unique,size=min(40,len(unique)),replace=False).tolist()) if unique else []
    previous_checks=0;uniqueness_checks=0
    for v in selected:
        r=results[v];w=r['previous_hop_witness']
        if w is not None:assert nx_rooted_match(nxgraph,ids[v],ids[w],r['minimum_unique_hop']-1);previous_checks+=1
    for v in selected[:10]:
        r=results[v];k=r['minimum_unique_hop'];target=nx.ego_graph(nxgraph,ids[v],radius=k)
        for w in range(len(ids)):
            if v==w:continue
            if graph.degree(v)!=graph.degree(w):continue # Root degree is visible for k>=1, including loops.
            if len(graph.neighborhood(w,order=k))!=len(target):continue
            other=nx.ego_graph(nxgraph,ids[w],radius=k)
            if target.number_of_edges()!=other.number_of_edges():continue
            assert not nx_rooted_match(nxgraph,ids[v],ids[w],k);uniqueness_checks+=1
    projection=nx.Graph(nxgraph);projection.remove_edges_from(list(nx.selfloop_edges(projection)))
    clustering=nx.clustering(projection);core=nx.core_number(projection);articulation=set(nx.articulation_points(projection))
    comp_for={u:(i,len(c)) for i,c in enumerate(sorted(nx.connected_components(projection),key=lambda c:(-len(c),min(c))),1) for u in c}
    cut=[u for u in ids if nxgraph.nodes[u]['boundary_cut']]
    cut_dist=nx.multi_source_dijkstra_path_length(projection,cut,weight=None) if cut else {}
    rows=[]
    # igraph's C shortest paths are used only for descriptive metrics, never matching.
    if include_distances:
        values=distance_store(checkpoint_dir,fingerprint,len(ids)) if checkpoint_dir else np.full((len(ids),2),np.nan)
        completed=np.isfinite(values).all(axis=1)
        if progress:print(f'distance checkpoint: {int(completed.sum())}/{len(ids)} rows already saved',flush=True)
        pending=np.flatnonzero(~completed).tolist()
        for offset in range(0,len(pending),16):
            vertices=pending[offset:offset+16]
            batch=np.asarray(graph.distances(source=vertices),dtype=float)
            valid=np.isfinite(batch);reachable=valid.sum(axis=1)-1;batch[~valid]=0
            values[vertices,0]=batch.max(axis=1)
            values[vertices,1]=np.divide(batch.sum(axis=1),reachable,out=np.zeros(len(vertices)),where=reachable>0)
            if offset%1600==0:
                if hasattr(values,'flush'):values.flush()
                if progress:print(f'distance_metrics {int(completed.sum())+offset+len(vertices)}/{len(ids)}',flush=True)
        if hasattr(values,'flush'):values.flush()
        distance_stats={v:(int(values[v,0]),float(values[v,1])) for v in range(len(ids))}
    else:
        distance_stats={v:(None,None) for v in range(len(ids))}
    for v,u in enumerate(ids):
        r=results[v];k=r['minimum_unique_hop'];cid,cs=comp_for[u]
        row={'osmid':str(u),'status':r['status'],'minimum_unique_hop':k,'degree':nxgraph.degree(u),
             'distinct_neighbors':len(projection[u]),'component_id':cid,'component_nodes':cs,
             'automorphism_orbit_size':r['automorphism_orbit_size'],
             'indistinguishable_witness_osmid':str(ids[r['indistinguishable_witness']]) if r['indistinguishable_witness'] is not None else None,
             'previous_hop_witness_osmid':str(ids[r['previous_hop_witness']]) if r['previous_hop_witness'] is not None else None,
             'ego_nodes_at_unique_hop':r['ego_nodes_at_unique_hop'],'ego_edges_at_unique_hop':r['ego_edges_at_unique_hop'],
             'eccentricity_in_component':distance_stats[v][0],
             'mean_hops_to_component_nodes':distance_stats[v][1],
             'local_clustering':clustering[u],'core_number':core[u],'is_articulation':u in articulation,
             'is_dead_end':projection.degree(u)==1,'boundary_cut':u in cut,'hops_to_boundary_cut':cut_dist.get(u),
             'unique_ego_touches_boundary':cut_dist[u]<=k if k is not None and u in cut_dist else None,
             'longitude':nxgraph.nodes[u]['longitude'],'latitude':nxgraph.nodes[u]['latitude']}
        rows.append(row)
        nxgraph.nodes[u].update(status=r['status'],minimum_unique_hop=k if k is not None else -1,
                              automorphism_orbit_size=r['automorphism_orbit_size'])
    finite_hops=[r['minimum_unique_hop'] for r in rows if r['minimum_unique_hop'] is not None]
    summary={'city':city,'nodes':len(ids),'edges':nxgraph.number_of_edges(),'connected_components':nx.number_connected_components(projection),
      'largest_component_nodes':max(len(c) for c in nx.connected_components(projection)),
      'self_loops':nx.number_of_selfloops(nxgraph),'extra_parallel_edges':nxgraph.number_of_edges()-nx.Graph(nxgraph).number_of_edges(),
      'unique_nodes':len(finite_hops),'never_unique_nodes':len(ids)-len(finite_hops),'unique_fraction':len(finite_hops)/len(ids),
      'median_hop_unique_nodes':float(np.median(finite_hops)) if finite_hops else None,
      'p95_hop_unique_nodes_nearest_rank':int(sorted(finite_hops)[math.ceil(.95*len(finite_hops))-1]) if finite_hops else None,
      'max_hop_unique_nodes':max(finite_hops) if finite_hops else None,
      'all_node_uniqueness_hop':max(finite_hops) if len(finite_hops)==len(ids) else None,
      'hop_for_50pct_of_all_nodes':next((x['hop'] for x in trace if x['unique_fraction']>=.5),None),
      'hop_for_95pct_of_all_nodes':next((x['hop'] for x in trace if x['unique_fraction']>=.95),None),
      'mean_degree':2*nxgraph.number_of_edges()/len(ids),'boundary_cut_nodes':len(cut),
      'unique_egos_touching_boundary':sum(r['unique_ego_touches_boundary'] is True for r in rows),
      'model_scope':'all retained components; undirected multigraph; junctions and dead ends; degree-2 shape vertices suppressed; no spatial consolidation',
      'source':info,'algorithm':algorithm,'validation':{'small_graph_node_checks':tests,'vf2_previous_hop_checks':previous_checks,'vf2_negative_candidate_checks':uniqueness_checks,'vf2_unique_roots_checked':len(selected[:10])},
      'versions':{'python':sys.version.split()[0],'networkx':nx.__version__,'igraph':ig.__version__,'numpy':np.__version__}}
    nxgraph.graph.update(city=city,matching='topology only; undirected induced rooted multigraph')
    nx.write_graphml(nxgraph,output/'drive_graph.graphml')
    payload={'summary':summary,'nodes':rows,'hop_coverage':trace}
    (output/'drive_results.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    if progress:print(json.dumps(summary,ensure_ascii=False),flush=True)
    return payload


def analyze_graph(graph, info=None, output_dir=None, city=None, *, checkpoint_dir=None,
                  include_distances=True, validate=True, progress=True):
    """Return summary, node rows and coverage, optionally exporting local files.

    Descriptive distance metrics can be skipped without changing uniqueness.
    Checkpoints are local trusted pickle files keyed by the full graph topology.
    """
    if graph.is_directed():raise ValueError('The study model requires an undirected graph')
    if not graph.number_of_nodes():raise ValueError('Cannot analyze an empty graph')
    graph=nx.MultiGraph(graph)
    city=city or str(graph.graph.get('city','Study area'))
    if output_dir is None:
        with tempfile.TemporaryDirectory(prefix='road-fingerprinting-') as temporary:
            return analyze_graph(graph,info,temporary,city,checkpoint_dir=checkpoint_dir,
                                 include_distances=include_distances,validate=validate,progress=progress)
    output=Path(output_dir);output.mkdir(parents=True,exist_ok=True)
    payload=_analyze(graph,dict(info or {}),output,city,checkpoint_dir=checkpoint_dir,
                     include_distances=include_distances,validate=validate,progress=progress)
    for name,rows in [('drive_nodes.csv',payload['nodes']),('drive_hop_distribution.csv',payload['hop_coverage'])]:
        if rows:
            with (output/name).open('w',encoding='utf-8-sig',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    return payload


def minimum_unique_hops(graph, *, progress=False):
    """Return a node keyed mapping of exact minimum hops, with None for symmetry."""
    if graph.is_directed() or not len(graph):raise ValueError('Expected a nonempty undirected graph')
    ids=sorted(graph);index={u:i for i,u in enumerate(ids)}
    g=ig.Graph(n=len(ids),edges=[(index[u],index[v]) for u,v in graph.edges()])
    g.vs['vid']=list(range(len(ids)))
    results,_,_=solve(g,progress=progress)
    return {ids[v]:r['minimum_unique_hop'] for v,r in results.items()}


# Compatibility with the original analysis helper's explicit output API.
analyze=analyze_graph

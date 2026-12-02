"""Root preserving induced multigraph search for the final 8 and 13 node queries."""
import paths
from pathlib import Path
import argparse
import json
import igraph as ig
import networkx as nx
from graph_patterns import canonical_ball
from paths import CITIES,INPUTS,OUTPUT,sheets

def pattern(name):
    if name=='8':
        row=json.loads((INPUTS/'road_sketch_8_nodes_unique.json').read_text(encoding='utf-8'))
        return nx.MultiGraph(row['pattern_edges']),int(row['root']),set(row['open_nodes'])
    edges=[(0,1),(1,2),(2,3),(4,5),(5,6),(6,7),(8,9),(9,10),(10,11),(0,4),(1,5),(2,6),(3,7),(4,8),(5,9),(7,11),(10,7),(8,12),(12,9)]
    return nx.MultiGraph(edges),5,{0,3,8,11}

def local_graph(adj,vertices,root):
    vertices=set(vertices)
    host=nx.MultiGraph()
    host.add_nodes_from((v,{'root':v==root}) for v in sorted(vertices))
    for u in sorted(vertices):
        host.add_edges_from((u,v) for v in adj[u] if v in vertices and u<v)
        host.add_edges_from((u,u) for _ in range(adj[u].count(u)//2))
    return host

def scan_pattern(graph,query,root,open_nodes,limit=None):
    """Return one exact embedding per matching center.

    All query edges are induced inside the embedding. Each declared open node
    must have at least one neighbor outside it. Road geometry is never tested.
    """
    query=nx.MultiGraph(query)
    nx.set_node_attributes(query,{v:v==root for v in query},'root')
    radius=nx.eccentricity(query,root)
    order=list(query)
    index={v:i for i,v in enumerate(order)}
    query_ig=ig.Graph(n=len(order),edges=[(index[a],index[b]) for a,b in query.edges()],directed=False)
    query_adj=query_ig.get_adjlist()
    signature=canonical_ball(query_adj,index[root],1)[0]
    query_first=set(query_adj[index[root]])
    query_first_signature=tuple(sorted(sum(query_adj[v].count(u) for u in query_first) for v in query_first))
    adj=graph.get_adjlist()
    results=[]
    for candidate,row in enumerate(adj):
        if len(row)!=query.degree[root]:
            continue
        first=set(row)
        if len(first)!=len(query_first):
            continue
        if tuple(sorted(sum(adj[v].count(u) for u in first) for v in first))!=query_first_signature:
            continue
        if canonical_ball(adj,candidate,1)[0]!=signature:
            continue
        vertices=graph.neighborhood(candidate,order=radius)
        if len(vertices)<len(query):
            continue
        host=local_graph(adj,vertices,candidate)
        matcher=nx.isomorphism.MultiGraphMatcher(host,query,node_match=lambda a,b:a['root']==b['root'])
        for hit in matcher.subgraph_isomorphisms_iter():
            reverse={p:v for v,p in hit.items()}
            if all(set(adj[reverse[p]])-hit.keys() for p in open_nodes):
                results.append({'root_id':str(graph.vs[candidate]['id']),'mapping':{str(p):str(graph.vs[v]['id']) for p,v in reverse.items()}})
                break
        if limit is not None and len(results)>=limit:
            break
    return results

def discover_from_seed(graph,root_id,hop,required_nodes=None):
    """Derive an explicit rooted query and open ends from a seed junction."""
    root=graph.vs.find(id=str(root_id)).index
    vertices=graph.neighborhood(root,order=hop)
    if required_nodes is not None and len(vertices)!=required_nodes:
        raise ValueError(f'Seed neighborhood has {len(vertices)} nodes rather than {required_nodes}.')
    host=local_graph(graph.get_adjlist(),vertices,root)
    order={v:i for i,v in enumerate(sorted(host))}
    selected=set(vertices)
    open_nodes=[order[v] for v in vertices if set(graph.neighbors(v))-selected]
    return {'root':order[root],'pattern_edges':[[order[a],order[b]] for a,b in host.edges()],'open_nodes':sorted(open_nodes),'seed_root_id':str(root_id),'hop':hop}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--pattern',choices=['8','13','all'],default='all')
    parser.add_argument('--city',action='append')
    parser.add_argument('--output',type=Path,default=OUTPUT/'refreshed_inputs')
    parser.add_argument('--discover-root')
    parser.add_argument('--discover-hop',type=int,default=2)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    slugs=args.city or [row['slug'] for row in sheets()['City Results']]
    if args.discover_root:
        if len(slugs)!=1:
            parser.error('Discovery requires exactly one --city.')
        graph=ig.Graph.Read_GraphML(str(CITIES/slugs[0]/'drive_graph.graphml'))
        result=discover_from_seed(graph,args.discover_root,args.discover_hop)
        (args.output/'discovered_query.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        return
    reports={name:[] for name in (['8','13'] if args.pattern=='all' else [args.pattern])}
    for slug in slugs:
        graph=ig.Graph.Read_GraphML(str(CITIES/slug/'drive_graph.graphml'))
        for name,report in reports.items():
            query,root,open_nodes=pattern(name)
            hits=scan_pattern(graph,query,root,open_nodes)
            report.append({'slug':slug,'roots_tested':graph.vcount(),'matches':len(hits),'root_ids':[hit['root_id'] for hit in hits],'embeddings':hits})
            print(slug,name,len(hits),flush=True)
    import openpyxl
    book=openpyxl.Workbook()
    book.remove(book.active)
    for name,report in reports.items():
        (args.output/f'unique_{name}_matches.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        sheet=book.create_sheet(f'{name} Node Sketch')
        sheet.append(['slug','roots_tested','matches','root_ids'])
        for row in report:
            sheet.append([row['slug'],row['roots_tested'],row['matches'],','.join(row['root_ids'])])
        sheet.freeze_panes='A2'
        sheet.auto_filter.ref=sheet.dimensions
    book.save(args.output/'unique_sketch_results.xlsx')

if __name__=='__main__':
    main()

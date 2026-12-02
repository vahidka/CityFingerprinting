"""Exact colored incidence encoding used by the repeated pattern analysis."""
import paths
import igraph as ig

def incidence_graph(graph, root=None):
    colors=[0]*graph.vcount()
    if root is not None:
        colors[root]=1
    edges=[]
    for u,v in graph.get_edgelist():
        edge_vertex=len(colors)
        colors.append(3 if u==v else 2)
        edges.append((u,edge_vertex))
        if u!=v:
            edges.append((v,edge_vertex))
    return ig.Graph(n=len(colors),edges=edges,directed=False),colors

def canonical_ball(adj, vertex, hop):
    vertices={vertex}
    frontier={vertex}
    for _ in range(hop):
        frontier={v for u in frontier for v in adj[u]}-vertices
        vertices.update(frontier)
    order={v:i for i,v in enumerate(sorted(vertices))}
    edges=[]
    for u in order:
        edges.extend((order[u],order[v]) for v in adj[u] if v in order and u<v)
        edges.extend((order[u],order[u]) for _ in range(adj[u].count(u)//2))
    sub=ig.Graph(n=len(order),edges=edges,directed=False)
    inc,colors=incidence_graph(sub,order[vertex])
    inc.vs['type_color']=colors
    canon=inc.permute_vertices(inc.canonical_permutation(color=colors))
    key=(tuple(canon.vs['type_color']),tuple(sorted(tuple(sorted(e)) for e in canon.get_edgelist())))
    return key,sub.vcount(),sub.ecount()

def graph_from_key(key):
    colors,edges=key
    inc=ig.Graph(n=len(colors),edges=edges,directed=False)
    original=[i for i,c in enumerate(colors) if c in (0,1)]
    lookup={v:i for i,v in enumerate(original)}
    graph_edges=[]
    for i,c in enumerate(colors):
        if c in (2,3):
            adjacent=inc.neighbors(i)
            graph_edges.append((lookup[adjacent[0]],lookup[adjacent[-1]]))
    return ig.Graph(n=len(original),edges=graph_edges,directed=False),lookup[colors.index(1)]

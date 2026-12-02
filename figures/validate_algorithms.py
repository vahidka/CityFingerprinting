"""Meaningful controls for the exact structural matching used by figures."""
import paths
import numpy as np
import igraph as ig
from graph_patterns import canonical_ball
from pattern_matching import edges,partial_sketch_mapping
from unique_sketches import pattern,scan_pattern
from interpolation import PchipInterpolator

def main():
    base=ig.Graph(n=4,edges=[(0,1),(0,1),(1,2),(2,2),(2,3)])
    relabel=[2,0,3,1]
    renamed=ig.Graph(n=4,edges=[(relabel[a],relabel[b]) for a,b in base.get_edgelist()])
    key=canonical_ball(base.get_adjlist(),0,4)[0]
    assert key==canonical_ball(renamed.get_adjlist(),relabel[0],4)[0]
    changed=ig.Graph(n=4,edges=[(0,1),(1,2),(2,2),(2,3)])
    assert key!=canonical_ball(changed.get_adjlist(),0,4)[0]
    changed=ig.Graph(n=4,edges=[(0,1),(0,1),(1,2),(2,3)])
    assert key!=canonical_ball(changed.get_adjlist(),0,4)[0]
    assert key!=canonical_ball(base.get_adjlist(),3,4)[0]
    def partial_control(stubs):
        graph=ig.Graph(n=10+len(stubs),edges=edges+[(node,10+i) for i,node in enumerate(stubs)])
        adj=graph.get_adjlist()
        return partial_sketch_mapping(5,adj,[set(row) for row in adj])
    assert partial_control([0,3,7,8])
    assert partial_control([0,3,7,8,8])
    assert not partial_control([0,3,7])
    for name in ['8','13']:
        query,root,open_nodes=pattern(name)
        order=list(query)
        index={v:i for i,v in enumerate(order)}
        query_edges=[(index[a],index[b]) for a,b in query.edges()]
        stubs=sorted(open_nodes)
        graph=ig.Graph(n=len(order)+len(stubs),edges=query_edges+[(index[node],len(order)+i) for i,node in enumerate(stubs)])
        graph.vs['id']=[str(v) for v in range(graph.vcount())]
        hits=scan_pattern(graph,query,root,open_nodes)
        assert any(row['root_id']==str(index[root]) for row in hits)
        graph.delete_edges(graph.ecount()-1)
        hits=scan_pattern(graph,query,root,open_nodes)
        assert all(row['root_id']!=str(index[root]) for row in hits)
    x=np.array([1,2,3,4,5,6],dtype=float)
    y=np.array([0,15,64,17,4,.5],dtype=float)
    interpolation=PchipInterpolator(x,y)
    assert np.allclose(interpolation(x),y)
    for left,right in zip(range(5),range(1,6)):
        values=interpolation(np.linspace(x[left],x[right],100))
        assert values.min()>=min(y[left],y[right])-1e-10
        assert values.max()<=max(y[left],y[right])+1e-10
    print('Canonical forms, roots, loops, parallel edges, open ends, final query scans and interpolation controls passed.')

if __name__=='__main__':
    main()

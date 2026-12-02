"""Native reconstruction of three equivalent rooted graphs and one counterexample.

The original four illustration source graphs were not retained. This script
supplies an invariant preserving explanatory reconstruction with new layouts.
"""
import paths  # Initialize portable cache before Matplotlib
import networkx as nx
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from paths import OUTPUT

def main():
    base=nx.Graph([(0,1),(0,2),(0,3),(1,2),(2,4),(3,5)])
    nx.set_node_attributes(base,{v:v==0 for v in base},'root')
    graphs=[base.copy() for _ in range(3)]+[base.copy()]
    graphs[-1].add_edge(4,5)
    matcher=lambda a,b:nx.is_isomorphic(a,b,node_match=lambda x,y:x['root']==y['root'])
    assert all(matcher(base,g) for g in graphs[:3]) and not matcher(base,graphs[-1])
    for i,graph in enumerate(graphs,1):
        pos=nx.spring_layout(graph,seed=13+i)
        if i==2:
            pos={v:np.array([-p[1],p[0]]) for v,p in pos.items()}
        if i==3:
            pos={v:np.array([-p[0],p[1]]) for v,p in pos.items()}
        fig,ax=plt.subplots(figsize=(4,3.4))
        nx.draw_networkx_edges(graph,pos,ax=ax,width=2.6,edge_color='#536676')
        nodes=[v for v in graph if v!=0]
        nx.draw_networkx_nodes(graph,pos,nodelist=nodes,ax=ax,node_size=90,node_color='#16816b')
        ax.scatter(*pos[0],s=420,marker='*',color='#bc3b32',edgecolors='white',linewidth=.9,zorder=4)
        ax.set_axis_off()
        ax.set_aspect('equal')
        ax.margins(.15)
        fig.savefig(OUTPUT/f'rooted_graph_equivalence_{i}.png',dpi=300,facecolor='white',bbox_inches='tight',pad_inches=.02)
        plt.close(fig)

if __name__=='__main__':
    main()

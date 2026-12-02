"""Reconstruct the fifteen global pattern illustrations without raster inputs."""
import paths  # Initialize portable cache before Matplotlib
import json
import numpy as np
import networkx as nx
import igraph as ig
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from paths import INPUTS,OUTPUT,require_current_patterns

def main():
    require_current_patterns(global_patterns=True)
    records=json.loads((INPUTS/'global_patterns.json').read_text(encoding='utf-8'))
    target=OUTPUT/'global_patterns'
    target.mkdir(exist_ok=True)
    palette=['#16816b','#c29624','#d36c35','#a24c78','#5368a8']
    for row in records:
        graph=nx.MultiGraph()
        graph.add_nodes_from(row['nodes'])
        graph.add_edges_from(tuple(edge[:2]) for edge in row['edges'])
        order=list(graph)
        index={v:i for i,v in enumerate(order)}
        layout=ig.Graph(n=len(order),edges=[(index[a],index[b]) for a,b in nx.Graph(graph).edges()]).layout_kamada_kawai()
        pos={v:np.asarray(layout[index[v]]) for v in order}
        fig,ax=plt.subplots(figsize=(4,3.4))
        color=palette[row['hop']-1]
        nx.draw_networkx_edges(graph,pos,ax=ax,edge_color=color,width=2,arrows=False,node_size=40)
        nx.draw_networkx_nodes(graph,pos,ax=ax,node_color=color,node_size=40)
        ax.scatter(*pos[row['root']],marker='*',s=430,c='#c13b32',edgecolors='white',linewidth=.8,zorder=5)
        coords=np.array(list(pos.values()))
        mid=(coords.min(axis=0)+coords.max(axis=0))/2
        span=max(np.ptp(coords,axis=0))*.68
        ax.set(xlim=(mid[0]-span,mid[0]+span),ylim=(mid[1]-span,mid[1]+span),aspect='equal')
        ax.set_axis_off()
        fig.subplots_adjust(.01,.01,.99,.99)
        fig.savefig(target/f"hop_{row['hop']}_rank_{row['rank']}.png",dpi=300,facecolor='white')
        plt.close(fig)

if __name__=='__main__':
    main()

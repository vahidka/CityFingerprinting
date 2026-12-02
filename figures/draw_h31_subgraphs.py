"""Draw exact induced 31-hop ego multigraphs in geographic and layered views.

Coordinates are used only for the geographic panel, never for matching.
The layer panel preserves every edge; horizontal position encodes hop distance.
"""
import paths  # Initialize portable cache before Matplotlib
from pathlib import Path
import os,json,xml.etree.ElementTree as ET,collections,math
from paths import OUTPUT as BASE, CACHE as WORK, INPUTS, CITIES

import numpy as np
import networkx as nx
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.colors import ListedColormap,BoundaryNorm
from matplotlib.cm import ScalarMappable
from matplotlib.patches import FancyArrowPatch,Circle
from pyproj import Transformer

plt.rcParams.update({'font.family':'Arial','font.size':10,'svg.fonttype':'none','savefig.facecolor':'white'})
CASES=[('bangkok','Bangkok','5942211875',65,64),('dubai','Dubai','6005535181',111,119)]

def read_topology(path):
    g=nx.MultiGraph();keys={};ns='{http://graphml.graphdrawing.org/xmlns}'
    for _,el in ET.iterparse(path,events=['end']):
        tag=el.tag.rsplit('}',1)[-1]
        if tag=='key':keys[el.attrib['id']]=el.attrib.get('attr.name');el.clear()
        elif tag=='node':
            attrs={keys.get(x.attrib['key']):x.text for x in el.findall(ns+'data')}
            g.add_node(el.attrib['id'],longitude=float(attrs['longitude']),latitude=float(attrs['latitude']))
            el.clear()
        elif tag=='edge':g.add_edge(el.attrib['source'],el.attrib['target']);el.clear()
    return g

def layered_positions(g,dist):
    layers={h:sorted(u for u in g if dist[u]==h) for h in range(32)}
    if nx.is_tree(g):
        root=next(u for u in g if dist[u]==0)
        farthest=max(g,key=lambda u:(dist[u],u))
        spine=set(nx.shortest_path(g,root,farthest));pos={u:(dist[u],0) for u in spine}
        for h,vertices in layers.items():
            others=[u for u in vertices if u not in spine]
            for i,u in enumerate(others):pos[u]=(h,.9*(1+i//2)*(1 if i%2==0 else -1))
        return pos
    def positions():return {u:(h,i-(len(vertices)-1)/2) for h,vertices in layers.items() for i,u in enumerate(vertices)}
    pos=positions()
    for _ in range(6):
        for direction in (range(1,32),range(30,-1,-1)):
            for h in direction:
                def score(u):
                    others=[pos[v][1] for v in g[u] if dist[v]!=h]
                    return (sum(others)/len(others) if others else pos[u][1],-g.degree(u),u)
                layers[h].sort(key=score)
                pos=positions()
    return pos

def draw_edges(ax,g,pos,geo=False):
    simple=[]
    span=max(max(p[0] for p in pos.values())-min(p[0] for p in pos.values()),1)
    for u,v in set(tuple(sorted((u,v))) for u,v in g.edges()):
        count=g.number_of_edges(u,v)
        if u==v:
            radius=span*.012 if geo else .17
            for j in range(count):ax.add_patch(Circle(np.array(pos[u])+[radius,radius],radius=radius*(1+j*.3),fill=False,color='#667789',lw=.8,zorder=1))
        elif count==1:simple.append([pos[u],pos[v]])
        else:
            for curvature in np.linspace(-.18,.18,count):
                ax.add_patch(FancyArrowPatch(pos[u],pos[v],arrowstyle='-',connectionstyle=f'arc3,rad={curvature}',color='#667789',lw=.85,shrinkA=0,shrinkB=0,zorder=1))
    ax.add_collection(LineCollection(simple,colors='#667789',linewidths=.85,zorder=1))

def main():
    palette=plt.get_cmap('YlGnBu')(np.linspace(.20,.98,32));cmap=ListedColormap(palette);norm=BoundaryNorm(np.arange(-.5,32.5),32)
    report=[]
    for slug,city,root,n_expected,m_expected in CASES:
        folder=CITIES/slug
        g=read_topology(folder/'drive_graph.graphml')
        dist=nx.single_source_shortest_path_length(g,root,cutoff=31)
        ego=g.subgraph(dist).copy();del g
        assert len(ego)==n_expected and ego.number_of_edges()==m_expected
        assert max(dist.values())==31
        for u in ego:ego.nodes[u].update(hop_distance=int(dist[u]),is_root=u==root)
        lon=ego.nodes[root]['longitude'];lat=ego.nodes[root]['latitude'];zone=int((lon+180)//6)+1
        epsg=(32600 if lat>=0 else 32700)+zone;project=Transformer.from_crs(4326,epsg,always_xy=True)
        geographic={u:project.transform(ego.nodes[u]['longitude'],ego.nodes[u]['latitude']) for u in ego}
        topological=layered_positions(ego,dist)
        fig=plt.figure(figsize=(18,7.6));gs=fig.add_gridspec(1,2,width_ratios=[1,1.85],left=.045,right=.975,bottom=.23,top=.80,wspace=.15)
        axes=[fig.add_subplot(gs[0,i]) for i in range(2)]
        for ax,pos,geo in zip(axes,[geographic,topological],[True,False]):
            draw_edges(ax,ego,pos,geo)
            ids=[u for u in ego if u!=root];points=np.array([pos[u] for u in ids]);h=np.array([dist[u] for u in ids])
            # Marker area is the square of diameter: +2% diameter per hop.
            sizes=18*1.02**(2*h)
            ax.scatter(points[:,0],points[:,1],s=sizes,c=h,cmap=cmap,norm=norm,edgecolors='white',linewidths=.35,zorder=3)
            frontier=[u for u in ids if dist[u]==31];fxy=np.array([pos[u] for u in frontier])
            ax.scatter(fxy[:,0],fxy[:,1],s=18*1.02**62,facecolors='none',edgecolors='#E67918',linewidths=1.5,zorder=4)
            ax.scatter(*pos[root],marker='*',s=155,c='#C62828',edgecolors='white',linewidths=.65,zorder=6)
            ax.margins(x=.06,y=.16)
            if geo:
                ax.set_aspect('equal');ax.axis('off');ax.set_title('a  Geographic node positions',loc='left',fontsize=12,fontweight='bold',pad=18)
                ax.text(0,1.015,'Edges drawn straight between graph nodes',transform=ax.transAxes,fontsize=9,color='#586779')
                low=np.min(np.array(list(pos.values())),axis=0);high=np.max(np.array(list(pos.values())),axis=0)
                width=high[0]-low[0];height=high[1]-low[1];desired=max(width,height)/4
                scale=next((x for x in [10,20,50,100,200,500,1000,2000,5000,10000] if x>=desired),10000)
                x0=low[0];y0=low[1]-height*.11
                ax.plot([x0,x0+scale],[y0,y0],lw=2,color='#273444',clip_on=False)
                ax.text(x0+scale/2,y0,f'{scale} m',ha='center',va='top',fontsize=9)
                ax.annotate('Root',xy=pos[root],xytext=(12,12),textcoords='offset points',fontsize=9,color='#C62828')
            else:
                ax.set_title('b  Exact graph arranged by hop distance',loc='left',fontsize=12,fontweight='bold',pad=18)
                ax.text(0,1.015,'Each column is one hop layer; all edges are preserved',transform=ax.transAxes,fontsize=9,color='#586779')
                ax.axvspan(30.5,31.5,color='#FBE8D3',alpha=.6,zorder=0)
                ax.set_xlim(-1,32);ax.set_xticks([0,5,10,15,20,25,30,31]);ax.set_xlabel('Shortest-path distance from root (hop)',labelpad=8)
                ax.set_yticks([])
                for side in ['top','right','left']:ax.spines[side].set_visible(False)
                ax.spines['bottom'].set_color('#C5CED9')
        fig.suptitle(f'{city}: 31-hop induced subgraph',x=.045,y=.965,ha='left',fontsize=19,fontweight='bold',color='#203864')
        fig.text(.045,.90,f'Root OSM ID {root}  |  {len(ego)} nodes, {ego.number_of_edges()} edges  |  First unique at k = 31',fontsize=11,color='#586779')
        legend=[Line2D([],[],marker='*',markersize=12,color='#C62828',lw=0,label='Root'),Line2D([],[],marker='o',markersize=7,markerfacecolor='none',markeredgecolor='#E67918',markeredgewidth=1.5,lw=0,label=f'31-hop frontier ({len(frontier)} nodes)')]
        fig.legend(handles=legend,loc='lower left',bbox_to_anchor=(.04,.105),frameon=False,ncol=2,fontsize=10)
        cax=fig.add_axes([.59,.107,.35,.020]);bar=fig.colorbar(ScalarMappable(norm=norm,cmap=cmap),cax=cax,orientation='horizontal',ticks=[0,5,10,15,20,25,31]);bar.ax.set_title('Hop distance from root',fontsize=10,pad=3);bar.outline.set_linewidth(.4)
        fig.text(.045,.067,'Colors encode distance from the root, not each node\u2019s minimum uniqueness hop. Node diameter increases 2% per hop.',fontsize=9,color='#586779')
        fig.text(.045,.035,'Source: stored driving-network graph; OpenStreetMap contributors, ODbL. Coordinates are used only for the geographic panel.',fontsize=9,color='#586779')
        stem=f'{slug}_h31_root_{root}'
        for suffix in ['png','svg']:fig.savefig(BASE/f'{stem}.{suffix}',dpi=300)
        plt.close(fig)
        nx.write_graphml(ego,BASE/f'{stem}.graphml')
        report.append({'city':city,'root':root,'hop':31,'nodes':len(ego),'edges':ego.number_of_edges(),'frontier_nodes':len(frontier),'projected_crs':f'EPSG:{epsg}','stem':stem})
        print(json.dumps(report[-1]),flush=True)
    (BASE/'h31_subgraph_figure_details.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
if __name__=='__main__':main()

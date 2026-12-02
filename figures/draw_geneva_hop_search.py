import paths  # Initialize portable cache before Matplotlib
from graph_geometry import edge_lonlat
import sys
from pathlib import Path
from graph_patterns import canonical_ball
from paths import CITIES,OUTPUT
from collections import Counter
import networkx as nx
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.patches import ConnectionPatch, Rectangle

import igraph as ig
import json
source=ig.Graph.Read_GraphML(str(CITIES/"geneva/drive_graph.graphml"))
coords=np.column_stack([source.vs["longitude"],source.vs["latitude"]])
center=int(np.argmin(np.linalg.norm(coords-np.median(coords,axis=0),axis=1)))
sub=source.induced_subgraph(source.neighborhood(center,order=15))
g=nx.MultiGraph()
g.add_nodes_from(range(sub.vcount()))
g.add_edges_from(sub.get_edgelist())
pos=np.column_stack([sub.vs["longitude"],sub.vs["latitude"]])
factor=np.cos(np.deg2rad(pos[:,1].mean()))
pos[:,0]*=factor
roads=[]
for e in sub.es:
 xy=edge_lonlat(sub,e)
 xy[:,0]*=factor
 roads.append((e.source,e.target,xy))
adj=sub.get_adjlist()
keys=[[canonical_ball(adj,v,h)[0] for v in g] for h in range(1,5)]
counts=[Counter(k) for k in keys]
def profile(v):
 return [c[k[v]] for k,c in zip(keys,counts)]
candidates=[v for v in g if profile(v)[3]==1 and profile(v)[2]>1 and profile(v)[1]>profile(v)[2]]
root=max(candidates,key=lambda v:(min(profile(v)[2],5),-np.linalg.norm(pos[v]-np.median(pos,axis=0))))
fig,axes=plt.subplots(2,2,figsize=(9.1,5.6),facecolor="white")
fig.subplots_adjust(left=.04,right=.82,top=.91,bottom=.15,wspace=.85,hspace=.42)
gray,teal,dark,orange,red="#bdc8cd","#15a38b","#165a55","#ce782c","#b93332"
for h,ax in enumerate(axes.flat,1):
 dist=nx.single_source_shortest_path_length(g,root,cutoff=h)
 others=[v for v in g if v!=root and keys[h-1][v]==keys[h-1][root]]
 ax.add_collection(LineCollection([xy for u,v,xy in roads],colors=gray,linewidths=.85,zorder=1))
 for outer,color,width in [(False,dark,1.8),(True,teal,2.5)]:
  paths=[xy for u,v,xy in roads if u in dist and v in dist and (max(dist[u],dist[v])==h)==outer]
  ax.add_collection(LineCollection(paths,colors=color,linewidths=width,capstyle="round",zorder=2))
 zoom=ax.inset_axes([1.01,.10,.65,.78])
 for outer,color,width in [(False,dark,1.8),(True,teal,2.5)]:
  paths=[xy for u,v,xy in roads if u in dist and v in dist and (max(dist[u],dist[v])==h)==outer]
  straight_edges=[pos[[u,v]] for u,v in g.edges() if u in dist and v in dist and (max(dist[u],dist[v])==h)==outer]
  zoom.add_collection(LineCollection(straight_edges,colors=color,linewidths=width,capstyle="round"))
 zoom.scatter(*pos[list(dist)].T,s=12,c=dark,zorder=3)
 zoom.scatter(*pos[root],s=175 if h==1 else 102,marker="*",c=red,edgecolors="white",linewidths=.7,zorder=10,clip_on=False)
 zoom.autoscale()
 zoom.margins(.26 if h==1 else .15)
 zoom.set_aspect("equal")
 zoom.set_xticks([])
 zoom.set_yticks([])
 for spine in zoom.spines.values():
  spine.set_color("#c8d3d8")
 region=pos[list(dist)]
 lo,hi=region.min(axis=0),region.max(axis=0)
 box_pad=max(max(hi-lo)*.12,max(np.ptp(pos,axis=0))*.018)
 lo,hi=lo-box_pad,hi+box_pad
 ax.add_patch(Rectangle(lo,*(hi-lo),fill=False,edgecolor="#77949d",linewidth=.75,zorder=3))
 for y,target_y in [(lo[1],0),(hi[1],1)]:
  ax.add_artist(ConnectionPatch(xyA=(hi[0],y),xyB=(0,target_y),coordsA=ax.transData,
                                coordsB=zoom.transAxes,color="#91a7af",lw=.65,
                                clip_on=False,zorder=.5))
 inner=list(dist)
 ax.scatter(*pos[inner].T,s=10,c=dark,zorder=3)
 if others:
  ax.scatter(*pos[others].T,s=12,facecolors="white",edgecolors=orange,linewidths=.95,zorder=4)
 ax.scatter(*pos[root],s=120,marker="*",c=red,edgecolors="white",linewidths=.8,zorder=5)
 ax.autoscale()
 ax.margins(.03)
 ax.set_aspect("equal")
 ax.set_axis_off()
 ax.set_title(f"{h} hop"+("s" if h>1 else ""),loc="left",weight="bold",fontsize=15)
 caption=f"{len(others)} other matching junctions" if others else "Unique within the network"
 ax.text(0,-.045,caption,transform=ax.transAxes,color=dark if not others else "#364851",weight="bold",fontsize=9,va="top")
from matplotlib.lines import Line2D
fig.legend([Line2D([],[],marker="*",color=red,ls="",ms=12),Line2D([],[],color=teal,lw=2.5),Line2D([],[],marker="o",mfc="white",mec=orange,ls="",ms=6)],["Selected junction","Roads first included at this hop","Other junctions with the same rooted structure"],loc="lower center",bbox_to_anchor=(.5,.012),ncol=3,fontsize=7,frameon=False)
fig.savefig(OUTPUT/"progressive_uniqueness_geneva.png",dpi=240)
print(root,profile(root),len(g))




from matplotlib.transforms import Bbox
from PIL import Image,ImageChops
target=OUTPUT/'geneva_hop_search'
target.mkdir(exist_ok=True)
for legend in list(fig.legends):
    legend.remove()
for ax in axes.flat:
    ax.set_title('',loc='left')
    for label in list(ax.texts):
        label.remove()
fig.canvas.draw()
for hop,ax in enumerate(axes.flat,1):
    bounds=Bbox.union([a.get_window_extent() for a in [ax,*ax.child_axes]]).transformed(fig.dpi_scale_trans.inverted())
    file=target/f'hop_{hop}.png'
    fig.savefig(file,bbox_inches=bounds,dpi=350,facecolor='white')
    im=Image.open(file).convert('RGB')
    box=ImageChops.difference(im,Image.new('RGB',im.size,'white')).getbbox()
    if box:
        im.crop(box).save(file)
(target/'matching_profile.json').write_text(json.dumps({'root_osm_id':str(sub.vs[root]['id']),'hop_match_counts_including_root':profile(root),'excerpt_hops':15},indent=2),encoding='utf-8')

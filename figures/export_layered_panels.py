import paths  # Initialize portable cache before Matplotlib
from graph_geometry import edge_lonlat
from pathlib import Path
import json
import numpy as np
import igraph as ig
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Line3DCollection,Poly3DCollection
from matplotlib.lines import Line2D
from paths import OUTPUT as out, INPUTS, CITIES, CODE
samples=json.loads((INPUTS/"layered_match_samples.json").read_text())
ref=json.loads((INPUTS/"road_sketch_8_nodes_unique.json").read_text())
edges={tuple(sorted(e)) for e in ref["pattern_edges"]}
first={e for e in edges if 5 in e}
second=first|{(1,2),(2,3)}
third=second|{(1,7),(2,7)}
stages=[first,second,third,third|{(0,3),(0,7)},edges]
positions={5:(.2,.65),3:(-.35,0),2:(.2,0),1:(.85,0),0:(-.35,-.55),7:(.2,-.55),4:(-1,.3),6:(-1,-.3)}
cache={}
fig=plt.figure(figsize=(20,7),facecolor="white")
for k in range(5):
 ax=fig.add_axes([.006+k*.198,.16,.2,.77],projection="3d",computed_zorder=False)
 ax.set_proj_type("ortho")
 ax.view_init(elev=32,azim=-70)
 ax.set_box_aspect((1,1,1.15))
 ax.set_axis_off()
 for layer,(slug,root) in enumerate(samples[k]):
  if slug not in cache:
   cache[slug]=ig.Graph.Read_GraphML(str(CITIES/slug/"drive_graph.graphml"))
  g=cache[slug]
  if isinstance(root,str):
   root=g.vs.find(id=root).index
  vertices=set(g.neighborhood(root,order=20))
  lat=g.vs[root]["latitude"]
  center=np.array([g.vs[root]["longitude"]*np.cos(np.deg2rad(lat)),lat])
  roads=[]
  seen=set()
  for v in vertices:
   for eid in g.incident(v):
    if eid in seen:continue
    seen.add(eid)
    edge=g.es[eid]
    if edge.source not in vertices or edge.target not in vertices:continue
    xy=edge_lonlat(g,edge)
    xy[:,0]*=np.cos(np.deg2rad(lat))
    roads.append(xy-center)
  span=max(abs(np.vstack(roads)).max(),1e-8)
  z=layer * (1.5 / max(1,len(samples[k])-1))
  plane=[(-1.1,-1.1,z),(1.1,-1.1,z),(1.1,1.1,z),(-1.1,1.1,z)]
  ax.add_collection3d(Poly3DCollection([plane],facecolors="#f3f6f7",edgecolors="#bbc9ce",linewidths=.65,alpha=.87,zorder=1+layer*3))
  segments=[np.column_stack([r/span,np.full(len(r),z+.008)]) for r in roads]
  ax.add_collection3d(Line3DCollection(segments,colors="#738b95",linewidths=.4,alpha=.85,zorder=2+layer*3))
  ax.scatter([0],[0],[z+.02],s=38.72,c="#c34837",marker="*",depthshade=False,zorder=3+layer*3)
  ax.text(-1.08,-1.19,z,slug.replace("_"," ").title(),fontsize=6.5 if len(samples[k])>5 else 8,color="#172b35",zorder=3+layer*3)
 # The top layer is the schematic query.
 z=2.25
 previous=stages[k-1] if k else set()
 for a,b in sorted(stages[k]):
  xy=np.array([positions[a],positions[b]])
  if (a,b)==(3,5):xy=np.array([positions[3],(-.35,.65),positions[5]])
  if (a,b)==(1,5):xy=np.array([positions[1],(.85,.65),positions[5]])
  if (a,b)==(1,7):xy=np.array([positions[1],(.85,-.55),positions[7]])
  ax.plot(xy[:,0],xy[:,1],np.full(len(xy),z),color="#18886c" if (a,b) not in previous else "#4d616b",lw=2.6,zorder=50)
 nodes=set().union(*stages[k])
 for v in nodes-{5}:
  ax.scatter(*positions[v],z,s=26.62,c="#344953",depthshade=False,zorder=51)
 ax.scatter(*positions[5],z,s=254.1,c="#c34837",marker="*",edgecolors="white",linewidths=.6,depthshade=False,zorder=53)
 ax.plot([.2,0],[.65,0],[z-.07,(1.5 if len(samples[k])>1 else 0)+.03],color="#c34837",lw=.9,alpha=.65,linestyle=":",zorder=49)
 ax.set(xlim=(-1.2,1.2),ylim=(-1.3,1.2),zlim=(-.15,2.6))
 x=.105+k*.198
fig.savefig(out/"layered_localization_example.png",dpi=220,facecolor="white",bbox_inches="tight",pad_inches=.08)
target=out/"layered_stages"
target.mkdir(exist_ok=True)
fig.canvas.draw()
from PIL import Image,ImageChops
for i,ax in enumerate(fig.axes,1):
 bounds=ax.get_window_extent().transformed(fig.dpi_scale_trans.inverted())
 file=target/f"stage_{i}.png"
 fig.savefig(file,dpi=300,bbox_inches=bounds,pad_inches=0,facecolor="white")
 im=Image.open(file).convert("RGB")
 box=ImageChops.difference(im,Image.new("RGB",im.size,"white")).getbbox()
 im.crop(box).save(file)

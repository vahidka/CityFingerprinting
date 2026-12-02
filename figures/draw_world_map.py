"""World study map with current Excel counts and corrected city geography."""
import paths  # Initialize portable cache before Matplotlib
from pathlib import Path
import argparse,json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.colors import Normalize
from paths import OUTPUT as out,INPUTS,ROOT,sheets
parser=argparse.ArgumentParser()
parser.add_argument('--world-geojson',type=Path,default=ROOT/'data/reference/world_countries.geojson')
args=parser.parse_args()
if not args.world_geojson.exists():
    raise FileNotFoundError('Country outlines are not bundled. Run python figures/download_world_outline.py or pass --world-geojson.')
world=json.loads(args.world_geojson.read_text(encoding='utf-8'))
lookup={row['slug']:row for row in sheets()['City Results']}
rows=[]
for city in json.loads((INPUTS/'city_geography.json').read_text(encoding='utf-8')):
    numeric=lookup[city['slug']]
    rows.append({**city,'nodes':int(numeric['nodes']),'edges':int(numeric['edges']),'degree':2*int(numeric['edges'])/int(numeric['nodes'])})
assert len(rows)==len(lookup)
polygons=[]
for feature in world["features"]:
 geo=feature["geometry"]
 parts=[geo["coordinates"]] if geo["type"]=="Polygon" else geo["coordinates"]
 for polygon in parts:
  ring=np.array(polygon[0])
  if ring[:,1].max()>-60:
   polygons.append(ring)
fig=plt.figure(figsize=(32,17),facecolor="white")
ax=fig.add_axes([.025,.145,.95,.82],facecolor="white")
ax.add_collection(PolyCollection(polygons,facecolors="white",edgecolors="#68747b",linewidths=.75,zorder=1))
ax.set(xlim=(-169,179),ylim=(-58,88))
ax.set_aspect("equal",adjustable="box")
ax.set_xticks([])
ax.set_yticks([])
for spine in ax.spines.values():
 spine.set_visible(False)
counts=np.array([r["edges"] for r in rows])
norm=Normalize(0,counts.max())
cmap=plt.get_cmap("viridis")
max_bubble_area=3375*1.3**2
sizes=np.maximum(18,max_bubble_area*counts/counts.max())
dots=ax.scatter([r["lon"] for r in rows],[r["lat"] for r in rows],s=sizes,c=counts,
                cmap=cmap,norm=norm,edgecolors="white",linewidths=.8,alpha=.95,zorder=4)
texts=[]
for r in rows:
 text=f'{r["name"]}\n{r["edges"]:,}'
 t=ax.text(r["lon"],r["lat"],text,ha="center",va="center",fontsize=20.592,
           color="#20353e",linespacing=1.3,
           bbox=dict(boxstyle="round,pad=.35,rounding_size=.2",facecolor="white",edgecolor="#d7e1e5",linewidth=.6,alpha=.97),zorder=6)
 texts.append(t)
fig.canvas.draw()
renderer=fig.canvas.get_renderer()
anchors=ax.transData.transform([[r["lon"],r["lat"]] for r in rows])
positions=anchors.copy()
dimensions=np.array([[t.get_window_extent(renderer).width+26,t.get_window_extent(renderer).height+26] for t in texts])
rng=np.random.default_rng(17)
positions+=rng.normal(0,45,positions.shape)
boston_index=next(i for i,r in enumerate(rows) if r["slug"]=="boston")
boston_label_position=ax.transData.transform([-48,40])
positions[boston_index]=boston_label_position
bounds=ax.get_window_extent()
# Resolve label overlaps while keeping labels near their geographic anchors.
for iteration in range(1800):
 force=(anchors-positions)*(.003 if iteration<1000 else 0)
 overlaps=0
 for i in range(len(rows)):
  for j in range(i):
   delta=positions[i]-positions[j]
   penetration=(dimensions[i]+dimensions[j])/2-np.abs(delta)
   if np.all(penetration>0):
    overlaps+=1
    dim=int(np.argmin(penetration))
    direction=1 if delta[dim]>=0 else -1
    push=direction*(penetration[dim]*.52+.15)
    force[i,dim]+=push
    force[j,dim]-=push
 # Keep each label clear of every bubble.
 for i in range(len(rows)):
  delta=positions[i]-anchors
  pad=np.sqrt(sizes)*fig.dpi/72/2+8
  penetration=dimensions[i]/2+pad[:,None]-np.abs(delta)
  for j in np.flatnonzero(np.all(penetration>0,axis=1)):
   dim=int(np.argmin(penetration[j]))
   force[i,dim]+=(1 if delta[j,dim]>=0 else -1)*(penetration[j,dim]*.2+.2)
 positions+=np.clip(force,-12,12)
 positions=np.maximum(positions,[bounds.x0,bounds.y0]+dimensions/2+3)
 positions=np.minimum(positions,[bounds.x1,bounds.y1]-dimensions/2-3)
 positions[boston_index]=boston_label_position
# Move any remaining overlapping label to the nearest free position.
for _ in range(3):
 for i in range(len(rows)):
  if i==boston_index:
   continue
  delta=np.abs(positions-positions[i])
  collision=np.all(delta<(dimensions+dimensions[i])/2,axis=1)
  collision[i]=False
  bubble_collision=np.all(np.abs(anchors-positions[i])<dimensions[i]/2+(np.sqrt(sizes)*fig.dpi/72/2+8)[:,None],axis=1)
  if not collision.any() and not bubble_collision.any():
   continue
  found=False
  for radius in np.arange(12,650,12):
   for angle in np.linspace(0,2*np.pi,32,endpoint=False):
    trial=positions[i]+radius*np.array([np.cos(angle),np.sin(angle)])
    if np.any(trial-dimensions[i]/2<[bounds.x0,bounds.y0]) or np.any(trial+dimensions[i]/2>[bounds.x1,bounds.y1]):
     continue
    collision=np.all(np.abs(positions-trial)<(dimensions+dimensions[i])/2,axis=1)
    collision[i]=False
    bubble_collision=np.all(np.abs(anchors-trial)<dimensions[i]/2+(np.sqrt(sizes)*fig.dpi/72/2+8)[:,None],axis=1)
    if not collision.any() and not bubble_collision.any():
     positions[i]=trial
     found=True
     break
   if found:
    break
label_collisions=0
bubble_collisions=0
for i in range(len(rows)):
 collision=np.all(np.abs(positions-positions[i])<(dimensions+dimensions[i])/2,axis=1)
 collision[i]=False
 label_collisions+=int(collision.sum())
 bubble_collisions+=int(np.all(np.abs(anchors-positions[i])<dimensions[i]/2+(np.sqrt(sizes)*fig.dpi/72/2+8)[:,None],axis=1).sum())
assert label_collisions==0, str(label_collisions)+" label overlaps"
assert bubble_collisions==0, str(bubble_collisions)+" bubble overlaps"
for i,t in enumerate(texts):
 t.set_position(ax.transData.inverted().transform(positions[i]))
 xy=ax.transData.inverted().transform(positions[i])
 ax.annotate("",xy=(rows[i]["lon"],rows[i]["lat"]),xytext=xy,
             arrowprops=dict(arrowstyle="-",color="#7e949e",lw=.6,shrinkA=17,shrinkB=2),
             zorder=3)
cax=fig.add_axes([.36,.065,.30,.016])
bar=fig.colorbar(dots,cax=cax,orientation="horizontal")
bar.set_ticks([0,100000,200000,300000,400000])
bar.set_ticklabels(["0","100,000","200,000","300,000","400,000"])
legend_font_size=20.592*.8
bar.ax.tick_params(labelsize=legend_font_size,length=3)
bar.set_label("Number of edges",fontsize=legend_font_size,labelpad=8)
bar.outline.set_visible(False)
legend_ax=fig.add_axes([.74,.035,.23,.09])
legend_ax.set_axis_off()
for x,value in zip([.15,.45,.77],[25000,100000,300000]):
 legend_ax.scatter(x,.6,s=max_bubble_area*value/counts.max(),color="#597d89",edgecolors="white")
 legend_ax.text(x,-.08,f"{value:,}",ha="center",fontsize=legend_font_size,color="#304751")
legend_ax.set(xlim=(0,1),ylim=(-.1,1.2))
legend_ax.text(.5,1.1,"Bubble area follows edge count",ha="center",fontsize=legend_font_size,color="#304751")
fig.savefig(out/"city_networks_world_map.png",dpi=180,facecolor="white",bbox_inches="tight",pad_inches=.1)
(out/"city_networks_world_map_data.json").write_text(json.dumps(rows,indent=2))
print("City count",len(rows))
print("Label overlaps",label_collisions,"Labels on bubbles",bubble_collisions)

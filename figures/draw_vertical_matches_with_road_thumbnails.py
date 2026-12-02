import paths  # Initialize portable cache before Matplotlib
from graph_geometry import edge_lonlat
from pathlib import Path
import json
import os
import numpy as np
import igraph as ig
from pyproj import Transformer
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.offsetbox import OffsetImage, AnnotationBbox
from matplotlib.patches import Rectangle
from matplotlib.transforms import Bbox
import hashlib

from paths import OUTPUT as out, INPUTS, CITIES, CODE, require_current_patterns
require_current_patterns()
thumbs=out/'sketch_match_layered_thumbnails'
thumbs.mkdir(exist_ok=True)
rows=json.loads((INPUTS/'sketch_matches_by_city_data.json').read_text())
records=json.loads((INPUTS/'road_sketch_2hop_four_open_ends_city_matches.json').read_text(encoding='utf-8'))
names={'chigago':'Chicago','newyork':'New York','buenos_aires':'Buenos Aires','mexico_city':'Mexico City'}
lookup={names.get(r['slug'],r['slug'].replace('_',' ').title()):r for r in records}
from pattern_matching import partial_sketch_mapping
scope={'matches': partial_sketch_mapping}
audit=[]
dubai_path=thumbs/'dubai.png'
dubai_before=hashlib.sha256(dubai_path.read_bytes()).hexdigest() if dubai_path.exists() else None
manifest=out/'sketch_match_layered_thumbnails_manifest.json'
previous={item['slug']:item for item in json.loads(manifest.read_text())} if manifest.exists() and os.environ.get('REUSE_MATCH_THUMBNAILS')=='1' else {}
for name,count in rows:
    record=lookup[name]
    slug=record['slug']
    assert count==record['matches']
    layers=count if count<=4 else (5 if count<=6 else (6 if count<=8 else 7))
    spacing_unchanged=slug=='dubai' or layers==1 or previous.get(slug,{}).get('layer_spacing_factor')==1.1
    if spacing_unchanged and slug in previous and previous[slug].get('road_style')=='bold_v2' and previous[slug]['displayed_layers']==layers and (thumbs/(slug+'.png')).exists():
        audit.append(previous[slug])
        continue
    g=ig.Graph.Read_GraphML(str(CITIES/slug/'drive_graph.graphml'))
    adj=g.get_adjlist()
    neighbors=[set(v) for v in adj]
    candidates=[]
    for root_id in record['root_ids']:
        root=g.vs.find(id=root_id).index
        mapping=scope['matches'](root,adj,neighbors)
        assert mapping and len(mapping)==10
        chosen={g.vs[v]['id'] for v in mapping.values()}
        sub=g.induced_subgraph(g.neighborhood(root,order=4))
        lon=np.array(sub.vs['longitude'])
        lat=np.array(sub.vs['latitude'])
        epsg=(32600 if lat.mean()>=0 else 32700)+min(60,int((lon.mean()+180)//6)+1)
        project=Transformer.from_crs(4326,epsg,always_xy=True)
        xy=np.column_stack(project.transform(lon,lat))
        mask=np.array([v in chosen for v in sub.vs['id']])
        paths=[np.column_stack(project.transform(*edge_lonlat(sub,e).T)) for e in sub.es]
        flags=[mask[a] and mask[b] for a,b in sub.get_edgelist()]
        assert sum(flags)==15
        d=np.linalg.norm(xy[mask][:,None]-xy[mask][None,:],axis=2)
        np.fill_diagonal(d,np.inf)
        extent=np.ptp(np.concatenate(paths),axis=0)
        score=d.min()/max(extent)+.08*np.ptp(xy[mask],axis=0).min()/max(extent)
        candidates.append((score,root_id,sub.vs['id'],xy,mask,paths,flags))
    candidates.sort(key=lambda item:-item[0])
    assert layers<=len(candidates)
    fig,ax=plt.subplots(figsize=((3.3 if slug=='dubai' else 2.4),2.35),facecolor='none')
    for level in reversed(range(layers)):
        _,root_id,ids,xy,mask,paths,flags=candidates[level]
        offset=np.array([.19*level,.075*level]) if slug=='dubai' else np.array([.083*level,.145*level])*1.1
        z=10*(layers-level)
        ax.add_patch(Rectangle(offset,1,.82,facecolor='white',edgecolor='#91a8b0',linewidth=.85,zorder=z))
        allxy=np.concatenate(paths)
        center=(allxy.min(axis=0)+allxy.max(axis=0))/2
        span=np.ptp(allxy,axis=0)
        scale=min(.97/max(span[0],1),.79/max(span[1],1))
        def normalize(points):
            return (points-center)*scale+np.array([.5,.41])+offset
        ax.add_collection(LineCollection([normalize(p) for p,f in zip(paths,flags) if not f],colors='#2c414c',linewidths=1.40,zorder=z+1))
        ax.add_collection(LineCollection([normalize(p) for p,f in zip(paths,flags) if f],colors='#00685f',linewidths=2.30,zorder=z+2))
        ax.scatter(*normalize(xy[mask]).T,s=2.4,color='#087f84',zorder=z+3)
        ax.scatter(*normalize(xy[ids.index(root_id)]),s=37,marker='*',color='#ba4f37',edgecolors='white',linewidths=.25,zorder=z+4)
    ax.set(xlim=(-.035,2.20 if slug=='dubai' else 1.54),ylim=(-.035,1.73))
    ax.set_aspect('equal')
    ax.set_axis_off()
    fig.subplots_adjust(.015,.015,.985,.985)
    fig.savefig(thumbs/(slug+'.png'),dpi=150,transparent=True)
    plt.close(fig)
    shown=[item[1] for item in candidates[:layers]]
    assert len(set(shown))==layers
    audit.append({'city':name,'slug':slug,'matches':count,'root_id':shown[0],'context_hop':4,'displayed_layers':layers,'layer_root_ids':shown,'layer_spacing_factor':1 if slug=='dubai' else 1.1,'road_style':'bold_v2'})
    del g,adj,neighbors
    print(name,count,'matches',layers,'distinct layers',flush=True)

plt.rcParams.update({'font.family':'Arial','font.size':14,'axes.labelsize':17})
fig,ax=plt.subplots(figsize=(17.5,7.5),facecolor='white')
fig.subplots_adjust(left=.055,right=.99,bottom=.22,top=.97)
colors=['#123f4b','#167a87','#239ca6']+['#72b6ba']*10
x=np.arange(len(rows))
ax.bar(x,[r[1] for r in rows],width=.55,color=colors,zorder=3)
ax.set(xlim=(-.65,len(rows)-.35),ylim=(0,28.5))
ax.set_yticks([0,5,10,15,20])
ax.set_xticks(x,labels=[r[0] for r in rows],rotation=38,ha='right',fontsize=14)
ax.set_ylabel('Number of matching locations',labelpad=13,color='#263e46')
ax.set_axisbelow(True)
ax.grid(axis='y',color='#e5ecee',linewidth=.8)
ax.tick_params(length=0,pad=9)
for spine in ax.spines.values():
    spine.set_visible(False)
image_boxes=[]
for i,(r,item) in enumerate(zip(rows,audit)):
    count=r[1]
    ax.text(i,count+.22,str(count),ha='center',va='bottom',fontsize=17,fontweight='bold',color='#143b45',zorder=6)
    raster=plt.imread(thumbs/(item['slug']+'.png'))
    box=AnnotationBbox(OffsetImage(raster,zoom=.29),
                       (i,count),xybox=(32 if item['slug']=='dubai' else 0,76),boxcoords='offset points',
                       frameon=False,box_alignment=(.5,.5),pad=0,zorder=5)
    ax.add_artist(box)
    image_boxes.append((box,raster))
# Crop the export to the visible map content without changing any plot positions.
fig.canvas.draw()
renderer=fig.canvas.get_renderer()
# Centre the front map for every city after Dubai, keeping each stack intact.
for i,(box,raster) in enumerate(image_boxes[1:],start=1):
    alpha=raster[:,:,3]>.02
    bottom=np.flatnonzero(alpha.any(axis=1))[-1]
    pixels=np.flatnonzero(alpha[max(0,bottom-1)])
    extent=box.offsetbox.get_window_extent(renderer)
    front_center=extent.x0+(pixels[0]+pixels[-1]+1)/2/raster.shape[1]*extent.width
    bar_center=ax.transData.transform((i,0))[0]
    shift=(bar_center-front_center)*72/fig.dpi
    box.xybox=(shift,76)
    print(rows[i][0],'front map moved right',round(shift,2),'points')
fig.canvas.draw()
renderer=fig.canvas.get_renderer()
# Reduce only the front Dubai map's overhang beyond the left edge of its bar.
first_box,first_raster=image_boxes[0]
alpha=first_raster[:,:,3]>.02
bottom=np.flatnonzero(alpha.any(axis=1))[-1]
bottom_pixels=np.flatnonzero(alpha[max(0,bottom-1)])
extent=first_box.offsetbox.get_window_extent(renderer)
map_left=extent.x0+bottom_pixels[0]/first_raster.shape[1]*extent.width
bar_left=ax.transData.transform((-.55/2,0))[0]
left_overhang=max(0,bar_left-map_left)
shift_points=.60*left_overhang*72/fig.dpi
first_box.xybox=(32+shift_points,76)
fig.canvas.draw()
renderer=fig.canvas.get_renderer()
print('Reduced Dubai left overhang by 60 percent, shifted right',round(shift_points,3),'points')
ink_tops=[]
for box,raster in image_boxes:
    extent=box.offsetbox.get_window_extent(renderer)
    occupied=np.flatnonzero((raster[:,:,3]>.02).any(axis=1))
    ink_tops.append(extent.y1-occupied[0]/raster.shape[0]*extent.height)
full=fig.get_tightbbox(renderer)
cropped=Bbox.from_extents(full.x0,full.y0,full.x1,min(full.y1,max(ink_tops)/fig.dpi))
fig.savefig(out/'sketch_matches_by_city_layered.png',dpi=260,bbox_inches=cropped.padded(.04),pad_inches=0)
(out/'sketch_match_layered_thumbnails_manifest.json').write_text(json.dumps(audit,indent=2))
print('Saved vertical chart with distinct verified matches in the map layers')
if dubai_before is not None and os.environ.get('REUSE_MATCH_THUMBNAILS')=='1' and previous.get('dubai',{}).get('road_style')=='bold_v2':
    assert hashlib.sha256(dubai_path.read_bytes()).hexdigest()==dubai_before
    print('Dubai thumbnail unchanged')

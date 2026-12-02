import paths  # Initialize portable cache before Matplotlib
from graph_geometry import edge_lonlat
from pathlib import Path
import json,sys
import numpy as np
import igraph as ig
from pyproj import Transformer
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.patches import ConnectionPatch, Rectangle

from paths import OUTPUT as out, INPUTS, CITIES, CODE
sys.path.insert(0,str(out.resolve()))
from draw_bangkok_network import prepare
from pattern_matching import partial_sketch_mapping
scope={'matches': partial_sketch_mapping}
records={row['slug']:row for row in json.loads((INPUTS/'road_sketch_2hop_four_open_ends_city_matches.json').read_text(encoding='utf-8'))}
gray,teal,red='#627080','#087f84','#b64f34'
for slug,name,root_id in [('buenos_aires','Buenos Aires','196234917'),('mexico_city','Mexico City','268681183'),('istanbul','Istanbul','1133980538')]:
    data=prepare(slug)
    g=ig.Graph.Read_GraphML(str(CITIES/slug/'drive_graph.graphml'))
    root=g.vs.find(id=root_id).index
    adj=g.get_adjlist()
    assert root_id in records[slug]['root_ids']
    mapping=scope['matches'](root,adj,[set(row) for row in adj])
    assert mapping and len(mapping)==10
    selected={g.vs[j]['id'] for j in mapping.values()}
    sub=g.induced_subgraph(g.neighborhood(root,order=4))
    ids=sub.vs['id']
    lon,lat=np.median(g.vs['longitude']),np.median(g.vs['latitude'])
    zone=min(60,int((lon+180)//6)+1)
    project=Transformer.from_crs(4326,(32600 if lat>=0 else 32700)+zone,always_xy=True)
    positions=np.column_stack(project.transform(sub.vs['longitude'],sub.vs['latitude']))
    center=positions[ids.index(root_id)]
    marked=np.array([v in selected for v in ids])
    assert np.linalg.norm(center-data['positions'][root])<1
    context,highlight=[],[]
    for e in sub.es:
        path=np.column_stack(project.transform(*edge_lonlat(sub,e).T))
        (highlight if marked[e.source] and marked[e.target] else context).append(path)
    assert len(highlight)==15
    fig=plt.figure(figsize=(12.5,7.1),facecolor='white')
    city=fig.add_axes([.03,.075,.62,.83])
    detail=fig.add_axes([.565,.19,.405,.60],facecolor='white',zorder=5)
    city.add_collection(LineCollection(data['roads'],colors=gray,linewidths=.27,alpha=.8))
    city.autoscale()
    city.margins(.055)
    city.set_aspect('equal')
    city.set_axis_off()
    city.scatter(*center,s=110,marker='*',color=red,edgecolors='white',linewidths=.8,zorder=7)
    city.scatter(*center,s=270,facecolors='none',edgecolors=teal,linewidths=1.1,zorder=6)
    detail.add_collection(LineCollection(context,colors=gray,linewidths=1.0,alpha=.82))
    detail.add_collection(LineCollection(highlight,colors=teal,linewidths=2.94,zorder=3))
    detail.scatter(*positions[~marked].T,s=13,color=gray,zorder=2)
    detail.scatter(*positions[marked].T,s=29,color=teal,edgecolors='white',linewidths=.45,zorder=4)
    detail.scatter(*center,s=382.5,marker='*',color=red,edgecolors='white',linewidths=.8,zorder=5)
    detail.autoscale()
    detail.margins(.09)
    detail.set_aspect('equal')
    detail.set(xticks=[],yticks=[])
    for spine in detail.spines.values():
        spine.set_color('#a9bec5')
        spine.set_linewidth(1)
    for endpoint in [(0,.12),(0,.88)]:
        connector=ConnectionPatch(center,endpoint,coordsA='data',coordsB='axes fraction',axesA=city,axesB=detail,color=teal,linewidth=1.05,alpha=.65,zorder=4,clip_on=False,shrinkA=8)
        # Draw the connector above the map but behind the enlarged panel.
        fig.add_artist(connector)
    fig.savefig(out/f'{slug}_sketch_match_city_projection.png',dpi=240,facecolor='white')
    plt.close(fig)
    print(name,root_id,flush=True)

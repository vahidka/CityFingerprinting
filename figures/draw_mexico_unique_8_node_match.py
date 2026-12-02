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
import networkx as nx
record=json.loads((INPUTS/'road_sketch_8_nodes_unique.json').read_text(encoding='utf-8'))
pattern=nx.Graph(record['pattern_edges'])
stubs=set(record['open_nodes'])
root_label=record['root']
nx.set_node_attributes(pattern,{n:n==root_label for n in pattern},'root')
assert len(pattern)==8 and pattern.number_of_edges()==12
gray,teal,red='#627080','#087f84','#b64f34'
for slug,name,root_id in [(record['city'],'Mexico City',record['root_osm_id'])]:
    data=prepare(slug)
    g=ig.Graph.Read_GraphML(str(CITIES/slug/'drive_graph.graphml'))
    root=g.vs.find(id=root_id).index
    adj=g.get_adjlist()
    radius=nx.eccentricity(pattern,root_label)
    assert len(adj[root])==pattern.degree[root_label]
    local=g.induced_subgraph(g.neighborhood(root,order=radius))
    global_indices=[g.vs.find(id=v).index for v in local.vs['id']]
    host=nx.MultiGraph()
    host.add_nodes_from((v,{'root':v==root}) for v in global_indices)
    host.add_edges_from((global_indices[a],global_indices[b]) for a,b in local.get_edgelist())
    matcher=nx.algorithms.isomorphism.MultiGraphMatcher(host,nx.MultiGraph(pattern),node_match=lambda a,b:a['root']==b['root'])
    selected=None
    for hit in matcher.subgraph_isomorphisms_iter():
        inverse={p:v for v,p in hit.items()}
        if all(set(adj[inverse[p]])-hit.keys() for p in stubs):
            selected={g.vs[v]['id'] for v in hit}
            break
    assert selected and len(selected)==8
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
    assert len(highlight)==12
    fig=plt.figure(figsize=(15,5.7),facecolor='white')
    city=fig.add_axes([.012,.04,.40,.92])
    detail=fig.add_axes([.4425,.176,.225,.648],facecolor='white',zorder=5)
    schematic=fig.add_axes([.719,.14,.273,.72],facecolor='white',zorder=7)
    city.add_collection(LineCollection(data['roads'],colors=gray,linewidths=.23,alpha=.8))
    city.autoscale()
    city.margins((1.11 / 1.10 - 1) / 2)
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
    # Use the same node ordering and layout as the query sketch.
    sketch_positions=np.array([(-.12,2.34),(4.05,2.13),(2.25,1.48),(1.05,.82),(-.38,.47),(3.32,.13),(.43,-.64),(2.28,2.91)])
    mapped_edges=[(hit[u],hit[v]) for u,v in host.edges() if u in hit and v in hit]
    assert {frozenset(e) for e in mapped_edges}=={frozenset(e) for e in pattern.edges}
    schematic.add_collection(LineCollection([sketch_positions[list(e)] for e in mapped_edges],
                                             colors=teal,linewidths=2.2))
    schematic.scatter(*sketch_positions.T,s=29,color=teal,zorder=4)
    schematic.scatter(*sketch_positions[root_label],s=240,marker='*',color=red,
                      edgecolors='white',linewidths=.9,zorder=5)
    schematic.autoscale()
    schematic.margins(.13)
    schematic.set_aspect('equal')
    schematic.set(xticks=[],yticks=[])
    for spine in schematic.spines.values():
        spine.set_color('#a9bec5')
        spine.set_linewidth(1)
    footprint=np.concatenate(highlight)
    low=footprint.min(axis=0)
    span=np.ptp(footprint,axis=0)
    pad=.065*span.max()
    corner=low-pad
    dim=span+2*pad
    detail.add_patch(Rectangle(corner,*dim,fill=False,edgecolor=teal,
                              linestyle='--',linewidth=1,alpha=.82,zorder=6))
    detail.set_autoscale_on(False)
    for side in (0,1):
        source=corner+dim*np.array([1,side])
        connector=ConnectionPatch(source,(0,.15+.70*side),coordsA='data',
                                  coordsB='axes fraction',axesA=detail,axesB=schematic,
                                  color=teal,linewidth=1.05,alpha=.72,zorder=6,clip_on=False)
        fig.add_artist(connector)
    fig.canvas.draw()
    road_right = max(road[:, 0].max() for road in data['roads'])
    right_px = city.transData.transform((road_right, center[1]))[0]
    map_right = fig.transFigure.inverted().transform((right_px, 0))[0]
    shift = detail.get_position().x0 - map_right - .012
    assert shift > 0
    for axis in (detail, schematic):
        box = axis.get_position(original=True)
        axis.set_position([box.x0-shift, box.y0, box.width, box.height])
    fig.canvas.draw()
    panels = (city, detail, schematic)
    original_width, original_height = fig.get_size_inches()
    boxes = [ax.get_position() for ax in panels]
    gap_1 = (boxes[1].x0 - boxes[0].x1) * original_width
    gap_2 = (boxes[2].x0 - boxes[1].x1) * original_width
    factors = (1.5, .8, 1.)
    widths = [box.width * original_width * f for box, f in zip(boxes, factors)]
    heights = [box.height * original_height * f for box, f in zip(boxes, factors)]
    offsets = [.08, .08 + widths[0] + gap_1,
               .08 + widths[0] + gap_1 + widths[1] + gap_2/2]
    canvas_width = offsets[-1] + widths[-1] + .08
    canvas_height = max(heights) + .16
    fig.set_size_inches(canvas_width, canvas_height)
    for ax, x, w, h in zip(panels, offsets, widths, heights):
        ax.set_position([x/canvas_width, (canvas_height-h)/(2*canvas_height),
                         w/canvas_width, h/canvas_height])
    fig.canvas.draw()
    positions = [ax.get_position() for ax in panels]
    assert np.allclose([b.width*canvas_width for b in positions], widths)
    assert np.isclose((positions[2].x0-positions[1].x1)*canvas_width, gap_2/2)
    fig.savefig(out/'mexico_city_unique_8_node_projection.png',dpi=240,
                facecolor='white',bbox_inches='tight',pad_inches=.08)
    plt.close(fig)
    print(name,root_id,flush=True)

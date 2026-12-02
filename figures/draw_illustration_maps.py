"""Render the introductory Bangkok map or Ottawa graph construction panels.

The versioned defaults are explicitly documented representative regenerations.
The original crop and source node list were not retained with the paper.
"""
import paths  # Initialize portable cache before Matplotlib
from pathlib import Path
from collections import Counter
import argparse
import json
import numpy as np
import igraph as ig
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from pyproj import Transformer
from paths import CITIES,OUTPUT,ROOT,INPUTS

def selected_graph(graph,selection):
    if 'node_ids' in selection:
        wanted=set(map(str,selection['node_ids']))
        vertices=[v.index for v in graph.vs if str(v['id']) in wanted]
        if len(vertices)!=len(wanted):
            raise ValueError('Selection includes node IDs absent from this graph.')
    elif 'bounds' in selection:
        west,south,east,north=selection['bounds']
        vertices=[v.index for v in graph.vs if west<=float(v['longitude'])<=east and south<=float(v['latitude'])<=north]
    elif 'root_id' in selection and 'hop' in selection:
        root=graph.vs.find(id=str(selection['root_id'])).index
        vertices=graph.neighborhood(root,order=int(selection['hop']))
    else:
        raise ValueError('Selection must define node_ids, bounds, or root_id with hop.')
    sub=graph.induced_subgraph(vertices)
    for field,actual in [('expected_nodes',sub.vcount()),('expected_edges',sub.ecount())]:
        if field in selection and selection[field]!=actual:
            raise ValueError(f'{field} is {actual}, expected {selection[field]}.')
    if not sub.vcount() or not sub.ecount():
        raise ValueError('The selected region is empty.')
    return sub

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--kind',choices=['makkasan','ottawa'],required=True)
    parser.add_argument('--selection',type=Path)
    args=parser.parse_args()
    selection_path=args.selection or INPUTS/f'{args.kind}_selection.json'
    if not selection_path.exists():
        raise FileNotFoundError(f'Original illustration selection is unavailable. Supply --selection with a JSON file using node_ids, bounds, or root_id and hop. Missing file is {selection_path}.')
    selection=json.loads(selection_path.read_text(encoding='utf-8'))
    slug='bangkok' if args.kind=='makkasan' else 'ottawa'
    graph=ig.Graph.Read_GraphML(str(CITIES/slug/'drive_graph.graphml'))
    graph=selected_graph(graph,selection)
    longitude=np.array(graph.vs['longitude'],dtype=float)
    latitude=np.array(graph.vs['latitude'],dtype=float)
    zone=min(60,int((np.median(longitude)+180)//6)+1)
    project=Transformer.from_crs(4326,(32600 if np.median(latitude)>=0 else 32700)+zone,always_xy=True)
    pos=np.column_stack(project.transform(longitude,latitude))
    roads=[]
    straight=[]
    for edge in graph.es:
        a,b=edge.tuple
        if 'geometry_lonlat' in graph.es.attributes():
            path=np.array(json.loads(edge['geometry_lonlat']),dtype=float)
            path=np.column_stack(project.transform(path[:,0],path[:,1]))
        else:
            path=pos[[a,b]]
        roads.append(path)
    grouped=Counter(tuple(sorted(edge.tuple)) for edge in graph.es)
    loop_scale=max(np.ptp(pos,axis=0))*.008
    for (a,b),count in grouped.items():
        if a==b:
            angle=np.linspace(0,2*np.pi,36)
            for index in range(count):
                radius=loop_scale*(1+.25*index)
                straight.append(pos[a]+np.column_stack([radius+radius*np.cos(angle),radius+radius*np.sin(angle)]))
        elif count==1:
            straight.append(pos[[a,b]])
        else:
            delta=pos[b]-pos[a]
            normal=np.array([-delta[1],delta[0]])
            t=np.linspace(0,1,24)[:,None]
            for bend in np.linspace(-.14,.14,count):
                straight.append(pos[a]+t*delta+4*t*(1-t)*bend*normal)
    assert len(straight)==graph.ecount()
    modes=['roads'] if args.kind=='makkasan' else ['roads','graph']
    for i,mode in enumerate(modes,1):
        fig,ax=plt.subplots(figsize=(7,6))
        ax.add_collection(LineCollection(roads if mode=='roads' else straight,colors='#536676',linewidths=1.1))
        if mode=='graph':
            ax.scatter(*pos.T,s=10,color='#16816b',zorder=3)
        ax.autoscale()
        ax.set_aspect('equal')
        ax.margins(.03)
        ax.set_axis_off()
        stem='makkasan_road_network_wide' if args.kind=='makkasan' else f'ottawa_graph_construction_{i}'
        fig.savefig(OUTPUT/f'{stem}.png',dpi=300,facecolor='white',bbox_inches='tight',pad_inches=.03)
        plt.close(fig)
    (OUTPUT/f'{args.kind}_selection_audit.json').write_text(json.dumps({'nodes':graph.vcount(),'edges':graph.ecount(),'source_selection':selection},indent=2),encoding='utf-8')

if __name__=='__main__':
    main()

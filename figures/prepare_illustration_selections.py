"""Recreate the explicitly representative Fig 1 and Fig 3 selections."""
import paths
from pathlib import Path
import argparse
import json
import igraph as ig
import numpy as np
from paths import CITIES,OUTPUT

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=OUTPUT/'reconstructed_selections')
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    graph=ig.Graph.Read_GraphML(str(CITIES/'ottawa/drive_graph.graphml'))
    longitude=np.asarray(graph.vs['longitude'],dtype=float)
    latitude=np.asarray(graph.vs['latitude'],dtype=float)
    anchor=np.array([-75.6901106,45.4208777])
    distance=(longitude-anchor[0])**2*np.cos(np.deg2rad(anchor[1]))**2+(latitude-anchor[1])**2
    exact=[]
    near=[]
    for hop in range(6,17):
        sizes=np.asarray(graph.neighborhood_size(order=hop))
        for root in np.flatnonzero(sizes==273):
            sub=graph.induced_subgraph(graph.neighborhood(int(root),order=hop))
            if sub.ecount()==427:
                exact.append((float(distance[root]),hop,int(root),sub))
        for root in np.argsort(distance,kind='stable')[:50]:
            if 200<=sizes[root]<=350:
                sub=graph.induced_subgraph(graph.neighborhood(int(root),order=hop))
                near.append((abs(sub.vcount()-273)+abs(sub.ecount()-427),float(distance[root]),hop,int(root),sub))
    if exact:
        _,hop,root,sub=min(exact,key=lambda r:(r[0],r[1],str(graph.vs[r[2]]['id'])))
        status='Regenerated representative selection matching the manuscript node and edge counts. The original source node list and crop were not recovered.'
    elif near:
        _,_,hop,root,sub=min(near,key=lambda r:(r[0],r[1],r[2],str(graph.vs[r[3]]['id'])))
        status='Regenerated representative Ottawa neighborhood. The original source node list and crop were not recovered. Counts differ from the original illustration.'
    else:
        raise ValueError('No representative neighborhood satisfies the selection rule for this graph.')
    selection={'root_id':str(graph.vs[root]['id']),'hop':hop,'expected_nodes':sub.vcount(),'expected_edges':sub.ecount(),'node_ids':sorted(map(str,sub.vs['id'])),'status':status,'original_artwork_recovered':False,'selection_method':'Search hop balls from six through sixteen hops for 273 nodes and 427 edges. Choose the matching center nearest the Ottawa boundary label coordinate. Ties use hop and OSM node identity. If there is no exact count match choose a central representative region with at least 200 nodes.','reference_coordinate':anchor.tolist(),'source':'Released Ottawa driving network topology and OpenStreetMap boundary label coordinate','search_exact_candidates':len(exact)}
    (args.output/'ottawa_selection.json').write_text(json.dumps(selection,indent=2),encoding='utf-8')
    graph=ig.Graph.Read_GraphML(str(CITIES/'bangkok/drive_graph.graphml'))
    bounds=[100.528,13.744,100.560,13.766]
    west,south,east,north=bounds
    vertices=[v.index for v in graph.vs if west<=float(v['longitude'])<=east and south<=float(v['latitude'])<=north]
    sub=graph.induced_subgraph(vertices)
    selection={'bounds':bounds,'expected_nodes':sub.vcount(),'expected_edges':sub.ecount(),'status':'Regenerated broader road map around the Makkasan and Ratchathewi illustration area. The original crop was not recovered.','original_artwork_recovered':False,'selection_method':'Explicit geographic rectangle around the landmark area identified in the manuscript caption. Selection is induced on retained driving network nodes inside the rectangle.','source':'Released Bangkok driving network topology and manuscript landmark context'}
    (args.output/'makkasan_selection.json').write_text(json.dumps(selection,indent=2),encoding='utf-8')
    print(args.output)

if __name__=='__main__':
    main()

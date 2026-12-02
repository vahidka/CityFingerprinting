"""Construct the study's undirected driving multigraph from explicit OSM inputs.

No coordinate, length, road category or direction enters graph matching.
Road categories and access tags only determine the retained network.
"""
from pathlib import Path
import collections
import hashlib
import json
import numpy as np
import networkx as nx


def load_sources(source):
    """Load manifest-relative tiles and verify any supplied SHA256 digests."""
    source=Path(source).resolve()
    manifest=json.loads(source.read_text(encoding='utf-8'))
    nodes={};ways={};files=[];dates=[]
    for item in manifest['sources']:
        entry={'path':item} if isinstance(item,str) else item
        p=Path(entry['path'])
        if not p.is_absolute():p=source.parent/p
        content=p.read_bytes();digest=hashlib.sha256(content).hexdigest()
        if entry.get('sha256') and entry['sha256']!=digest:
            raise ValueError(f'Source SHA256 mismatch for {p.name}')
        data=json.loads(content)
        if data.get('remark') or 'elements' not in data:
            raise ValueError(f'Incomplete Overpass response in {p.name}')
        date=data.get('osm3s',{}).get('timestamp_osm_base','unknown');dates.append(date)
        files.append({'path':str(p.resolve()),'sha256':digest,'overpass_server_replication_timestamp':date})
        local={x['id']:x for x in data['elements'] if x['type']=='node'}
        selected=[w for w in data['elements'] if w['type']=='way' and car_way_reason(w.get('tags',{})) is None]
        for w in selected:
            old=ways.get(w['id'])
            if old is None or date>=old[0]:ways[w['id']]=(date,w)
        required={u for w in selected for u in w['nodes']}
        for u in required:
            if u in local:
                old=nodes.get(u)
                if old is None or date>=old[0]:nodes[u]=(date,local[u])
    if not dates:raise ValueError('The source manifest contains no tiles')
    elements=[v[1] for v in nodes.values()]+[v[1] for v in ways.values()]
    requested=manifest.get('requested_osm_snapshot',manifest.get('snapshot',manifest.get('download_snapshot')))
    meta={'files':files,'dates':sorted(set(dates)),
          'requested_osm_snapshot':requested,
          'manifest_sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
    return {'elements':elements,'osm3s':{'timestamp_osm_base':max(dates)}},meta


DRIVABLE = {'motorway','motorway_link','trunk','trunk_link','primary','primary_link',
 'secondary','secondary_link','tertiary','tertiary_link','unclassified','residential',
 'living_street','road'}
DENIED = {'no','private','permit','emergency','agricultural','forestry','delivery','customers'}
SERVICE_EXCLUDED = {'alley','driveway','emergency_access','parking','parking_aisle','private'}

def car_way_reason(tags):
    if tags.get('highway') not in DRIVABLE: return 'non_drive_highway_class'
    if tags.get('area') == 'yes': return 'area_not_linear_road'
    if set(tags.get('service','').split(';')) & SERVICE_EXCLUDED: return 'excluded_service'
    # Specific vehicle permission takes precedence over a general access tag.
    for key in ('motorcar','motor_vehicle','vehicle','access'):
        if key in tags:
            if set(tags[key].split(';')) & DENIED: return 'access_restricted_'+key
            break
    return None

def points_in_ring(points, ring):
    x,y=points[:,0],points[:,1];inside=np.zeros(len(points),dtype=bool)
    boundary=np.zeros(len(points),dtype=bool)
    for (ax,ay),(bx,by) in zip(ring,ring[1:]+ring[:1]):
        dx,dy=bx-ax,by-ay
        cross=(x-ax)*dy-(y-ay)*dx
        boundary |= (np.abs(cross)<1e-14)&(x>=min(ax,bx)-1e-12)&(x<=max(ax,bx)+1e-12)&(y>=min(ay,by)-1e-12)&(y<=max(ay,by)+1e-12)
        if abs(dy)>1e-15: inside ^= ((ay>y)!=(by>y)) & (x < dx*(y-ay)/dy+ax)
    return inside|boundary

def points_in_geometry(points, geom):
    polygons=[geom['coordinates']] if geom['type']=='Polygon' else geom['coordinates']
    answer=np.zeros(len(points),dtype=bool)
    for polygon in polygons:
        local=points_in_ring(points,polygon[0])
        for hole in polygon[1:]:local &= ~points_in_ring(points,hole)
        answer |= local
    return answer

def build_car_graph(source, boundary=None, city="Study area"):
    source=Path(source).resolve()
    data,source_meta=load_sources(source)
    manifest=json.loads(source.read_text(encoding='utf-8'))
    boundary_name=manifest.get('boundary',manifest.get('boundary_cache'))
    if boundary is None and boundary_name is None:
        raise ValueError('Supply the boundary path or include it in the source manifest')
    boundary=Path(boundary) if boundary is not None else source.parent/boundary_name
    if manifest.get('boundary_sha256') and hashlib.sha256(boundary.read_bytes()).hexdigest()!=manifest['boundary_sha256']:
        raise ValueError('Boundary SHA256 mismatch')
    geo=json.loads(boundary.read_text(encoding='utf-8'))
    if isinstance(geo,list):
        choices=[x for x in geo if x.get('geojson',{}).get('type') in ('Polygon','MultiPolygon')]
        if not choices:raise ValueError('Boundary cache contains no polygon')
        chosen=choices[0];geometry=chosen['geojson']
    else:chosen={};geometry=geo.get('geometry',geo)
    if manifest.get('country_code'):
        actual=chosen.get('address',{}).get('country_code','').lower()
        if actual!=manifest['country_code'].lower():
            raise ValueError('Boundary country does not match the source manifest')
    expected_id=manifest.get('osm_id',manifest.get('boundary_osm_id'))
    if expected_id is not None and int(chosen.get('osm_id',-1))!=int(expected_id):
        raise ValueError('Boundary OSM identifier does not match the source manifest')
    if manifest.get('osm_ids') and sorted(chosen.get('osm_ids',[]))!=sorted(manifest['osm_ids']):
        raise ValueError('Composite boundary OSM identifiers do not match the source manifest')
    raw_nodes={x['id']:x for x in data['elements'] if x['type']=='node'}
    raw=nx.Graph();rejected=collections.Counter();kept=collections.Counter();way_count=0;duplicated_segments=0
    for way in data['elements']:
        if way['type']!='way':continue
        tags=way.get('tags',{});reason=car_way_reason(tags)
        if reason:rejected[reason]+=1;continue
        way_count+=1;kept[tags['highway']]+=1
        for u,v in zip(way['nodes'],way['nodes'][1:]):
            if u==v:continue
            if u not in raw_nodes or v not in raw_nodes:raise ValueError('Incomplete cached way geometry')
            if raw.has_edge(u,v):duplicated_segments+=1
            raw.add_edge(u,v)
    ids=sorted(raw);coords=np.array([[raw_nodes[u]['lon'],raw_nodes[u]['lat']] for u in ids])
    inside=set(u for u,ok in zip(ids,points_in_geometry(coords,geometry)) if ok)
    cut={u for u in inside if any(v not in inside for v in raw[u])}
    raw=raw.subgraph(inside).copy();raw.remove_nodes_from(list(nx.isolates(raw)))
    endpoints={u for u in raw if raw.degree(u)!=2 or u in cut}
    pure_cycle_nodes=set()
    for comp in nx.connected_components(raw):
        if all(raw.degree(u)==2 for u in comp):pure_cycle_nodes.update(comp);endpoints.update(comp)
    graph=nx.MultiGraph(city=city,matching='rooted topology only',directed_model=False,
        source_osm_date=data.get('osm3s',{}).get('timestamp_osm_base','unknown'))
    for u in sorted(endpoints):
        graph.add_node(u,longitude=float(raw_nodes[u]['lon']),latitude=float(raw_nodes[u]['lat']),
                       boundary_cut=u in cut,pure_cycle_component=u in pure_cycle_nodes)
    visited=set()
    def edge(u,v):return (min(u,v),max(u,v))
    for u in sorted(endpoints):
        for v in sorted(raw[u]):
            if edge(u,v) in visited:continue
            path=[u,v];visited.add(edge(u,v));previous,current=u,v
            while current not in endpoints:
                following=next(w for w in raw[current] if w!=previous)
                visited.add(edge(current,following));path.append(following);previous,current=current,following
            graph.add_edge(u,current,raw_osm_nodes=json.dumps(path),
                geometry_lonlat=json.dumps([[raw_nodes[w]['lon'],raw_nodes[w]['lat']] for w in path]))
    assert len(visited)==raw.number_of_edges()
    assert graph.number_of_nodes()>0
    effective=source_meta['requested_osm_snapshot'] or data.get('osm3s',{}).get('timestamp_osm_base','unknown')
    graph.graph['source_osm_date']=effective
    info={'source_osm_timestamp':effective,
          'boundary_name':chosen.get('display_name','provided polygon'),'boundary_osm_id':chosen.get('osm_id'),
          'boundary_osm_ids':chosen.get('osm_ids'),
          'source_sha256':source_meta['manifest_sha256'],'source_files':source_meta['files'],'source_dates':([effective] if source_meta['requested_osm_snapshot'] else source_meta['dates']),
          'requested_osm_snapshot':source_meta['requested_osm_snapshot'],
          'overpass_server_replication_dates':source_meta['dates'],'source_coverage_note':'The retained road universe is inherited from the source download. Filtering cannot restore roads missing from the historical query.',
          'boundary_sha256':hashlib.sha256(boundary.read_bytes()).hexdigest(),
          'source_cache':str(source.resolve()),'boundary_cache':str(boundary.resolve()),
          'accepted_way_count':way_count,'accepted_highway_counts':dict(kept),'excluded_way_counts':dict(rejected),
          'raw_inside_nodes':raw.number_of_nodes(),'raw_inside_edges':raw.number_of_edges(),
          'duplicate_raw_segments_collapsed':duplicated_segments,'shape_nodes_suppressed':raw.number_of_nodes()-graph.number_of_nodes(),
          'boundary_cut_nodes':sum(graph.nodes[u]['boundary_cut'] for u in graph),
          'pure_cycle_nodes_preserved':len(pure_cycle_nodes),'geometric_consolidation':False,
          'filter_policy':'public car streets; service/track/pedestrian classes excluded; specific motorcar access takes precedence; destination access allowed; conditional restrictions not evaluated',
          'matching_policy':'undirected induced rooted multigraph; no attributes; all graph nodes are candidates; all components retained'}
    return graph,info


def topology_sha256(graph):
    """Digest labelled multigraph topology independently of serialization order."""
    nodes=sorted(str(u) for u in graph)
    edges=collections.Counter(tuple(sorted((str(u),str(v)))) for u,v in graph.edges())
    payload={'nodes':nodes,'edges':[(u,v,count) for (u,v),count in sorted(edges.items())]}
    return hashlib.sha256(json.dumps(payload,separators=(',',':')).encode()).hexdigest()


def graph_from_workbooks(nodes_workbook, edges_workbook, *, city='Study area'):
    """Replay exact topology from the published numeric Excel workbooks.

    Original node workbooks use the 23 field Dugumler schema. The separate
    topology workbook uses Edges with source, target and key columns. IDs are
    read as integers rather than compared through Excel display formatting.
    """
    from openpyxl import load_workbook
    graph=nx.MultiGraph(city=city,matching='rooted topology only',directed_model=False)
    node_book=load_workbook(nodes_workbook,read_only=True,data_only=True)
    expected_degrees={}
    try:
        name='Dugumler' if 'Dugumler' in node_book.sheetnames else 'Nodes'
        rows=node_book[name].iter_rows(values_only=True)
        header=next(rows)
        if name=='Dugumler':
            if len(header)!=23 or header[0]!='OSM dugum ID':
                raise ValueError('Unrecognized original node workbook schema')
            node_column,degree_column,cut_column,lon_column,lat_column=0,3,18,21,22
        else:
            columns={str(value).strip().lower():i for i,value in enumerate(header)}
            node_column=columns['osmid'];degree_column=columns.get('degree')
            cut_column=columns.get('boundary_cut');lon_column=columns.get('longitude');lat_column=columns.get('latitude')
        for row in rows:
            if row[node_column] is None:continue
            u=int(row[node_column])
            if u in graph:raise ValueError(f'Duplicate node ID {u}')
            if lon_column is None or lat_column is None:raise ValueError('Node coordinates are required by the published result schema')
            raw_cut=row[cut_column] if cut_column is not None else False
            cut=str(raw_cut).lower() in {'true','1','1.0','yes'}
            graph.add_node(u,longitude=float(row[lon_column]),latitude=float(row[lat_column]),boundary_cut=cut)
            if degree_column is not None:expected_degrees[u]=int(row[degree_column])
    finally:
        node_book.close()
    edge_book=load_workbook(edges_workbook,read_only=True,data_only=True)
    try:
        rows=edge_book['Edges'].iter_rows(values_only=True)
        columns={str(value).strip().lower():i for i,value in enumerate(next(rows))}
        for row in rows:
            if row[columns['source']] is None:continue
            u,v=int(row[columns['source']]),int(row[columns['target']])
            key=str(row[columns['key']])
            if u not in graph or v not in graph:raise ValueError('Edge references a node missing from the node workbook')
            if graph.has_edge(u,v,key):raise ValueError('Duplicate edge key within a node pair')
            graph.add_edge(u,v,key=key)
    finally:
        edge_book.close()
    if expected_degrees and any(graph.degree(u)!=degree for u,degree in expected_degrees.items()):
        raise ValueError('Excel edge topology disagrees with the saved node degrees')
    info={'input_format':'published numeric Excel node and topology workbooks',
          'node_workbook_sha256':hashlib.sha256(Path(nodes_workbook).read_bytes()).hexdigest(),
          'edge_workbook_sha256':hashlib.sha256(Path(edges_workbook).read_bytes()).hexdigest(),
          'topology_sha256':topology_sha256(graph),
          'matching_policy':'undirected induced rooted multigraph, all retained components, no attributes'}
    return graph,info


"""Geometry fallback for graph topology replay from Excel."""
import json
import numpy as np

def edge_lonlat(graph,edge):
    if 'geometry_lonlat' in graph.es.attributes() and edge['geometry_lonlat']:
        return np.asarray(json.loads(edge['geometry_lonlat']),dtype=float)
    return np.asarray([(float(graph.vs[v]['longitude']),float(graph.vs[v]['latitude'])) for v in edge.tuple],dtype=float)

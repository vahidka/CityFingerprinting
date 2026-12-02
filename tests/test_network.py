import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

class CoreTestCase(unittest.TestCase):
    def setUp(self):
        # Default Windows temporary directory ACLs may not permit sandboxed subprocesses.
        # Ordinary mkdir preserves the working directory's inherited permissions.
        import os, uuid, shutil
        base=Path(os.environ.get('ROAD_FINGERPRINT_TEST_TMP',Path.cwd()/'.test_workspace')).resolve()
        base.mkdir(parents=True,exist_ok=True)
        self.tmp_path=base/('core-test-'+uuid.uuid4().hex)
        self.tmp_path.mkdir()
        def cleanup():
            target=self.tmp_path.resolve()
            if target.parent!=base or not target.name.startswith('core-test-'):
                raise ValueError('Unexpected test cleanup target')
            shutil.rmtree(target)
        self.addCleanup(cleanup)
        self.monkeypatch=SimpleNamespace(setattr=self._setattr)
    def _setattr(self,obj,name,value):
        self.enterContext(mock.patch.object(obj,name,value))

import hashlib
import json
import networkx as nx
from road_fingerprinting.network import build_car_graph, car_way_reason, topology_sha256

def write_inputs(tmp_path, ways, coordinates):
    nodes = [{'type': 'node', 'id': u, 'lon': xy[0], 'lat': xy[1]} for u, xy in coordinates.items()]
    raw = {'osm3s': {'timestamp_osm_base': '2026-12-02T21:21:44Z'}, 'elements': nodes + ways}
    source = tmp_path / 'roads.json'
    source.write_text(json.dumps(raw))
    boundary = {'osm_type': 'relation', 'osm_id': 2192363, 'address': {'country_code': 'dk'}, 'geojson': {'type': 'Polygon', 'coordinates': [[[-2, -2], [4, -2], [4, 2], [-2, 2], [-2, -2]]]}, 'display_name': 'Explicit test boundary'}
    (tmp_path / 'boundary.json').write_text(json.dumps([boundary]))
    manifest = {'sources': [{'path': 'roads.json', 'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}], 'boundary': 'boundary.json', 'osm_id': 2192363, 'country_code': 'dk', 'requested_osm_snapshot': '2026-10-24T21:29:06Z'}
    path = tmp_path / 'source.json'
    path.write_text(json.dumps(manifest))
    return path

def way(identifier, nodes, **tags):
    return {'type': 'way', 'id': identifier, 'nodes': nodes, 'tags': {'highway': 'residential', **tags}}

class Tests(CoreTestCase):

    def test_simplification_preserves_parallel_roads_and_loops(self):
        tmp_path = self.tmp_path
        coordinates = {1: (0, 0), 2: (1, 1), 3: (2, 0), 4: (1, -1), 5: (-1, 0), 6: (3, 0), 7: (0, 1), 8: (-1, 1)}
        path = write_inputs(tmp_path, [way(1, [1, 2, 3]), way(2, [1, 4, 3]), way(3, [1, 5]), way(4, [3, 6]), way(5, [1, 7, 8, 1])], coordinates)
        graph, info = build_car_graph(path, city='Example')
        assert set(graph) == {1, 3, 5, 6}
        assert graph.number_of_edges(1, 3) == 2
        assert nx.number_of_selfloops(graph) == 1
        assert graph.number_of_edges() == 5
        assert info['source_osm_timestamp'] == '2026-10-24T21:29:06Z'
        assert info['overpass_server_replication_dates'] == ['2026-12-02T21:21:44Z']

    def test_isolated_cycle_is_not_suppressed(self):
        tmp_path = self.tmp_path
        path = write_inputs(tmp_path, [way(1, [1, 2, 3, 1])], {1: (0, 0), 2: (1, 0), 3: (0, 1)})
        graph, info = build_car_graph(path)
        assert len(graph) == 3 and graph.number_of_edges() == 3
        assert info['pure_cycle_nodes_preserved'] == 3

    def test_access_precedence_and_road_classes(self):
        assert car_way_reason({'highway': 'residential', 'access': 'private'}) is not None
        assert car_way_reason({'highway': 'residential', 'access': 'private', 'motorcar': 'yes'}) is None
        assert car_way_reason({'highway': 'residential', 'access': 'yes', 'motorcar': 'no'}) is not None
        assert car_way_reason({'highway': 'footway', 'motorcar': 'yes'}) is not None
        assert car_way_reason({'highway': 'residential', 'access': 'destination'}) is None

    def test_wrong_country_and_changed_source_hash_are_rejected(self):
        tmp_path = self.tmp_path
        path = write_inputs(tmp_path, [way(1, [1, 2])], {1: (0, 0), 2: (1, 0)})
        manifest = json.loads(path.read_text())
        manifest['country_code'] = 'us'
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'country'):
            build_car_graph(path)
        manifest['country_code'] = 'dk'
        path.write_text(json.dumps(manifest))
        (tmp_path / 'roads.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'SHA256'):
            build_car_graph(path)

    def test_topology_digest_ignores_serialization_order_but_retains_multiplicity(self):
        a = nx.MultiGraph()
        a.add_nodes_from([3, 1, 2])
        a.add_edges_from([(1, 2), (1, 2), (3, 3)])
        b = nx.MultiGraph()
        b.add_nodes_from([2, 3, 1])
        b.add_edges_from([(3, 3), (2, 1), (2, 1)])
        assert topology_sha256(a) == topology_sha256(b)
        b.remove_edge(2, 1)
        assert topology_sha256(a) != topology_sha256(b)

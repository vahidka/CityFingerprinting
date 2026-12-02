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

import networkx as nx
from road_fingerprinting.analysis import analyze_graph, minimum_unique_hops, nx_rooted_match

def brute_hops(graph):
    result = {}
    for u in graph:
        result[u] = None
        for h in range(1, max(2, len(graph))):
            if all((not nx_rooted_match(graph, u, v, h) for v in graph if v != u)):
                result[u] = h
                break
    return result

class Tests(CoreTestCase):

    def test_exact_hops_against_independent_vf2(self):
        for graph in [nx.MultiGraph(nx.cycle_graph(8)), nx.MultiGraph(nx.path_graph(5)), nx.MultiGraph(nx.frucht_graph()), nx.MultiGraph(nx.disjoint_union(nx.path_graph(3), nx.path_graph(3))), nx.MultiGraph([(0, 1), (0, 1), (1, 2), (2, 2)]), nx.MultiGraph([(0, 0)])]:
            assert minimum_unique_hops(graph) == brute_hops(graph)

    def test_random_multigraphs_and_isolated_vertices(self):
        import random
        generator = random.Random(20261203)
        for _ in range(8):
            graph = nx.MultiGraph()
            graph.add_nodes_from(range(6))
            for u in graph:
                for v in range(u, 6):
                    if generator.random() < 0.22:
                        graph.add_edge(u, v)
                        if generator.random() < 0.2:
                            graph.add_edge(u, v)
            assert minimum_unique_hops(graph) == brute_hops(graph)

    def test_node_labels_do_not_change_uniqueness(self):
        graph = nx.MultiGraph(nx.frucht_graph())
        relabel = {u: 1000 + 17 * u for u in graph}
        old = minimum_unique_hops(graph)
        new = minimum_unique_hops(nx.relabel_nodes(graph, relabel))
        assert {u: new[relabel[u]] for u in graph} == old

    def test_checkpoint_resume_preserves_exact_result(self):
        tmp_path = self.tmp_path
        graph = nx.MultiGraph([(0, 1), (0, 1), (1, 2), (2, 2)])
        for u in graph:
            graph.nodes[u].update(longitude=float(u), latitude=0.0, boundary_cut=False)
        first = analyze_graph(graph, output_dir=tmp_path / 'first', checkpoint_dir=tmp_path / 'checkpoints', include_distances=False, validate=False, progress=False)
        second = analyze_graph(graph, output_dir=tmp_path / 'second', checkpoint_dir=tmp_path / 'checkpoints', include_distances=False, validate=False, progress=False)
        assert first['nodes'] == second['nodes']
        assert first['hop_coverage'] == second['hop_coverage']
        assert (tmp_path / 'second/drive_nodes.csv').exists()
        assert {int(row['osmid']): row['minimum_unique_hop'] for row in first['nodes']} == brute_hops(graph)

    def test_rejects_empty_and_directed_graphs(self):
        with self.assertRaises(ValueError):
            minimum_unique_hops(nx.MultiGraph())
        with self.assertRaises(ValueError):
            minimum_unique_hops(nx.MultiDiGraph([(1, 2)]))

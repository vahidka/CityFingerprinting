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

import math
import numpy as np
from road_fingerprinting import expected_h as model

class Tests(CoreTestCase):

    def test_conditional_expectation_with_nonunique_probability_mass(self):
        self.assertAlmostEqual(model.conditional_mean([0.2, 0.6, 0.9], 3), (0.2 + 2 * 0.4 + 3 * 0.3) / 0.9)
        assert model.conditional_mean([0, 0], 2) is None

    def test_motif_closure_preserves_degree_distribution_and_clustering(self):
        record = {'slug': 'test', 'nodes': 100, 'edges': 160, 'degree_counts': {'3': 80, '4': 20}}
        n, root, edge, triangle, parameters = model.motif_laws(record, 0.05)
        assert n == 100
        self.assertAlmostEqual(sum((p for s, t, p in root if s + 2 * t == 3)), 0.8)
        self.assertAlmostEqual(sum((p for s, t, p in root if s + 2 * t == 4)), 0.2)
        self.assertAlmostEqual(sum((p for s, t, p in edge)), 1)
        self.assertAlmostEqual(sum((p for s, t, p in triangle)), 1)
        self.assertAlmostEqual(parameters['recovered_mean_clustering'], 0.05)
        self.assertAlmostEqual(parameters['mean_degree'], 3.2)

    def test_mixture_is_applied_before_conditioning(self):
        monkeypatch = self.monkeypatch
        cdfs = {0.02: [0.1, 0.2], 0.05: [0.2, 0.8], 0.08: [0.5, 1.0]}
        monkeypatch.setattr(model, 'run_city', lambda record, C, args: {'curves': [{'raw_F_h': x} for x in cdfs[C]]})
        result = model.evaluate_city({'slug': 'test', 'degree_counts': {'3': 10}}, model.ModelConfig(horizon=2))
        expected = 2 - (0.1 + 4 * 0.2 + 0.5) / (0.2 + 4 * 0.8 + 1)
        self.assertAlmostEqual(result['previous_model_expected_h_approx'], expected)
        separate = (model.conditional_mean(cdfs[0.02], 2) + 4 * model.conditional_mean(cdfs[0.05], 2) + model.conditional_mean(cdfs[0.08], 2)) / 6
        assert not math.isclose(expected, separate, abs_tol=1e-05)

    def test_seeded_particle_evaluation_is_reproducible(self):
        record = {'slug': 'test', 'nodes': 100, 'edges': 160, 'degree_counts': {'3': 80, '4': 20}}
        config = model.ModelConfig(branches=256, roots=512, horizon=6)
        first = model.evaluate_city(record, config)
        second = model.evaluate_city(record, config)
        assert first['prior_mixed_cdf'] == second['prior_mixed_cdf']
        assert first['previous_model_expected_h_approx'] == second['previous_model_expected_h_approx']
        assert np.all(np.diff(first['prior_mixed_cdf']) >= 0)

    def test_features_keep_degree_and_hop_populations_separate(self):
        rows = [{'degree': k, 'minimum_unique_hop': h, 'local_clustering': 0} for k, h in [(1, 1), (3, 2), (3, 2), (3, None)]]
        feature = model.features_from_analysis({'summary': {'nodes': 4, 'edges': 5}, 'nodes': rows}, slug='test')
        assert feature['degree_counts'] == {'1': 1, '3': 3}
        assert feature['finite_hop_nodes'] == 3
        self.assertAlmostEqual(feature['finite_hop_mean'], 5 / 3)
        assert feature['finite_hop_q99'] == 2

    def test_rejects_inconsistent_degree_counts(self):
        with self.assertRaisesRegex(ValueError, 'twice'):
            model.motif_laws({'degree_counts': {'3': 10}, 'edges': 20}, 0.05)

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

import json
import numpy as np
from road_fingerprinting import download
from road_fingerprinting.network import points_in_geometry

def boundary(identifier=2192363, country='dk', offset=0):
    return {'osm_type': 'relation', 'osm_id': identifier, 'address': {'country_code': country}, 'geojson': {'type': 'Polygon', 'coordinates': [[[offset, 0], [offset + 0.01, 0], [offset + 0.01, 0.01], [offset, 0.01], [offset, 0]]]}}

class Tests(CoreTestCase):

    def test_explicit_country_and_identity_prevent_wrong_copenhagen(self):
        entry = {'osm_type': 'relation', 'osm_id': 2192363, 'country_code': 'dk'}
        with self.assertRaises(ValueError):
            download.validate_boundary(boundary(175928, 'us'), entry)
        with self.assertRaises(ValueError):
            download.validate_boundary(boundary(2192363, 'us'), entry)
        assert download.validate_boundary(boundary(), entry)['osm_id'] == 2192363

    def test_mumbai_union_uses_both_requested_districts(self):
        entry = {'osm_type': 'relation', 'osm_ids': [7964376, 7964375], 'country_code': 'in', 'name': 'Mumbai'}
        result = download.select_boundary([boundary(7964376, 'in', 0), boundary(7964375, 'in', 1)], entry)
        assert result['osm_ids'] == [7964376, 7964375]
        assert points_in_geometry(np.array([[0.005, 0.005], [1.005, 0.005], [0.5, 0.005]]), result['geojson']).tolist() == [True, True, False]

    def test_fixed_snapshot_and_cache_fingerprint(self):
        tmp_path = self.tmp_path
        monkeypatch = self.monkeypatch
        entry = {'slug': 'copenhagen', 'name': 'Copenhagen', 'osm_type': 'relation', 'osm_id': 2192363, 'country_code': 'dk', 'snapshot': '2026-10-24T21:29:06Z'}
        path = tmp_path / 'archived.json'
        path.write_text(json.dumps([boundary()]))
        requests = []

        def fake(url, data=None, **kwargs):
            requests.append(data)
            return {'elements': [], 'osm3s': {'timestamp_osm_base': '2026-12-02T21:21:44Z'}}
        monkeypatch.setattr(download, 'request_json', fake)
        output = tmp_path / 'source'
        manifest = download.download_city(entry, output, boundary_file=path, min_interval=0)
        assert len(requests) == 1
        first = json.loads(manifest.read_text())
        assert first['requested_osm_snapshot'] == entry['snapshot']
        assert first['sources'][0]['path'] == 'roads_00_00.json'
        download.download_city(entry, output, boundary_file=path, min_interval=0)
        assert len(requests) == 1
        entry['snapshot'] = '2026-10-25T21:29:06Z'
        download.download_city(entry, output, boundary_file=path, min_interval=0)
        assert len(requests) == 2

    def test_historical_date_is_in_the_overpass_query(self):
        query = download.tile_query('2026-10-24T21:29:06Z', [55, 12, 56, 13])
        assert '[date:"2026-10-24T21:29:06Z"]' in query
        assert 'residential' in query and '(._;>;);out body qt;' in query

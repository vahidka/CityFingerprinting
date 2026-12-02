"""Portable paths and numerical adapters for the figure entry points.

The published Excel workbook is the authoritative numerical input. Temporary
JSON adapters are generated into the ignored cache and are never release data.
"""
from pathlib import Path
from collections import defaultdict
import csv
import json
import os
import shutil

CODE = Path(__file__).resolve().parent
ROOT = CODE.parent
CITIES = Path(os.environ.get('ROAD_FINGERPRINT_CITIES', ROOT/'data/cities')).resolve()
OUTPUT = Path(os.environ.get('ROAD_FINGERPRINT_FIGURES', ROOT/'generated/figures')).resolve()
CACHE = Path(os.environ.get('ROAD_FINGERPRINT_CACHE', ROOT/'.cache/figures')).resolve()
WORKBOOK = Path(os.environ.get('ROAD_FINGERPRINT_RESULTS', ROOT/'results/reproducibility_summary.xlsx')).resolve()
DEFAULT_PATTERN_INPUTS=CODE/'inputs/current' if (CODE/'inputs/current').is_dir() else CODE/'inputs'
PATTERN_INPUTS = Path(os.environ.get('ROAD_FINGERPRINT_PATTERN_INPUTS', DEFAULT_PATTERN_INPUTS)).resolve()
INPUTS = CACHE/'inputs'
for folder in [OUTPUT, CACHE, INPUTS, CACHE/'matplotlib']:
    folder.mkdir(parents=True, exist_ok=True)
os.environ.setdefault('MPLCONFIGDIR', str(CACHE/'matplotlib'))
for path in (CODE/'inputs').glob('*.json'):
    shutil.copyfile(path, INPUTS/path.name)
if PATTERN_INPUTS != CODE/'inputs':
    for path in PATTERN_INPUTS.glob('*.json'):
        shutil.copyfile(path, INPUTS/path.name)

_sheets = None

def sheets():
    global _sheets
    if _sheets is None:
        if not WORKBOOK.exists():
            raise FileNotFoundError(f'Numerical workbook is missing at {WORKBOOK}. Set ROAD_FINGERPRINT_RESULTS or export the results workbook first.')
        import openpyxl
        workbook = openpyxl.load_workbook(WORKBOOK, read_only=True, data_only=True)
        _sheets = {}
        for sheet in workbook:
            values = sheet.iter_rows(values_only=True)
            header = next(values)
            _sheets[sheet.title] = [dict(zip(header, row)) for row in values if any(value is not None for value in row)]
        workbook.close()
    return _sheets

def city_hop_counts(slug):
    return {int(row['hop']): int(row['node_count']) for row in sheets()['Hop Counts'] if row['slug'] == slug}

def prepare_numeric_inputs():
    data = sheets()
    cities = data['City Results']
    percentiles = sorted({int(row['percentile']) for row in data['Quantiles']})
    quantiles = defaultdict(dict)
    for row in data['Quantiles']:
        quantiles[row['slug']][int(row['percentile'])] = int(row['hop'])
    hops = defaultdict(dict)
    for row in data['Hop Counts']:
        hops[row['slug']][str(int(row['hop']))] = int(row['node_count'])
    quantile_payload = {'percentiles': percentiles, 'quantile_method': 'nearest rank', 'cities': []}
    feature_payload = {'cities': []}
    for row in cities:
        slug = row['slug']
        finite = int(row['finite_hop_nodes'])
        q = {'slug': slug, 'city': row['city'], 'nodes': finite,
             'max_hop': int(row['max_hop']), 'hop_quantiles': [quantiles[slug][p] for p in percentiles]}
        quantile_payload['cities'].append(q)
        feature_payload['cities'].append({**row, 'name': row['city'], 'finite_hop_counts': hops[slug]})
        assert sum(hops[slug].values()) == finite
    if len(cities) == 53:
        corrected = next(row for row in cities if row['slug'] == 'copenhagen')
        assert (int(corrected['nodes']), int(corrected['edges']), int(corrected['finite_hop_nodes']), int(corrected['finite_hop_q99']), int(corrected['max_hop'])) == (7137, 10411, 6789, 5, 7)
    for name, payload in [('city_hop_percentiles.json', quantile_payload), ('expected_h_city_features.json', feature_payload)]:
        (INPUTS/name).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding='utf-8')

def require_current_patterns(global_patterns=False):
    status_path = INPUTS/'pattern_status.json'
    status = json.loads(status_path.read_text(encoding='utf-8')) if status_path.exists() else {}
    current=status.get('corrected_copenhagen',False) and (not global_patterns or status.get('global_complete',False))
    if not current and os.environ.get('ROAD_FINGERPRINT_ALLOW_HISTORICAL') != '1':
        raise RuntimeError('This figure uses historical sketch or pattern aggregates. Run recompute_patterns.py against all 53 corrected graphs or select a refreshed input directory with ROAD_FINGERPRINT_PATTERN_INPUTS. Set ROAD_FINGERPRINT_ALLOW_HISTORICAL=1 only to render the explicitly historical paper fixture.')

if WORKBOOK.exists():
    prepare_numeric_inputs()

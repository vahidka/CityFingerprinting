"""Download the optional Natural Earth outline into ignored local data."""
from pathlib import Path
import argparse
import hashlib
import json
from urllib.request import urlopen
from paths import ROOT

URL='https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_0_countries.geojson'

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=ROOT/'data/reference/world_countries.geojson')
    args=parser.parse_args()
    with urlopen(URL,timeout=90) as response:
        payload=response.read()
    parsed=json.loads(payload)
    assert parsed['type']=='FeatureCollection' and len(parsed['features'])>100
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_bytes(payload)
    args.output.with_suffix('.provenance.json').write_text(json.dumps({'url':URL,'sha256':hashlib.sha256(payload).hexdigest(),'license':'Natural Earth public domain','used_for':'Contextual world outline only'},indent=2),encoding='utf-8')
    print(args.output)

if __name__=='__main__':
    main()

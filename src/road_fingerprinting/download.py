"""Fetch explicit OSM study objects and historical road tiles.

Administrative polygons obtained from Nominatim are current at retrieval.
An archived boundary_file is required to replay an original polygon exactly.
Every road query contains the explicit historical snapshot from the manifest.
No ambiguous place-name search or first-result selection is performed.
"""
from pathlib import Path
import datetime as dt
import hashlib
import json
import math
import os
import time
import urllib.parse
import urllib.request

from .network import DRIVABLE

DEFAULT_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
)
DEFAULT_USER_AGENT = "CityFingerprintingResearch/1.0"


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def request_json(url, data=None, *, user_agent=DEFAULT_USER_AGENT, timeout=220):
    request = urllib.request.Request(url, data=data, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def validate_boundary(boundary, entry):
    """Reject an incorrect OSM object or country before any road query."""
    if entry.get('osm_ids'):
        expected=[int(value) for value in entry['osm_ids']]
        if sorted(int(value) for value in boundary.get('osm_ids',[]))!=sorted(expected):
            raise ValueError('Composite boundary IDs differ from the explicit study manifest')
        if boundary.get('address',{}).get('country_code','').lower()!=entry['country_code'].lower():
            raise ValueError('Composite boundary country differs from the explicit study manifest')
        if boundary.get('geojson',{}).get('type')!='MultiPolygon':
            raise ValueError('Expected polygon components for the explicit boundary union')
        return boundary
    expected_type = entry.get("osm_type", "relation").lower()
    expected_id = int(entry["osm_id"])
    country = entry["country_code"].lower()
    if expected_type not in {"relation", "way"}:
        raise ValueError("The study boundary must be an OSM relation or way")
    if boundary.get("osm_type") != expected_type or int(boundary.get("osm_id", -1)) != expected_id:
        raise ValueError("Boundary OSM object differs from the explicit study manifest")
    if boundary.get("address", {}).get("country_code", "").lower() != country:
        raise ValueError("Boundary country differs from the explicit study manifest")
    if boundary.get("geojson", {}).get("type") not in {"Polygon", "MultiPolygon"}:
        raise ValueError("The selected study object has no polygon geometry")
    return boundary


def select_boundary(payload, entry):
    records = payload if isinstance(payload, list) else [payload]
    if entry.get('osm_ids'):
        if len(records)==1 and records[0].get('osm_ids'):
            return validate_boundary(records[0],entry)
        selected=[]
        for value in entry['osm_ids']:
            component=dict(entry);component.pop('osm_ids');component['osm_id']=value
            component['osm_type']=entry.get('component_osm_type','relation')
            selected.append(select_boundary(records,component))
        coordinates=[]
        for record in selected:
            geometry=record['geojson']
            coordinates.extend([geometry['coordinates']] if geometry['type']=='Polygon' else geometry['coordinates'])
        boundary={'osm_type':'relation_union','osm_ids':[int(value) for value in entry['osm_ids']],
                  'display_name':entry.get('name','Explicit study boundary union'),
                  'address':{'country_code':entry['country_code'].lower()},
                  'geojson':{'type':'MultiPolygon','coordinates':coordinates},
                  'components':[{'osm_type':record['osm_type'],'osm_id':record['osm_id'],
                                 'display_name':record.get('display_name'),
                                 'country_code':record['address']['country_code']} for record in selected]}
        return validate_boundary(boundary,entry)
    matches = [record for record in records
               if record.get("osm_type") == entry.get("osm_type", "relation")
               and int(record.get("osm_id", -1)) == int(entry["osm_id"])]
    if len(matches) != 1:
        raise ValueError("Expected exactly one boundary with the requested OSM identifier")
    return validate_boundary(matches[0], entry)


def lookup_boundary(entry, *, user_agent=DEFAULT_USER_AGENT):
    kind=entry.get('component_osm_type','relation') if entry.get('osm_ids') else entry.get('osm_type','relation')
    prefix = {"relation": "R", "way": "W"}[kind]
    ids=entry.get('osm_ids') or [entry['osm_id']]
    query = urllib.parse.urlencode({"osm_ids": ','.join(prefix+str(value) for value in ids),
                                   "format": "jsonv2", "polygon_geojson": 1,
                                   "addressdetails": 1, "accept-language": "en"})
    payload = request_json("https://nominatim.openstreetmap.org/lookup?" + query,
                           user_agent=user_agent, timeout=60)
    return select_boundary(payload, entry)


def overlaps_polygon(west, south, east, north, polygons):
    """Original tile intersection test, including boundary-crossing tiles."""
    def inside(x, y, ring):
        answer = False
        for a, b in zip(ring, ring[1:] + ring[:1]):
            if (a[1] > y) != (b[1] > y) and x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]:
                answer = not answer
        return answer

    def crosses(a, b):
        low, high = 0.0, 1.0
        dx, dy = b[0] - a[0], b[1] - a[1]
        for p, q in [(-dx, a[0] - west), (dx, east - a[0]),
                     (-dy, a[1] - south), (dy, north - a[1])]:
            if p == 0:
                if q < 0:
                    return False
            elif p < 0:
                low = max(low, q / p)
            else:
                high = min(high, q / p)
            if low > high:
                return False
        return True

    for polygon in polygons:
        ring = polygon[0]
        if any(inside(x, y, ring) for x, y in
               [(west, south), (west, north), (east, south), (east, north)]):
            return True
        if any(crosses(a, b) for a, b in zip(ring, ring[1:] + ring[:1])):
            return True
    return False


def tile_query(snapshot, bounds):
    dt.datetime.strptime(snapshot, "%Y-%m-%dT%H:%M:%SZ")
    south, west, north, east = bounds
    highway = "|".join(sorted(DRIVABLE))
    return (f'[out:json][timeout:180][date:"{snapshot}"];'
            f'way["highway"~"^({highway})$"]({south},{west},{north},{east});'
            '(._;>;);out body qt;')


def download_city(entry, output_dir, *, boundary_file=None,
                  user_agent=DEFAULT_USER_AGENT, endpoints=DEFAULT_ENDPOINTS,
                  min_interval=1.1, timeout=220):
    """Return the path to a portable source manifest for one study area.

    Caches are reused only when the full request fingerprint and file digest
    match. A wrong-country or changed-snapshot cache cannot be reused silently.
    Endpoints are contacted serially, with a pause between public requests.
    """
    snapshot = entry.get("snapshot", entry.get("requested_osm_snapshot"))
    if not snapshot:
        raise ValueError("An explicit historical snapshot is required")
    dt.datetime.strptime(snapshot, "%Y-%m-%dT%H:%M:%SZ")
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    boundary_path = folder / "boundary_geocode.json"
    if boundary_file is not None:
        chosen = select_boundary(json.loads(Path(boundary_file).read_text(encoding="utf-8")), entry)
        boundary_source = "supplied archived boundary"
    elif boundary_path.exists():
        chosen = select_boundary(json.loads(boundary_path.read_text(encoding="utf-8")), entry)
        boundary_source = "cached validated boundary"
    else:
        chosen = lookup_boundary(entry, user_agent=user_agent)
        boundary_source = "current Nominatim object lookup at retrieval time"
        time.sleep(min_interval)
    write_json(boundary_path, [chosen])
    geometry = chosen["geojson"]
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    points = [point for polygon in polygons for ring in polygon for point in ring]
    west = min(point[0] for point in points) - .006
    east = max(point[0] for point in points) + .006
    south = min(point[1] for point in points) - .006
    north = max(point[1] for point in points) + .006
    nx = max(1, math.ceil((east - west) / .35))
    ny = max(1, math.ceil((north - south) / .30))
    sources = []
    for iy in range(ny):
        for ix in range(nx):
            bounds = [south + (north - south) * iy / ny,
                      west + (east - west) * ix / nx,
                      south + (north - south) * (iy + 1) / ny,
                      west + (east - west) * (ix + 1) / nx]
            query = tile_query(snapshot, bounds)
            fingerprint = hashlib.sha256(query.encode()).hexdigest()
            tile = folder / f"roads_{iy:02d}_{ix:02d}.json"
            metadata = tile.with_suffix(".request.json")
            payload = None
            if tile.exists() and metadata.exists():
                saved = json.loads(metadata.read_text(encoding="utf-8"))
                if saved.get("query_sha256") == fingerprint and saved.get("sha256") == hashlib.sha256(tile.read_bytes()).hexdigest():
                    cached = json.loads(tile.read_text(encoding="utf-8"))
                    if "elements" in cached and not cached.get("remark"):
                        payload = cached
            if payload is None:
                s, w, n, e = bounds
                if not overlaps_polygon(w, s, e, n, polygons):
                    payload = {"elements": [], "osm3s": {"timestamp_osm_base": snapshot},
                               "download_note": "Tile outside study polygon, no server request"}
                else:
                    failure = None
                    for endpoint in endpoints:
                        try:
                            payload = request_json(endpoint, urllib.parse.urlencode({"data": query}).encode(),
                                                   user_agent=user_agent, timeout=timeout)
                            if "elements" not in payload or payload.get("remark"):
                                raise ValueError(payload.get("remark", "Incomplete Overpass response"))
                            failure = None
                            break
                        except (OSError, ValueError) as error:
                            failure = error
                            time.sleep(max(min_interval, 3.0))
                    if failure is not None:
                        raise RuntimeError(f"Road tile download failed for {entry['slug']}") from failure
                    if payload is None:
                        raise ValueError("No Overpass endpoints were supplied")
                    time.sleep(min_interval)
                write_json(tile, payload)
                digest = hashlib.sha256(tile.read_bytes()).hexdigest()
                write_json(metadata, {"query": query, "query_sha256": fingerprint, "sha256": digest,
                                      "snapshot": snapshot, "bounds": bounds})
            digest = hashlib.sha256(tile.read_bytes()).hexdigest()
            sources.append({"path": tile.name, "sha256": digest,
                            "overpass_server_replication_timestamp": payload.get("osm3s", {}).get("timestamp_osm_base")})
    manifest = {"slug": entry["slug"], "city": entry.get("name", entry["slug"]),
                "osm_type": entry.get("osm_type", "relation"),
                "country_code": entry["country_code"].lower(), "requested_osm_snapshot": snapshot,
                "boundary": boundary_path.name, "boundary_name": chosen.get("display_name"),
                "boundary_sha256": hashlib.sha256(boundary_path.read_bytes()).hexdigest(),
                "boundary_source": boundary_source,
                "downloaded_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "sources": sources,
                "source_coverage_note": "Historical public driving-road whitelist and original tile dimensions. Exact published input replay requires the original boundary and source caches."}
    if entry.get('osm_ids'):manifest['osm_ids']=[int(value) for value in entry['osm_ids']]
    else:manifest['osm_id']=int(entry['osm_id'])
    if entry.get('scope_note'):manifest['scope_note']=entry['scope_note']
    path = folder / "source_manifest.json"
    write_json(path, manifest)
    return path

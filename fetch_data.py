#!/usr/bin/env python3
"""Download the New Canaan hydrants and town line into data/. Standard library only."""
import json, os, urllib.parse, urllib.request

BASE = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT/NewCanaanDynamic/MapServer/'
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')


def query(layer, fields):
    q = urllib.parse.urlencode({'where': '1=1', 'outFields': fields, 'returnGeometry': 'true', 'outSR': 4326, 'f': 'json'})
    req = urllib.request.Request(BASE + layer + '/query?' + q, headers={'User-Agent': 'Mozilla/5.0'})
    d = json.load(urllib.request.urlopen(req, timeout=60))
    assert 'features' in d, d
    return d['features']


def points(layer, field, code):
    out = []
    for f in query(layer, field):
        g, num = f['geometry'], f['attributes'].get(field)
        out.append([round(g['x'], 6), round(g['y'], 6), '' if num is None else str(num).strip(), code])
    return out


hyd, dry = points('101', 'FACILITYNU', 'NC'), points('102', 'HYDID', 'DRY')
assert 250 <= len(hyd) <= 350 and 20 <= len(dry) <= 40, (len(hyd), len(dry))
town = query('2', 'OBJECTID')
assert len(town) == 1
geom = {'type': 'Polygon', 'coordinates': [[[round(x, 6), round(y, 6)] for x, y in ring] for ring in town[0]['geometry']['rings']]}
os.makedirs(DATA, exist_ok=True)
with open(os.path.join(DATA, 'hydrants.json'), 'w') as f:
    json.dump(hyd + dry, f, separators=(',', ':'))
with open(os.path.join(DATA, 'boundary.geojson'), 'w') as f:
    json.dump({'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'id': 'NC', 'name': 'New Canaan'}, 'geometry': geom}]}, f, separators=(',', ':'))
print('hydrants', len(hyd), 'dry hydrants', len(dry), 'boundary rings', len(geom['coordinates']))

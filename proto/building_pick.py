#!/usr/bin/env python3
"""Read-only check for the plan: can the page find the building from the parcel?
For each New Canaan test row: parcel at the building point -> building footprints that touch the parcel -> the largest one.
Reports how far the largest footprint is from the test building. No owner fields are read."""
import json, math, os, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import driveway_line as D
B = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT'
rows = json.load(open(os.path.join(D.HERE, 'driveway-line-nc-long.json'))) + json.load(open(os.path.join(D.HERE, 'driveway-line-nc.json')))[:30]
cx = math.cos(math.radians(41.2))
def area(r): return abs(sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1))) / 2 * D.K * D.K * cx
def one(r):
    try:
        p = D.get(B + '/NewCanaanDynamic/MapServer/0', geometry='%f,%f' % (r['lng'], r['lat']), geometryType='esriGeometryPoint', inSR=4326, outSR=4326, spatialRel='esriSpatialRelIntersects', outFields='ParcelPolygon.StreetAddr', returnGeometry='true')
        if not p.get('features'): return None
        g = p['features'][0]['geometry']
        b = D.get(B + '/NewCanaanBasemapPlanimetric/MapServer/17', geometry=json.dumps({'rings': g['rings'], 'spatialReference': {'wkid': 4326}}), geometryType='esriGeometryPolygon', inSR=4326, outSR=4326, spatialRel='esriSpatialRelIntersects', outFields='OBJECTID', returnGeometry='true', _post=True) if False else None
    except Exception as e: return 'err %s' % e
    return g
import urllib.parse, urllib.request
def post(url, **q):
    q['f'] = 'json'; return json.load(urllib.request.urlopen(urllib.request.Request(url + '/query', data=urllib.parse.urlencode(q).encode(), headers={'User-Agent': 'Mozilla/5.0'}), timeout=60))
def two(r):
    g = one(r)
    if not isinstance(g, dict): return ('noparcel', None, 0, 0)
    try: d = post(B + '/NewCanaanBasemapPlanimetric/MapServer/17', geometry=json.dumps({'rings': g['rings'], 'spatialReference': {'wkid': 4326}}), geometryType='esriGeometryPolygon', inSR=4326, outSR=4326, spatialRel='esriSpatialRelIntersects', outFields='OBJECTID', returnGeometry='true')
    except Exception as e: return ('err', str(e), 0, 0)
    f = d.get('features') or []
    if not f: return ('nobuilding', None, 0, 0)
    big = max(f, key=lambda x: area(x['geometry']['rings'][0])); ring = big['geometry']['rings'][0][:-1]
    c = (sum(v[0] for v in ring) / len(ring), sum(v[1] for v in ring) / len(ring))
    return ('ok', round(math.hypot((c[0] - r['lng']) * D.K * cx, (c[1] - r['lat']) * D.K)), len(f), len(json.dumps(d)))
with ThreadPoolExecutor(4) as ex: out = list(ex.map(two, rows))
ok = [o for o in out if o[0] == 'ok']
print(len(rows), 'rows;', {k: sum(1 for o in out if o[0] == k) for k in set(o[0] for o in out)})
print('largest footprint within 30 ft of the test building:', sum(1 for o in ok if o[1] <= 30), 'of', len(ok), '| within 100 ft:', sum(1 for o in ok if o[1] <= 100))
print('far ones (ft):', sorted(o[1] for o in ok if o[1] > 30))
print('buildings on a lot: median', sorted(o[2] for o in ok)[len(ok) // 2], 'max', max(o[2] for o in ok), '| reply KB: median', sorted(o[3] for o in ok)[len(ok) // 2] // 1024, 'max', max(o[3] for o in ok) // 1024)
print([o for o in out if o[0] == 'err'][:2])

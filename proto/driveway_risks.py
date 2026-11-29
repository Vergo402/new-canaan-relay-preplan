#!/usr/bin/env python3
"""Read-only risk check for the driveway line: run it from the address point that each page really gets.
  nc: the middle of the parcel (the page reads the parcel layer).
  wc: the county geocoder point for the address (found by a reverse geocode of the building).
Also measures the size of each pavement request. Writes proto/driveway-risks-<area>.json.
Usage: python3 new-canaan/proto/driveway_risks.py nc|wc"""
import json, math, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import driveway_line as D

area = sys.argv[1]; HERE = D.HERE
PARCEL = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT/NewCanaanDynamic/MapServer/0'
GEO = 'https://giswww.westchestergov.com/arcgis/rest/services/geocoding/GeocodeServer'
rows = json.load(open(os.path.join(HERE, 'driveway-line-%s-long.json' % area))) + json.load(open(os.path.join(HERE, 'driveway-line-%s.json' % area)))[:30]
if area == 'nc': paths = [p for f in json.load(open(os.path.join(HERE, 'roads29-2026-11-28.json')))['features'] for p in (f.get('geometry') or {}).get('paths', [])]
else: paths = json.load(open(os.path.join(HERE, 'wc-roads.json')))
roads = D.Roads(paths, 41.2); cx = roads.cx
ft = lambda a, b: math.hypot((a[0] - b[0]) * D.K * cx, (a[1] - b[1]) * D.K)

def raw(url, **q):
    q['f'] = 'json'; req = urllib.request.Request(url + '?' + urllib.parse.urlencode(q), headers={'User-Agent': 'Mozilla/5.0'})
    return json.load(urllib.request.urlopen(req, timeout=60))

def addr_point(b):  # the point the page gets for this building, and its label
    if area == 'nc':
        d = D.get(PARCEL, geometry='%f,%f' % b, geometryType='esriGeometryPoint', inSR=4326, outSR=4326, spatialRel='esriSpatialRelIntersects', outFields='ParcelPolygon.StreetAddr', returnGeometry='true')
        if not d.get('features'): return None, 'no parcel'
        f = d['features'][0]; ring = f['geometry']['rings'][0][:-1]
        return (sum(v[0] for v in ring) / len(ring), sum(v[1] for v in ring) / len(ring)), f['attributes'].get('ParcelPolygon.StreetAddr')
    # the county reverse geocode returns a wrong place name, so the address comes from the Esri world geocoder
    r = raw('https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/reverseGeocode', location='%f,%f' % b, featureTypes='PointAddress', outSR=4326)
    a = r.get('address') or {}; line = a.get('Match_addr') if a.get('Addr_type') == 'PointAddress' else None
    if not line: return None, 'no address at the building'
    c = raw(GEO + '/findAddressCandidates', SingleLine=line, outSR=4326, maxLocations=8).get('candidates') or []
    if not c: return None, 'geocoder finds no point for ' + line
    return (c[0]['location']['x'], c[0]['location']['y']), line + ' [' + str(c[0].get('attributes', {}).get('Loc_name', '')) + ']'

sizes = []
def one(r):
    b = (r['lng'], r['lat']); o = {'zone': r['zone'], 'bld': b, 'bld_ok': r['ok'], 'bld_road_ft': r['road_ft']}
    try: p, label = addr_point(b)
    except Exception as e: p, label = None, 'lookup failed: %s' % e
    o['label'] = label
    if not p: return o
    o['pt'] = p; o['pt_to_bld'] = round(ft(p, b)); dr = roads.near(p[0] * D.K * cx, p[1] * D.K, 3000)[0]
    if dr > 3000: o.pop('pt'); o['label'] = 'point more than 3,000 ft from a road: ' + str(label); return o
    o['pt_road_ft'] = round(dr)
    reach = o['pt_road_ft'] + 300; m = reach / D.K; box = (p[0] - m / cx, p[1] - m, p[0] + m / cx, p[1] + m); pave = []
    for u, w, s in D.AREAS[area]['pave']:
        t = time.time(); f = D.get_all(u, w, box); sizes.append((u.rsplit('/', 1)[1] + ('' if s else ' road'), len(json.dumps(f)), time.time() - t)); pave.append((f, s))
    res = D.driveway_line(p, roads, pave, reach); o['ok'] = res['ok']; o['why'] = res.get('why'); o['ft'] = res.get('ft'); o['start_gap'] = res.get('start_gap')
    if res['ok']: o['end_to_bld'] = o['pt_to_bld']  # the line ends at the address point, this far from the building
    return o

with ThreadPoolExecutor(4) as ex: out = list(ex.map(one, rows))
json.dump(out, open(os.path.join(HERE, 'driveway-risks-%s.json' % area), 'w'))
got = [o for o in out if 'pt' in o]; n = len(out)
print('%s: %d buildings, %d with an address point' % (area, n, len(got)))
if got:
    med = lambda v: sorted(v)[len(v) // 2]
    print('  address point to building: median %d ft, largest %d ft, %d over 100 ft' % (med([o['pt_to_bld'] for o in got]), max(o['pt_to_bld'] for o in got), sum(1 for o in got if o['pt_to_bld'] > 100)))
    print('  address point to road line: %d under 100 ft (the page stops the route on the road), %d from 100 to 500 ft, %d over 500 ft' % (
        sum(1 for o in got if o['pt_road_ft'] < 100), sum(1 for o in got if 100 <= o['pt_road_ft'] <= 500), sum(1 for o in got if o['pt_road_ft'] > 500)))
    use = [o for o in got if o['pt_road_ft'] >= 100]
    print('  driveway line from the address point (points 100 ft or more from a road): %d of %d. From the building it was %d of %d.' % (sum(1 for o in use if o['ok']), len(use), sum(1 for o in use if o['bld_ok']), len(use)))
    why = {}
    for o in use:
        if not o['ok']: why[o['why']] = why.get(o['why'], 0) + 1
    print('  no line:', why)
    print('  sample labels:', [o['label'] for o in got[:4]])
by = {}
for k, sz, t in sizes: by.setdefault(k, []).append((sz, t))
for k, v in by.items(): print('  request layer %s: median %d KB, largest %d KB, slowest %.1f s' % (k, sorted(x[0] for x in v)[len(v) // 2] / 1024, max(x[0] for x in v) / 1024, max(x[1] for x in v)))

#!/usr/bin/env python3
"""Read-only check: which hydrants far from a road line (more than 150 ft) sit near a mapped driveway or parking lot.
New Canaan: the 'far' points of data/issues.geojson against Street Pavement (planimetric layer 18).
Westchester: all county and Town of Greenburgh hydrants against the county road lines (layer 11), then the
far ones against the county driveway polygons (planimetrics layer 10).
Writes proto/driveway-check.json. Usage: python3 new-canaan/proto/check_driveways.py [nc|wc]"""
import json, math, os, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__)); NC = os.path.dirname(HERE); REPO = os.path.dirname(NC)
FAR_FT, NEAR_FT = 150, (30, 75)  # far from a road; near a driveway (two limits)
K = 364000
NCB = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT/NewCanaanBasemapPlanimetric/MapServer/18'
WC = 'https://giswww.westchestergov.com/arcgis/rest/services'
WROADS, WDRIVES = WC + '/MappingWestchesterCounty_Roads/MapServer/11', WC + '/DataHub_BasemapPlanimetrics/MapServer/10'

def get(url, **q):
    q['f'] = 'json'
    for n in range(3):
        try:
            req = urllib.request.Request(url + '/query?' + urllib.parse.urlencode(q), headers={'User-Agent': 'Mozilla/5.0'})
            d = json.load(urllib.request.urlopen(req, timeout=90))
            if 'error' in d: raise RuntimeError(d['error'])
            return d
        except Exception as e:
            err = e
    raise err

def near(url, lng, lat, ft, where='1=1'):
    return get(url, geometry='%f,%f' % (lng, lat), geometryType='esriGeometryPoint', inSR=4326, spatialRel='esriSpatialRelIntersects',
               distance=ft, units='esriSRUnit_Foot', where=where, returnCountOnly='true')['count']

def check(pts, url, where):  # pts: [(lng, lat, label)] -> rows with the near limit that matched (or None)
    def one(p):
        for ft in NEAR_FT:
            if near(url, p[0], p[1], ft, where): return {'lng': p[0], 'lat': p[1], 'id': p[2], 'drive_ft': ft}
        return {'lng': p[0], 'lat': p[1], 'id': p[2], 'drive_ft': None}
    with ThreadPoolExecutor(8) as ex: return list(ex.map(one, pts))

def report(name, rows, out):
    n = len(rows); a = sum(1 for r in rows if r['drive_ft'] == NEAR_FT[0]); b = sum(1 for r in rows if r['drive_ft'] == NEAR_FT[1])
    print('%s: %d far hydrants. %d within %d ft of a driveway or lot, %d more within %d ft, %d with none.' % (name, n, a, NEAR_FT[0], b, NEAR_FT[1], n - a - b))
    out[name] = rows

def westchester_far():
    cache = os.path.join(HERE, 'wc-roads.json')
    if os.path.exists(cache): segs = json.load(open(cache))
    else:
        segs, off = [], 0
        while True:
            d = get(WROADS, where='1=1', outFields='OBJECTID', outSR=4326, returnGeometry='true', geometryPrecision=6, resultOffset=off, resultRecordCount=1000, orderByFields='OBJECTID')
            f = d.get('features', [])
            for x in f: segs += (x.get('geometry') or {}).get('paths', [])
            off += len(f); print('  roads', off, flush=True)
            if not f or not d.get('exceededTransferLimit'): break
        json.dump(segs, open(cache, 'w'))
    cx = math.cos(math.radians(41.1)); C = 300.0  # grid cell, ft
    grid = {}
    for p in segs:
        for i in range(1, len(p)):
            ax, ay, bx, by = p[i-1][0]*K*cx, p[i-1][1]*K, p[i][0]*K*cx, p[i][1]*K
            for gx in range(int(min(ax, bx)//C) - 1, int(max(ax, bx)//C) + 2):
                for gy in range(int(min(ay, by)//C) - 1, int(max(ay, by)//C) + 2): grid.setdefault((gx, gy), []).append((ax, ay, bx, by))
    def dist(lng, lat):  # nearest road within FAR_FT, else a large value (the cells around each line cover 300 ft)
        x, y, best = lng*K*cx, lat*K, 1e9
        for ax, ay, bx, by in grid.get((int(x//C), int(y//C)), []):
            dx, dy = bx-ax, by-ay; L = dx*dx+dy*dy; t = max(0, min(1, ((x-ax)*dx+(y-ay)*dy)/L)) if L else 0
            best = min(best, math.hypot(x-ax-t*dx, y-ay-t*dy))
        return best
    hyd = json.load(open(os.path.join(REPO, 'data', 'hydrants.json'))) + json.load(open(os.path.join(REPO, 'data', 'hydrants-greenburgh.json')))
    far = [(h[0], h[1], h[3] + ' ' + str(h[2])) for h in hyd if dist(h[0], h[1]) > FAR_FT]
    print('Westchester: %d road lines, %d hydrants, %d more than %d ft from a road line' % (len(segs), len(hyd), len(far), FAR_FT))
    return far, len(hyd)

if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'both'; path = os.path.join(HERE, 'driveway-check.json')
    out = json.load(open(path)) if os.path.exists(path) else {}
    if which in ('nc', 'both'):
        f = [x for x in json.load(open(os.path.join(NC, 'data', 'issues.geojson')))['features'] if x['properties']['kind'] == 'far']
        pts = [(x['geometry']['coordinates'][0], x['geometry']['coordinates'][1], x['properties']['type'] + ' ' + x['properties']['num']) for x in f]
        report('New Canaan', check(pts, NCB, "SURFUSE LIKE 'Driveway%' OR SURFUSE LIKE 'Parking%'"), out)
    if which in ('wc', 'both'):
        far, total = westchester_far(); out['Westchester total'] = total
        report('Westchester', check(far, WDRIVES, '1=1'), out)
    json.dump(out, open(path, 'w'))

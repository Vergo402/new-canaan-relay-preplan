#!/usr/bin/env python3
"""Prototype, read-only: can the last part of a route follow the driveway in place of one straight line?

Test buildings: houses (roof over 1,500 sq ft) 100 to 1,500 ft from a road line, in areas with no hydrants.
  nc: New Canaan, more than 1,500 ft from each pressure hydrant.
  wc: Croton Falls FD, Goldens Bridge FD, South Salem FD (zero hydrants in the page data).
The address point is the middle of the building. The method gets only that point, the road lines, and the pavement outlines.

Method (simple, so the page can do the same in JavaScript):
  1. Paint the driveway, parking lot, and road pavement outlines on a 4 ft grid.
  2. Start at the driveway cell nearest the address (150 ft maximum).
  3. Find the lowest-cost path on painted cells to a cell within 30 ft of a road line. A cell near the pavement edge costs more,
     so the path stays near the middle. Then join the road line.
Writes proto/driveway-line-<area>.json. Usage: python3 new-canaan/proto/driveway_line.py nc|wc [count]"""
import heapq, json, math, os, random, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__)); NC = os.path.dirname(HERE); REPO = os.path.dirname(NC)
K, CELL, START_FT, GOAL_FT = 364000, 4.0, 150, 30
MIN_FT = int(os.environ.get('MIN_FT', '100'))  # MIN_FT=400 tests only the long driveways
TB = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT/NewCanaanBasemapPlanimetric/MapServer'
WC = 'https://giswww.westchestergov.com/arcgis/rest/services/DataHub_BasemapPlanimetrics/MapServer'
AREAS = {
    'nc': {'bld': (TB + '/17', 'Shape_Area > 1500'),
           'pave': [(TB + '/18', "SURFUSE LIKE 'Driveway%' OR SURFUSE LIKE 'Parking%'", True), (TB + '/18', "SURFUSE LIKE 'Road%' OR SURFUSE LIKE 'Streets%'", False)]},
    'wc': {'bld': (WC + '/5', 'SHAPE.AREA > 1500'),
           'pave': [(WC + '/10', '1=1', True), (WC + '/9', '1=1', True), (WC + '/7', '1=1', False)]},  # (layer, filter, a route can start on it)
}

def get(url, **q):
    q['f'] = 'json'
    for n in range(4):
        try:
            req = urllib.request.Request(url + '/query', data=urllib.parse.urlencode(q).encode(), headers={'User-Agent': 'Mozilla/5.0'})
            d = json.load(urllib.request.urlopen(req, timeout=120))
            if 'error' in d: raise RuntimeError(d['error'])
            return d
        except Exception as e: err = e
    raise err

def get_all(url, where, box, **kw):  # pages by OBJECTID: some of these servers ignore resultOffset
    out, last = [], -1
    while True:
        d = get(url, where='(%s) AND OBJECTID > %d' % (where, last), geometry=','.join('%f' % v for v in box), geometryType='esriGeometryEnvelope', inSR=4326, outSR=4326,
                spatialRel='esriSpatialRelIntersects', outFields='OBJECTID', returnGeometry='true', geometryPrecision=6, orderByFields='OBJECTID', **kw)
        f = d.get('features', []); out += f
        if not f or not d.get('exceededTransferLimit'): return out
        last = max(x['attributes']['OBJECTID'] for x in f)

def in_rings(x, y, rings):  # even-odd rule
    c = False
    for r in rings:
        for i in range(len(r)):
            a, b = r[i - 1], r[i]
            if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]): c = not c
    return c

class Roads:  # road lines with a grid index, in feet from a fixed origin
    def __init__(self, paths, lat0):
        self.cx = math.cos(math.radians(lat0)); self.g = {}; C = self.C = 400.0
        for p in paths:
            for i in range(1, len(p)):
                s = (p[i-1][0]*K*self.cx, p[i-1][1]*K, p[i][0]*K*self.cx, p[i][1]*K)
                for gx in range(int(min(s[0], s[2])//C), int(max(s[0], s[2])//C) + 1):
                    for gy in range(int(min(s[1], s[3])//C), int(max(s[1], s[3])//C) + 1): self.g.setdefault((gx, gy), []).append(s)
    def near(self, x, y, reach):  # (distance, point) of the nearest road point within reach feet, or (inf, None)
        best, bp, n = float('inf'), None, int(reach // self.C) + 1; gx, gy = int(x // self.C), int(y // self.C)
        for i in range(gx - n, gx + n + 1):
            for j in range(gy - n, gy + n + 1):
                for ax, ay, bx, by in self.g.get((i, j), ()):
                    dx, dy = bx - ax, by - ay; L = dx*dx + dy*dy; t = max(0, min(1, ((x-ax)*dx + (y-ay)*dy) / L)) if L else 0
                    d = math.hypot(x - ax - t*dx, y - ay - t*dy)
                    if d < best: best, bp = d, (ax + t*dx, ay + t*dy)
        return (best, bp) if best <= reach else (float('inf'), None)

def paint(feats, cx, x0, y0, cells, tag, lim):  # scanline fill of each outline on the grid
    for f in feats:
        rings = [[((p[0]*K*cx - x0) / CELL, (p[1]*K - y0) / CELL) for p in r] for r in (f.get('geometry') or {}).get('rings', [])]
        if not rings: continue
        ys = [p[1] for r in rings for p in r]
        for j in range(max(-lim, int(math.floor(min(ys)))), min(lim, int(math.ceil(max(ys)))) + 1):  # only the area near the address
            y = j + 0.5; xs = []
            for r in rings:
                for i in range(len(r)):
                    a, b = r[i - 1], r[i]
                    if (a[1] > y) != (b[1] > y): xs.append(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                for i in range(max(-lim, int(math.ceil(xs[k] - 0.5))), min(lim, int(math.floor(xs[k+1] - 0.5))) + 1): cells[(i, j)] = max(cells.get((i, j), 0), tag)

def simplify(pts, tol):  # Douglas-Peucker
    if len(pts) < 3: return pts
    (ax, ay), (bx, by) = pts[0], pts[-1]; dx, dy = bx - ax, by - ay; L = math.hypot(dx, dy) or 1e-9; m, mi = 0, 0
    for i in range(1, len(pts) - 1):
        d = abs((pts[i][0] - ax) * dy - (pts[i][1] - ay) * dx) / L
        if d > m: m, mi = d, i
    return [pts[0], pts[-1]] if m <= tol else simplify(pts[:mi + 1], tol)[:-1] + simplify(pts[mi:], tol)

def driveway_line(addr, roads, pave, reach):
    """addr (lng, lat). pave: [(features, can_start)]. Returns a dict: ok, or why it failed."""
    cx = roads.cx; ax, ay = addr[0]*K*cx, addr[1]*K
    cells = {}
    for feats, start in pave: paint(feats, cx, ax, ay, cells, 2 if start else 1, int(reach / CELL))  # 2: driveway or lot, 1: road pavement
    for c in [c for c in cells]:  # widen by one cell, so two outlines that almost touch join
        for d in ((1, 0), (-1, 0), (0, 1), (0, -1)): cells.setdefault((c[0] + d[0], c[1] + d[1]), 0)
    best = None
    for (i, j), t in cells.items():
        if t == 2:
            d = math.hypot((i + .5) * CELL, (j + .5) * CELL)
            if not best or d < best[0]: best = (d, (i, j))
    if not best or best[0] > START_FT: return {'ok': False, 'why': 'no driveway outline in %d ft of the address' % START_FT}
    edge = {}; q = [c for c in cells if any((c[0]+d[0], c[1]+d[1]) not in cells for d in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
    for c in q: edge[c] = 1
    for c in q:  # distance to the pavement edge in cells, 4 maximum
        if edge[c] >= 4: continue
        for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (c[0]+d[0], c[1]+d[1])
            if n in cells and n not in edge: edge[n] = edge[c] + 1; q.append(n)
    hot = set()  # coarse cells (32 ft) that hold a road line point: only a cell near one can be a goal
    m = max(max(abs(c[0]), abs(c[1])) for c in cells) * CELL + 100; n = int(m // roads.C) + 1; gx, gy = int(ax // roads.C), int(ay // roads.C); segs = set()
    for i in range(gx - n, gx + n + 1):
        for j in range(gy - n, gy + n + 1): segs.update(roads.g.get((i, j), ()))
    for x1, y1, x2, y2 in segs:
        L = math.hypot(x2 - x1, y2 - y1); k = int(L // 8) + 1
        for t in range(k + 1): hot.add((int((x1 + (x2 - x1) * t / k - ax) // 32), int((y1 + (y2 - y1) * t / k - ay) // 32)))
    hot = {(i + di, j + dj) for i, j in hot for di in (-1, 0, 1) for dj in (-1, 0, 1)}
    s = best[1]; dist = {s: 0}; prev = {}; h = [(0, s)]; goal = None
    while h:
        d, c = heapq.heappop(h)
        if d > dist[c]: continue
        rd, rp = roads.near(ax + (c[0]+.5)*CELL, ay + (c[1]+.5)*CELL, GOAL_FT) if (int((c[0]+.5)*CELL // 32), int((c[1]+.5)*CELL // 32)) in hot else (0, None)
        if rp: goal = (c, rp, rd); break
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (c[0]+dx, c[1]+dy)
                if n == c or n not in cells: continue
                nd = d + math.hypot(dx, dy) * CELL * (1 + 2.0 / edge.get(n, 4))
                if nd < dist.get(n, 1e18): dist[n] = nd; prev[n] = c; heapq.heappush(h, (nd, n))
    if not goal: return {'ok': False, 'why': 'the driveway outline does not reach a road line', 'start_gap': round(best[0])}
    path = [goal[0]]
    while path[-1] in prev: path.append(prev[path[-1]])
    pts = [(goal[1][0] - ax, goal[1][1] - ay)] + simplify([((c[0]+.5)*CELL, (c[1]+.5)*CELL) for c in path], 5) + [(0.0, 0.0)]  # road to address
    ft = sum(math.hypot(pts[i][0]-pts[i-1][0], pts[i][1]-pts[i-1][1]) for i in range(1, len(pts)))
    return {'ok': True, 'ft': round(ft), 'start_gap': round(best[0]), 'entry': [goal[1][0] / K / cx, goal[1][1] / K],
            'line': [[(ax + x) / K / cx, (ay + y) / K] for x, y in pts]}

def candidates(area, count):
    """(roads, [addr]) for the area: houses 100 to 1,500 ft from a road line, with no hydrant near."""
    cfg = AREAS[area]
    if area == 'nc':
        paths = [p for f in json.load(open(os.path.join(HERE, 'roads29-2026-11-28.json')))['features'] for p in (f.get('geometry') or {}).get('paths', [])]
        hyd = [h for h in json.load(open(os.path.join(NC, 'data', 'hydrants.json'))) if h[3] != 'DRY']
        g = json.load(open(os.path.join(NC, 'data', 'boundary.geojson'))); gs = [f['geometry'] for f in g['features']] if 'features' in g else [g.get('geometry', g)]
        zones = [('New Canaan', x) for x in gs]
    else:
        paths = json.load(open(os.path.join(HERE, 'wc-roads.json'))); hyd = []
        zones = [(f['properties']['name'], f['geometry']) for f in json.load(open(os.path.join(REPO, 'data', 'fire-districts.geojson')))['features'] if f['properties']['id'] in (207, 214, 245)]
    roads = Roads(paths, 41.2); out = []
    for name, g in zones:
        polys = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]
        xs = [p[0] for po in polys for r in po for p in r]; ys = [p[1] for po in polys for r in po for p in r]
        feats = get_all(cfg['bld'][0], cfg['bld'][1], (min(xs), min(ys), max(xs), max(ys)), maxAllowableOffset=0.00002)
        zone = []
        for f in feats:
            r = ((f.get('geometry') or {}).get('rings') or [None])[0]
            if not r: continue
            lng, lat = sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r)
            if not any(sum(in_rings(lng, lat, [ring]) for ring in po) % 2 for po in polys): continue
            d = roads.near(lng*K*roads.cx, lat*K, 1500)[0]
            if not MIN_FT <= d <= 1500: continue
            if any(math.hypot((h[0]-lng)*K*roads.cx, (h[1]-lat)*K) < 1500 for h in hyd): continue
            zone.append({'zone': name, 'lng': lng, 'lat': lat, 'road_ft': round(d)})
        print('%s: %d buildings over 1,500 sq ft, %d are 100 to 1,500 ft from a road with no hydrant near' % (name, len(feats), len(zone)), flush=True)
        random.Random(7).shuffle(zone); out += zone[:count // len(zones)]
    return roads, out

def run(area, count):
    roads, cand = candidates(area, count); cfg = AREAS[area]
    def one(c):
        m = (c['road_ft'] + 300) / K; box = (c['lng'] - m / roads.cx, c['lat'] - m, c['lng'] + m / roads.cx, c['lat'] + m)
        pave = [(get_all(u, w, box), s) for u, w, s in cfg['pave']]
        r = driveway_line((c['lng'], c['lat']), roads, pave, c['road_ft'] + 300); c.update(r)
        d, p = roads.near(c['lng']*K*roads.cx, c['lat']*K, 1600); c['near_pt'] = [p[0] / K / roads.cx, p[1] / K]
        if r['ok']: c['entry_shift'] = round(math.hypot((c['entry'][0] - c['near_pt'][0])*K*roads.cx, (c['entry'][1] - c['near_pt'][1])*K))
        return c
    with ThreadPoolExecutor(6) as ex: res = list(ex.map(one, cand))
    json.dump(res, open(os.path.join(HERE, 'driveway-line-%s%s.json' % (area, '-long' if MIN_FT > 100 else '')), 'w'))
    ok = [r for r in res if r['ok']]; print('\n%s: %d of %d buildings get a driveway line' % (area, len(ok), len(res)))
    for lo, hi in ((100, 500), (500, 1501)):
        b = [r for r in res if lo <= r['road_ft'] < hi]; print('  %d to %d ft from the road: %d of %d' % (lo, hi - 1 if hi > 1500 else hi, sum(1 for r in b if r['ok']), len(b)))
    why = {}
    for r in res:
        if not r['ok']: why[r['why']] = why.get(r['why'], 0) + 1
    print('  no line:', why)
    if ok:
        ratio = sorted(r['ft'] / r['road_ft'] for r in ok); sh = sorted(r['entry_shift'] for r in ok)
        print('  driveway length against the straight line: median %.2f times, largest %.2f times' % (ratio[len(ratio)//2], ratio[-1]))
        print('  road entry point moves: median %d ft, %d of %d move more than 100 ft' % (sh[len(sh)//2], sum(1 for v in sh if v > 100), len(sh)))

if __name__ == '__main__':
    run(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 60)

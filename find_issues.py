#!/usr/bin/env python3
"""Find the places where the New Canaan data stops the auto draw. Writes data/issues.geojson and prints a summary.

Issue kinds (property "kind"):
  road_off   a road line that does not share a point with the main road network
  gap        the place where an off-network road comes nearest to the main network, with the gap in feet
  far        a hydrant or dry hydrant more than 150 ft from any road line (the auto draw does not use it)
  far_link   the line from a far point to its nearest road point
  cut_off    a hydrant or dry hydrant within 150 ft of a road, but that road is off the main network
  data       a record with a data problem (not found, inaccessible, duplicate id, two records at one site)
"""
import json, math, os, urllib.request, urllib.parse, collections

HERE = os.path.dirname(os.path.abspath(__file__))
B = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT/NewCanaanDynamic/MapServer/'
FT_LAT = 364000.0
HYD_MAX_FT = 150  # the same rule as RelayCore.draftRoute (hydMaxFt)


def get(layer, fields):
    q = urllib.parse.urlencode({'where': '1=1', 'outFields': fields, 'outSR': 4326, 'f': 'json'})
    req = urllib.request.Request(B + str(layer) + '/query?' + q, headers={'User-Agent': 'Mozilla/5.0'})
    d = json.load(urllib.request.urlopen(req, timeout=60))
    assert 'features' in d and not d.get('exceededTransferLimit'), d.get('error')
    return d['features']


roads = [f for f in get(29, 'OBJECTID,NameFull') if f.get('geometry')]
hyd = get(101, 'FACILITYNU,FIELDSTATU,STREET,LOCATIONDE')
dry = get(102, 'HYDID,LOCATION')
lat0 = 41.15
C = math.cos(math.radians(lat0))
xy = lambda lng, lat: (lng * FT_LAT * C, lat * FT_LAT)
ll = lambda x, y: (x / (FT_LAT * C), y / FT_LAT)

# the page joins roads only where they share a point rounded to 1e-5 degrees: copy that rule
par = {}
def find(k):
    while par.setdefault(k, k) != k:
        par[k] = par[par[k]]; k = par[k]
    return k
key = lambda p: '%.5f,%.5f' % (p[0], p[1])
segs = []  # (x1, y1, x2, y2, road index)
for i, f in enumerate(roads):
    for path in f['geometry']['paths']:
        for a, b in zip(path, path[1:]):
            par[find(key(a))] = find(key(b))
            segs.append(xy(*a) + xy(*b) + (i,))
size = collections.Counter()
for x1, y1, x2, y2, i in segs:
    size[find(key(roads[i]['geometry']['paths'][0][0]))] += math.hypot(x2 - x1, y2 - y1)
main = size.most_common(1)[0][0]
comp = lambda i: find(key(roads[i]['geometry']['paths'][0][0]))
on_main = [comp(i) == main for i in range(len(roads))]


def nearest(x, y, which):
    """nearest point on a road segment; which(i) filters the roads"""
    best = (1e18, None, None, None)
    for x1, y1, x2, y2, i in segs:
        if not which(i): continue
        dx, dy = x2 - x1, y2 - y1; L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L))
        px, py = x1 + t * dx, y1 + t * dy; d = math.hypot(x - px, y - py)
        if d < best[0]: best = (d, px, py, i)
    return best


feats = []
def add(kind, geom, **p):
    p['kind'] = kind; feats.append({'type': 'Feature', 'geometry': geom, 'properties': p})

# off-network roads, grouped by piece; the gap is the smallest endpoint-to-main-segment distance of the piece
pieces = collections.defaultdict(list)
for i, f in enumerate(roads):
    if not on_main[i]:
        pieces[comp(i)].append(i)
        add('road_off', {'type': 'MultiLineString', 'coordinates': f['geometry']['paths']}, name=f['attributes'].get('NameFull') or '(no name)')
gaps = []
for c, idx in pieces.items():
    best = None
    for i in idx:
        for path in roads[i]['geometry']['paths']:
            for end in (path[0], path[-1]):
                d, px, py, j = nearest(*xy(*end), lambda k: on_main[k])
                if best is None or d < best[0]: best = (d, end, ll(px, py), j)
    d, end, to, j = best
    names = sorted({roads[i]['attributes'].get('NameFull') or '(no name)' for i in idx})
    group = 'under 3 ft' if d < 3 else '3 to 30 ft' if d <= 30 else 'over 30 ft'
    gaps.append((d, names))
    add('gap', {'type': 'Point', 'coordinates': list(end)}, ft=round(d, 1), group=group, roads=', '.join(names),
        main=roads[j]['attributes'].get('NameFull') or '(no name)', to=list(to))

# hydrants and dry hydrants: far from any road, or near only an off-network road
pts = [(f['geometry']['x'], f['geometry']['y'], 'Hydrant', (f['attributes'].get('FACILITYNU') or '').strip(), f['attributes']) for f in hyd] + \
      [(f['geometry']['x'], f['geometry']['y'], 'Dry hydrant', (f['attributes'].get('HYDID') or '').strip(), f['attributes']) for f in dry]
counts = collections.Counter()
for lng, lat, typ, num, a in pts:
    d, px, py, i = nearest(*xy(lng, lat), lambda k: True)
    if d > HYD_MAX_FT:
        counts['far ' + typ] += 1
        add('far', {'type': 'Point', 'coordinates': [lng, lat]}, type=typ, num=num, ft=round(d))
        add('far_link', {'type': 'LineString', 'coordinates': [[lng, lat], list(ll(px, py))]}, ft=round(d), type=typ, num=num)
    elif not on_main[i]:
        counts['cut off ' + typ] += 1
        add('cut_off', {'type': 'Point', 'coordinates': [lng, lat]}, type=typ, num=num, road=roads[i]['attributes'].get('NameFull') or '(no name)')
    st = (a.get('FIELDSTATU') or '').strip()
    if st in ('NOT_FOUND', 'INACCESSIBLE'):
        counts['data ' + st] += 1
        add('data', {'type': 'Point', 'coordinates': [lng, lat]}, type=typ, num=num, why='Field survey: ' + st.replace('_', ' ').lower())

# duplicate dry hydrant ids, and dry hydrant records closer than 30 ft to each other
seen = collections.defaultdict(list)
for lng, lat, typ, num, a in pts:
    if typ == 'Dry hydrant': seen[num].append((lng, lat))
for num, ps in seen.items():
    if len(ps) > 1:
        counts['data duplicate id'] += 1
        for lng, lat in ps: add('data', {'type': 'Point', 'coordinates': [lng, lat]}, type='Dry hydrant', num=num, why='Two records have the id ' + num)
dl = [(lng, lat, num) for lng, lat, typ, num, a in pts if typ == 'Dry hydrant']
for i in range(len(dl)):
    for j in range(i + 1, len(dl)):
        d = math.hypot(*(p - q for p, q in zip(xy(*dl[i][:2]), xy(*dl[j][:2]))))
        if d < 30 and dl[i][2] != dl[j][2]:
            counts['data same site'] += 1
            for k in (i, j): add('data', {'type': 'Point', 'coordinates': list(dl[k][:2])}, type='Dry hydrant', num=dl[k][2],
                                 why='Dry hydrants %s and %s are %d ft apart: probably one site' % (dl[i][2], dl[j][2], round(d)))

out = os.path.join(HERE, 'data', 'issues.geojson')
json.dump({'type': 'FeatureCollection', 'features': feats}, open(out, 'w'))
g = collections.Counter('under 3 ft' if d < 3 else '3 to 30 ft' if d <= 30 else 'over 30 ft' for d, _ in gaps)
tot = sum(size.values())
print('road pieces off the main network:', len(pieces), 'with', sum(len(v) for v in pieces.values()), 'road lines,',
      round(100 * (1 - size[main] / tot), 1), '% of road length')
print('gap to the main network:', dict(g))
for d, names in sorted(gaps)[:60]: print('  %7.1f ft  %s' % (d, ', '.join(names)))
print(dict(counts))
print('wrote', out, len(feats), 'features')

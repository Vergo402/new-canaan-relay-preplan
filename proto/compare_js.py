#!/usr/bin/env python3
"""Compares the Python driveway line (driveway_line.py) with RelayCore.drivewayLine (src/calculator.html) on the 60 rows of driveway_risks.py.
The JS has no road pavement layer, so the Python gets the driveway and parking outlines only. Needs the network once: proto/drive-feats-cache.json keeps the outlines."""
import json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import driveway_line as D

H = D.HERE; K = D.K
rows = json.load(open(os.path.join(H, 'driveway-line-nc-long.json'))) + json.load(open(os.path.join(H, 'driveway-line-nc.json')))[:30]
cache = os.path.join(H, 'drive-feats-cache.json')
if os.path.exists(cache): feats = json.load(open(cache))
else:
    u, w, _ = D.AREAS['nc']['pave'][0]
    def one(r):
        cx = __import__('math').cos(__import__('math').radians(41.2)); m = (r['road_ft'] + 300) / K
        return D.get_all(u, w, (r['lng'] - m / cx, r['lat'] - m, r['lng'] + m / cx, r['lat'] + m))
    with ThreadPoolExecutor(6) as ex: feats = list(ex.map(one, rows))
    json.dump(feats, open(cache, 'w'))
paths = [p for f in json.load(open(os.path.join(H, 'roads29-2026-11-28.json')))['features'] for p in (f.get('geometry') or {}).get('paths', [])]
roads = D.Roads(paths, 41.2)
py = []
for r, f in zip(rows, feats):
    x = D.driveway_line((r['lng'], r['lat']), roads, [(f, True)], r['road_ft'] + 300); py.append(x)
with tempfile.TemporaryDirectory() as t:
    i, o = os.path.join(t, 'in.json'), os.path.join(t, 'out.json')
    json.dump([{'lng': r['lng'], 'lat': r['lat'], 'feats': f} for r, f in zip(rows, feats)], open(i, 'w'))
    subprocess.run(['node', os.path.join(H, 'compare_js.mjs'), i, o], check=True); js = json.load(open(o))
okp, okj = sum(1 for x in py if x['ok']), sum(1 for x in js if x['ok'])
print('rows %d: python ok %d, js ok %d' % (len(rows), okp, okj))
diff = [(n, r['road_ft'], py[n].get('why'), js[n]) for n, r in enumerate(rows) if py[n]['ok'] != js[n]['ok']]
print('ok differs in %d rows:' % len(diff), diff)
d = [(abs(py[n]['ft'] - js[n]['ft']), n) for n in range(len(rows)) if py[n]['ok'] and js[n]['ok']]
print('ft difference over %d rows both ok: largest %d ft (row %d), over 5 ft: %d' % (len(d), max(d)[0], max(d)[1], sum(1 for v, _ in d if v > 5)))
print('slowest JS call: %.0f ms (row %d), median %.0f ms' % (max(x['ms'] for x in js), max(range(len(js)), key=lambda n: js[n]['ms']), sorted(x['ms'] for x in js)[len(js) // 2]))

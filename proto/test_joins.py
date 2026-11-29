#!/usr/bin/env python3
"""Test the proposed road join (proto/join-proto.js) on every issue it should fix, on live town data, in the built New Canaan page.

Road breaks (data/issues.geojson, kind 'gap'). E = the end of the broken piece, Q = the nearest point on the road it meets.
  The address is the point of the broken piece farthest from E. The water source is on the road at Q, 300 ft along
  that road line from Q. So hydrant coverage does not matter: the test checks only the break.
  - gap over 100 ft (a real gap): after = no route. The fix must never join it.
  - other gaps: before = no route; after = a route not longer than (piece length + gap + 300 ft + 200 ft).
    A gap over the limit (JOIN_FT, default 65) may stay open; the result says so. It can still be joined
    from its other side, where a road line end can be nearer.
Cut-off hydrants (kind 'cut_off'): the address is the water source point of the break on that road.
  Before = no route to the hydrant; after = a route, with the same length limit.
Writes proto/test_joins.json and prints PASS or FAIL for each case. Exit code 1 when a case fails.
Usage (from the repo folder): .venv/bin/python new-canaan/proto/test_joins.py
"""
import json, os, sys
JOIN = float(os.environ.get('JOIN_FT', '65'))  # the join limit under test, in feet
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__)); NC = os.path.dirname(HERE)
PAGE = os.path.join(NC, 'dist', 'Relay Pumping Pre-plan - New Canaan.html')
feats = json.load(open(os.path.join(NC, 'data', 'issues.geojson')))['features']
gaps = [f for f in feats if f['properties']['kind'] == 'gap']
cases = [{'kind': 'gap', 'name': f['properties']['roads'], 'ft': f['properties']['ft'], 'end': f['geometry']['coordinates'], 'to': f['properties']['to']} for f in gaps]
for f in feats:
    if f['properties']['kind'] != 'cut_off': continue
    g = [x for x in gaps if f['properties']['road'] in x['properties']['roads'].split(', ')]
    cases.append({'kind': 'cut_off', 'name': f['properties']['type'] + ' ' + f['properties']['num'] + ' on ' + f['properties']['road'], 'pt': f['geometry']['coordinates'],
                  'end': g[0]['geometry']['coordinates'], 'to': g[0]['properties']['to'], 'ft': g[0]['properties']['ft']})

JS = open(os.path.join(HERE, 'join-proto.js')).read() + r"""
;(async (c) => { const JOIN_FT = c.joinFt;
  const T = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT/NewCanaanDynamic/MapServer';
  const K = 364000, key = p => p[0].toFixed(5) + ',' + p[1].toFixed(5);
  const fd = (a, b) => Math.hypot((a[0] - b[0]) * K * Math.cos(a[1] * Math.PI / 180), (a[1] - b[1]) * K);
  async function roadsIn(box) {  // the same request as the page, with its paging
    let f = [];
    for (let page = 0; page < 10; page++) {
      const d = await (await fetch(T + '/29/query?' + new URLSearchParams({ geometry: box.join(','), geometryType: 'esriGeometryEnvelope', inSR: 4326, outSR: 4326,
        spatialRel: 'esriSpatialRelIntersects', outFields: 'NameFull', returnGeometry: true, resultOffset: f.length, f: 'json' }))).json();
      if (!d.features) throw new Error('road query failed'); f = f.concat(d.features); if (!d.exceededTransferLimit || !d.features.length) break;
    }
    const r = []; f.forEach(x => ((x.geometry && x.geometry.paths) || []).forEach(p => r.push({ name: String(x.attributes.NameFull || '').trim(), path: p.map(v => v.slice()) })));
    return r;
  }
  const boxAt = (p, mi) => { const dLat = mi * 2640 / K, dLng = dLat / Math.cos(p[1] * Math.PI / 180); return [p[0] - dLng, p[1] - dLat, p[0] + dLng, p[1] + dLat]; };
  // run the page's route logic as the page does: half a mile box first, then one mile. join: use the fix.
  async function draft(addrP, srcP, join) {
    for (const mi of [1, 2]) {
      const box = boxAt(addrP, mi), roads = await roadsIn(box), joins = join ? joinBreaks(roads, JOIN_FT, box) : [];
      const o = { box }, res = RelayCore.draftRoute({ lng: addrP[0], lat: addrP[1] }, [[srcP[0], srcP[1], 'S', 'T']], roads, o);
      if (res) return { ok: true, ft: Math.round(res.roadFt), pts: res.points.map(p => [p.lng, p.lat]), streets: res.streets, mi };
      if (mi === 2) return { ok: false, why: o.why };
    }
  }
  const roads = await roadsIn(boxAt(c.end, 0.5));
  // the broken piece: every line joined to E by shared points (before the fix)
  const par = {}; const find = k => { while ((par[k] = par[k] || k) !== k) k = par[k]; return k; };
  roads.forEach(r => { for (let j = 1; j < r.path.length; j++) { const a = find(key(r.path[j - 1])), b = find(key(r.path[j])); if (a !== b) par[a] = b; } });
  const pk = find(key(c.end)); let far = null, pieceFt = 0;
  roads.forEach(r => { if (find(key(r.path[0])) !== pk) return; for (let j = 1; j < r.path.length; j++) pieceFt += fd(r.path[j - 1], r.path[j]);
    r.path.forEach(v => { const d = fd(v, c.end); if (!far || d > far.d) far = { d, v }; }); });
  if (!far) return { setup: 'the broken piece is not in the road data' };
  // the line at Q, and a point 300 ft along it from Q (toward its longer side)
  let q = null;
  roads.forEach((r, ri) => { if (find(key(r.path[0])) === pk) return; for (let j = 1; j < r.path.length; j++) {
    const a = r.path[j - 1], b = r.path[j]; for (let t = 0; t <= 1.0001; t += 0.02) { const p = [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])], d = fd(p, c.to); if (!q || d < q.d) q = { d, ri, j, p }; } } });
  if (!q || q.d > 5) return { setup: 'the road at the join point is not in the road data' };
  const P = roads[q.ri].path;
  function walk(dir) { let left = 300, at = q.p, j = dir > 0 ? q.j : q.j - 1;
    while (j >= 0 && j < P.length) { const nx = P[j], s = fd(at, nx); if (s >= left) { const t = left / s; return { p: [at[0] + t * (nx[0] - at[0]), at[1] + t * (nx[1] - at[1])], ft: 300 }; } left -= s; at = nx; j += dir; }
    return { p: at, ft: 300 - left }; }
  const w1 = walk(1), w2 = walk(-1), w = w1.ft >= w2.ft ? w1 : w2;
  let addrP, srcP;
  if (c.kind === 'gap') { addrP = far.v; srcP = w.p; } else { addrP = w.p; srcP = c.pt; }
  const limit = Math.round(pieceFt + c.ft + w.ft + 200);
  const before = await draft(addrP, srcP, false), after = await draft(addrP, srcP, true);
  return { addrP, srcP, limit, pieceFt: Math.round(pieceFt), before, after };
})"""

if __name__ == '__main__':
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel='chrome'); pg = b.new_page(); pg.goto('file://' + PAGE); pg.wait_for_timeout(1500)
        for c in cases:
            c['joinFt'] = JOIN; r = pg.evaluate(JS, c); r.update(c); out.append(r); bf = r.get('before') or {}; af = r.get('after') or {}
            if r.get('setup'): r['pass'] = False; r['result'] = 'TEST SETUP: ' + r['setup']
            elif c['kind'] == 'gap' and c['ft'] > 100:  # a real gap: the fix must never join it
                r['pass'] = not af.get('ok'); r['result'] = 'real gap: stays open' if r['pass'] else 'REAL GAP BUT JOINED'
            elif c['kind'] == 'gap' and c['ft'] > JOIN and not af.get('ok'):  # over the limit and not joined: expected
                r['pass'] = True; r['result'] = 'not fixed: over the %g ft limit (expected)' % JOIN
            else:
                r['pass'] = (not bf.get('ok')) and af.get('ok') and af['ft'] <= r['limit']
                r['result'] = ('route %s ft (limit %s)' % (af['ft'], r['limit'])) if af.get('ok') else 'no route (%s)' % af.get('why')
                if bf.get('ok'): r['result'] += ', but a route already exists today (%s ft)' % bf['ft']
            print('%s  %-8s %-46s %6.1f ft  %s' % ('PASS' if r['pass'] else 'FAIL', c['kind'], c['name'][:46], c['ft'], r['result']), flush=True)
        b.close()
    json.dump(out, open(os.path.join(HERE, 'test_joins.json'), 'w'))
    n = sum(1 for r in out if r['pass']); print('\n%d of %d PASS' % (n, len(out)))
    sys.exit(0 if n == len(out) else 1)

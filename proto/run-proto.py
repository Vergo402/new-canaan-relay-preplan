import sys, json
from playwright.sync_api import sync_playwright
page_file, proto, out = sys.argv[1], sys.argv[2], sys.argv[3]
hyd = json.load(open(sys.argv[4]))
dh7 = [h for h in hyd if h[2] == 'dh-7'][0]
EX = [(c['road'], c['addrs'], None) for c in json.load(open(sys.argv[5]))] + [('LOUISES LANE dry', ['34 LOUISES LA','40 LOUISES LA'], dh7)]
JS = open(proto).read() + """
;(async ([addrs, src]) => {
  const T = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT/NewCanaanDynamic/MapServer';
  const H = JSON.parse(document.getElementById('hydrant-data').textContent).filter(h => h[3] !== 'DRY');
  async function roadsIn(box) {
    const d = await (await fetch(T + '/29/query?' + new URLSearchParams({ geometry: box.join(','), geometryType: 'esriGeometryEnvelope', inSR: 4326, outSR: 4326,
      spatialRel: 'esriSpatialRelIntersects', outFields: 'NameFull', returnGeometry: true, f: 'json' }))).json();
    const r = []; (d.features || []).forEach(f => ((f.geometry && f.geometry.paths) || []).forEach(p => r.push({ name: String(f.attributes.NameFull || '').trim(), path: p.map(v => v.slice()) })));
    return r;
  }
  function draft(addr, roads, box) {
    const o = { box }; const res = RelayCore.draftRoute(addr, src ? [[src[0], src[1], src[2], src[3]]] : H, roads, o);
    return res ? { ok: true, points: res.points, hyd: res.hydrant[2] || src[2], ft: Math.round(res.roadFt), streets: res.streets } : { ok: false, why: o.why };
  }
  let first = null;
  for (const a of addrs) {
    const pr = await (await fetch(T + '/0/query?' + new URLSearchParams({ where: "ParcelPolygon.StreetAddr = '" + a + "'", outFields: 'ParcelPolygon.StreetAddr', returnGeometry: true, outSR: 4326, f: 'json' }))).json();
    if (!pr.features || !pr.features.length) continue;
    const ring = pr.features[0].geometry.rings[0].slice(0, -1); let x = 0, y = 0; ring.forEach(v => { x += v[0]; y += v[1]; });
    const addr = { lat: y / ring.length, lng: x / ring.length };
    let before = null, after = null, joins = [], box;
    for (const mi of [1, 2]) {  // the page tries half a mile, then one mile
      const dLat = mi * 2640 / 364000, dLng = dLat / Math.cos(addr.lat * Math.PI / 180); box = [addr.lng - dLng, addr.lat - dLat, addr.lng + dLng, addr.lat + dLat];
      const roads = await roadsIn(box); before = draft(addr, roads, box); if (before.ok) break;
    }
    for (const mi of [1, 2]) {
      const dLat = mi * 2640 / 364000, dLng = dLat / Math.cos(addr.lat * Math.PI / 180); box = [addr.lng - dLng, addr.lat - dLat, addr.lng + dLng, addr.lat + dLat];
      const roads = await roadsIn(box); joins = joinBreaks(roads, 50, box); after = draft(addr, roads, box); if (after.ok) break;
    }
    const r = { addr: a, at: addr, before, after, joins };
    if (!first) first = r;
    if (!before.ok && after.ok) return r;  // an address that the join fixes
  }
  return first;
})"""
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome'); pg = b.new_page(); pg.goto('file://' + page_file); pg.wait_for_timeout(1500)
    res = []
    for road, addrs, src in EX:
        r = pg.evaluate(JS, [addrs, src])
        if not r: continue
        r['road'] = road; r['src'] = src; res.append(r)
        bj = [j for j in r['joins']]
        print(road, r['addr'], '| before:', r['before'].get('why') or ('ok %s ft from %s' % (r['before']['ft'], r['before']['hyd'])),
              '| after:', r['after'].get('why') or ('ok %s ft from %s via %s' % (r['after']['ft'], r['after']['hyd'], ', '.join(r['after']['streets'][:3]))),
              '| joins in box:', len([j for j in bj if not j.get('skipped')]), 'skipped:', len([j for j in bj if j.get('skipped')]))
    json.dump(res, open(out, 'w'))
    b.close()

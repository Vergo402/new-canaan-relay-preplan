#!/usr/bin/env python3
"""Mockup only: screenshots of the built New Canaan page for one real address, today and with a driveway line.
It uses a scratch copy of the built page that exposes three page functions. It changes no source and no built file.
Usage: .venv/bin/python new-canaan/proto/mock_driveway_page.py <scratch folder>"""
import json, math, os, sys
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import driveway_line as D

HERE = D.HERE; NC = D.NC; OUT = os.path.join(NC, 'mockups'); SCRATCH = sys.argv[1]
ADDR = '54 Rocky Brook Rd'
html = open(os.path.join(NC, 'dist', 'Relay Pumping Pre-plan - New Canaan.html')).read()
hook = 'window.__relay = { state: state,'; assert hook in html
page_file = os.path.join(SCRATCH, 'mock-page.html')
open(page_file, 'w').write(html.replace(hook, 'window.__relay = { drawRoute: drawRoute, compute: compute, setStatus: setStatus, state: state,'))
paths = [p for f in json.load(open(os.path.join(HERE, 'roads29-2026-11-28.json')))['features'] for p in (f.get('geometry') or {}).get('paths', [])]
roads = D.Roads(paths, 41.2)

def open_sec(q, key):
    q.evaluate("k => { const s=document.querySelector('#side .sec[data-k=' + k + ']'); if (!s.querySelector('.bd').classList.contains('op')) s.firstElementChild.click(); }", key)

def flow(q, src):
    open_sec(q, 'addr'); q.fill('#geoText', ADDR); q.click('#geoForm button'); q.wait_for_timeout(2500)
    found = q.evaluate('window.__relay.found()')
    open_sec(q, 'lay'); q.select_option('#sourceType', 'Draft site'); q.click('#layRev'); open_sec(q, 'route'); q.click('#btnDraft'); q.wait_for_timeout(500)
    if src:
        q.evaluate('([a, b]) => window.__relay.map.fitBounds([a, b], {animate: false, padding: [80, 80]})', [[found['lat'], found['lng']], [src[1], src[0]]]); q.wait_for_timeout(1500)
        p = q.evaluate("([lng, lat]) => { const m = window.__relay.map.latLngToContainerPoint([lat, lng]); const r = window.__relay.map.getContainer().getBoundingClientRect(); return [m.x + r.left, m.y + r.top]; }", src)
        q.mouse.click(p[0], p[1]); q.wait_for_timeout(9000)
    return found

with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome')
    q = b.new_page(viewport={'width': 1300, 'height': 850}); q.goto('file://' + page_file); q.wait_for_timeout(1500)
    found = flow(q, None); print('found', found)
    # the driveway line for the point the page found
    reach = roads.near(found['lng'] * D.K * roads.cx, found['lat'] * D.K, 1600)[0] + 300; m = reach / D.K
    box = (found['lng'] - m / roads.cx, found['lat'] - m, found['lng'] + m / roads.cx, found['lat'] + m)
    r = D.driveway_line((found['lng'], found['lat']), roads, [(D.get_all(u, w, box), s) for u, w, s in D.AREAS['nc']['pave']], reach)
    print({k: v for k, v in r.items() if k != 'line'}); assert r['ok'], r
    # an example water source: a point on the road line about 1,400 ft from the driveway entry
    ex, ey = r['entry'][0] * D.K * roads.cx, r['entry'][1] * D.K; best = None
    for pth in paths:
        for v in pth:
            d = math.hypot(v[0] * D.K * roads.cx - ex, v[1] * D.K - ey)
            if not best or abs(d - 1400) < abs(best[0] - 1400): best = (d, v)
    src = best[1]; print('source', src, round(best[0]))
    q.reload(); q.wait_for_timeout(1500); flow(q, src)
    q.screenshot(path=os.path.join(OUT, 'driveway-mock-1-now.png')); st = q.inner_text('#status'); print('NOW:', st)
    # with the driveway line: the page drafts by road to the driveway entry, then the line is added
    q2 = b.new_page(viewport={'width': 1300, 'height': 850})
    def parcel(route):
        resp = route.fetch(); d = resp.json(); e = r['entry']; k = 0.00002
        for f in d.get('features', []): f['geometry'] = {'rings': [[[e[0] - k, e[1] - k], [e[0] + k, e[1] - k], [e[0] + k, e[1] + k], [e[0] - k, e[1] + k], [e[0] - k, e[1] - k]]]}
        route.fulfill(response=resp, body=json.dumps(d))
    q2.route('**/MapServer/0/query*', parcel); q2.goto('file://' + page_file); q2.wait_for_timeout(1500); flow(q2, src)
    road_part = q2.evaluate('window.__relay.state.points.length')
    q2.wait_for_function("!document.getElementById('status').textContent.startsWith('Reading')", timeout=90000)
    s2 = q2.inner_text('#status'); print('ROAD PART:', s2)
    if not s2.startswith('Auto route'):  # the height server timed out on the road part: write the same sentence from the road data
        nm = min(((roads.__class__([pp], 41.2).near(ex, ey, 200)[0], f['attributes']['NameFull']) for f in json.load(open(os.path.join(HERE, 'roads29-2026-11-28.json')))['features'] for pp in (f.get('geometry') or {}).get('paths', [])), key=lambda t: t[0])[1]
        s2 = 'Auto route: draft site to %s, New Canaan. It follows %s' % (ADDR, nm.title())
    msg = s2.split('. The driveway is shorter')[0].split('. Drag')[0] + ', then the driveway (%s ft). Drag a point to change the line. Click the line to add a point.' % format(r['ft'], ',')
    q2.evaluate("""async ([line, msg]) => { const R = window.__relay, s = R.state; line.slice(1).forEach(v => s.points.push({ lat: v[1], lng: v[0] }));
      R.drawRoute(); R.map.fitBounds(s.points.map(p => [p.lat, p.lng]), { padding: [60, 60], maxZoom: 19, animate: false }); await R.compute(msg, 'ok'); }""", [r['line'], msg])
    q2.wait_for_function("!document.getElementById('status').textContent.startsWith('Reading')", timeout=90000); q2.wait_for_timeout(4000); q2.screenshot(path=os.path.join(OUT, 'driveway-mock-2-with-driveway.png')); print('WITH:', q2.inner_text('#status'), '| road points', road_part)
    for name, pg in (('now', q), ('with', q2)): print(name, pg.evaluate("document.querySelector('#side').innerText.split('\\n').filter(x => /ft|GPM|PSI/.test(x)).slice(0, 14).join(' | ')"))
    b.close()

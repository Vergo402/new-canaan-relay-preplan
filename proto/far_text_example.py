#!/usr/bin/env python3
"""Live check of the built New Canaan page (real servers): 54 Rocky Brook Rd with a draft site about 1,400 ft away.
Screenshots: desktop, card, phone. Then a plan file is saved and opened again.
Usage: ../.venv/bin/python proto/live_driveway_check.py <scratch folder>"""
import json, math, os, sys
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); NC = os.path.dirname(HERE); OUT = os.path.join(NC, 'mockups'); SCR = sys.argv[1]
page = 'file://' + os.path.join(NC, 'dist', 'Relay Pumping Pre-plan - New Canaan.html')
paths = [p for f in json.load(open(os.path.join(HERE, 'roads29-2026-11-28.json')))['features'] for p in (f.get('geometry') or {}).get('paths', [])]
def open_sec(q, key):
    q.evaluate("k => { const s=document.querySelector('#side .sec[data-k=' + k + ']'); if (!s.querySelector('.bd').classList.contains('op')) s.firstElementChild.click(); }", key)
def run(q, tag):
    errs = []; q.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None); q.on('pageerror', lambda e: errs.append(str(e)))
    sizes = []; q.on('response', lambda r: sizes.append(r.url.split('?')[0][-40:]) if '/MapServer/1' in r.url and '/query' in r.url else None)
    q.goto(page); q.wait_for_timeout(1500)
    open_sec(q, 'addr'); q.fill('#geoText', '54 Rocky Brook Rd'); q.click('#geoForm button')
    q.wait_for_function("document.getElementById('status').textContent.startsWith('Found')", timeout=30000)
    f = q.evaluate('window.__relay.found()'); cx = math.cos(math.radians(f['lat'])); K = 364000
    best = min((abs(math.hypot((v[0] - f['lng']) * K * cx, (v[1] - f['lat']) * K) - float(os.environ.get("SRC_FT", "1100"))), v) for p in paths for v in p)[1]
    open_sec(q, 'lay'); q.select_option('#sourceType', 'Draft site'); q.click('#layRev'); open_sec(q, 'route'); q.click('#btnDraft'); q.wait_for_timeout(500)
    q.evaluate('([a, b]) => window.__relay.map.fitBounds([a, b], {animate: false, padding: [80, 80]})', [[f['lat'], f['lng']], [best[1], best[0]]]); q.wait_for_timeout(2500)
    p = q.evaluate("([lng, lat]) => { const m = window.__relay.map.latLngToContainerPoint([lat, lng]); const r = window.__relay.map.getContainer().getBoundingClientRect(); return [m.x + r.left, m.y + r.top]; }", best)
    t = q.evaluate('performance.now()'); q.mouse.click(p[0], p[1])
    q.wait_for_function("/^(Auto route|No auto route|Found|The page)/.test(document.getElementById('status').textContent)", timeout=120000)
    ms = q.evaluate('performance.now()') - t; q.wait_for_timeout(4000)
    st = q.evaluate('window.__relay.state'); print(tag, '| found', f, '| points', len(st['points']), '| wait %.1f s' % (ms / 1000), '| requests', sizes, '\n ', q.inner_text('#status'), '\n  errors:', errs)
    return st
with sync_playwright() as pw:
    b = pw.chromium.launch(channel='chrome')
    q = b.new_page(viewport={'width': 1300, 'height': 850}); st = run(q, 'DESKTOP'); q.screenshot(path=os.path.join(OUT, 'driveway-built-4-too-far.png')); b.close(); sys.exit()
    print('  side:', q.evaluate("document.querySelector('#side').innerText.split('\\n').filter(x => /ft|GPM|PSI/.test(x)).slice(0, 10).join(' | ')"))
    with q.expect_download() as d: q.click('#btnSave')
    plan = os.path.join(SCR, 'plan.json'); d.value.save_as(plan)
    q.click('#btnCard'); q.wait_for_timeout(5000); q.screenshot(path=os.path.join(OUT, 'driveway-built-2-card.png'), full_page=True)
    q2 = b.new_page(viewport={'width': 1300, 'height': 850}); q2.goto(page); q2.wait_for_timeout(1500); q2.set_input_files('#fileOpen', plan); q2.wait_for_timeout(8000)
    s2 = q2.evaluate('window.__relay.state'); same = [(round(a['lat'], 7), round(a['lng'], 7)) for a in st['points']] == [(round(a['lat'], 7), round(a['lng'], 7)) for a in s2['points']]
    print('PLAN FILE | points', len(s2['points']), '| same points:', same, '| status:', q2.inner_text('#status')[:120])
    ph = b.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True) if False else b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True).new_page()
    ph.goto(page); ph.wait_for_timeout(1500); ph.set_input_files('#fileOpen', plan); ph.wait_for_timeout(8000); ph.screenshot(path=os.path.join(OUT, 'driveway-built-3-phone.png'))
    b.close()

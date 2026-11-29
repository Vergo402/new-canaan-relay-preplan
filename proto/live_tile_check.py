#!/usr/bin/env python3
"""Live check of the v0.28 town tile layer in the built New Canaan page (real servers).
Usage: ../.venv/bin/python proto/live_tile_check.py <scratch folder with plan.json from live_driveway_check.py>"""
import os, sys, time
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); NC = os.path.dirname(HERE); OUT = os.path.join(NC, 'mockups'); SCR = sys.argv[1]
page = 'file://' + os.path.join(NC, 'dist', 'Relay Pumping Pre-plan - New Canaan.html')
READY = "(() => { const t = [...document.querySelectorAll('.towntiles img')]; return t.length > 0 && t.every(i => i.complete); })()"
STAT = "(() => { const t = [...document.querySelectorAll('.towntiles img')]; return { tiles: t.length, ok: t.filter(i => i.naturalWidth > 0).length, level: t.length ? t[t.length - 1].src.split('/tile/')[1].split('/')[0] : null, zoom: window.__relay.map.getZoom(), exportImgs: document.querySelectorAll('img.leaflet-tile').length }; })()"
def wait(q, label):
    t = time.time(); q.wait_for_function(READY, timeout=60000); print('  %-34s %.2f s' % (label, time.time() - t), q.evaluate(STAT), flush=True)
def open_sec(q, key):
    q.evaluate("k => { const s=document.querySelector('#side .sec[data-k=' + k + ']'); if (!s.querySelector('.bd').classList.contains('op')) s.firstElementChild.click(); }", key)
with sync_playwright() as pw:
    b = pw.chromium.launch(channel='chrome'); q = b.new_page(viewport={'width': 1300, 'height': 850}); errs = []; reqs = []
    q.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None); q.on('pageerror', lambda e: errs.append(str(e)))
    q.on('request', lambda r: reqs.append(r.url) if 'tighebond' in r.url else None)
    q.goto(page); wait(q, 'page open (whole town)')
    open_sec(q, 'addr'); q.fill('#geoText', '54 Rocky Brook Rd'); t = time.time(); q.click('#geoForm button')
    q.wait_for_function("document.getElementById('status').textContent.startsWith('Found')", timeout=30000); q.wait_for_timeout(400); wait(q, 'after address search (zoom 18)'); q.screenshot(path=os.path.join(OUT, 'tiles-built-1-street.png'))
    for z in (19, 20, 21, 16, 13, 11):
        q.evaluate('z => window.__relay.map.setZoom(z)', z); q.wait_for_timeout(450); wait(q, 'zoom %d' % z)
        if z == 21: q.screenshot(path=os.path.join(OUT, 'tiles-built-2-zoom21.png'))
    q.evaluate('window.__relay.map.setZoom(18, {animate: false})'); q.wait_for_timeout(300)
    q.evaluate("[...document.querySelectorAll('.leaflet-control-layers-base label')].find(l => l.innerText.trim() === 'Aerial photo').querySelector('input').click()"); q.wait_for_timeout(300); wait(q, 'aerial photo, zoom 18'); q.screenshot(path=os.path.join(OUT, 'tiles-built-3-aerial.png'))
    q.evaluate("[...document.querySelectorAll('.leaflet-control-layers-base label')].find(l => l.innerText.trim() === 'Town street map').querySelector('input').click()"); q.wait_for_timeout(300); wait(q, 'back to the street map')
    q.mouse.move(800, 400); q.mouse.down(); q.mouse.move(500, 300, steps=8); q.mouse.up(); q.wait_for_timeout(300); wait(q, 'after a drag of the map')
    print('  export requests for the two base maps:', sum(1 for u in reqs if ('Planimetric/MapServer/export' in u or 'Ortho/MapServer/export' in u)), '| tile requests:', sum(1 for u in reqs if '/tile/' in u), '| errors:', errs)
    # the card with a route, on screen and as a printed PDF
    q.set_input_files('#fileOpen', os.path.join(SCR, 'plan.json')); q.wait_for_function("!document.getElementById('btnCard').disabled", timeout=90000); q.wait_for_timeout(1500)
    q.click('#btnCard'); q.wait_for_timeout(2500); wait(q, 'card preview'); q.screenshot(path=os.path.join(OUT, 'tiles-built-4-card.png'), full_page=True)
    q.emulate_media(media='print'); q.wait_for_timeout(800); q.screenshot(path=os.path.join(OUT, 'tiles-built-5-print.png'), full_page=True); q.pdf(path=os.path.join(SCR, 'card.pdf'), format='Letter', print_background=True); q.emulate_media(media='screen')
    print('  card PDF bytes:', os.path.getsize(os.path.join(SCR, 'card.pdf')), '| errors:', errs)
    ph = b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True).new_page(); ph.goto(page); ph.wait_for_function(READY, timeout=60000)
    ph.set_input_files('#fileOpen', os.path.join(SCR, 'plan.json')); ph.wait_for_timeout(6000); ph.evaluate("document.getElementById('map').scrollIntoView()"); ph.wait_for_timeout(500); print('  phone width:', ph.evaluate(STAT)); ph.screenshot(path=os.path.join(OUT, 'tiles-built-6-phone.png'))
    b.close()

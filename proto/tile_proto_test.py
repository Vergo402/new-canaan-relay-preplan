#!/usr/bin/env python3
"""Prototype test, read-only: the town's ready-made map tiles against the map images the page asks for today.
For each place and zoom it measures the time to a full map (new browser, empty memory), then the shift in pixels
between the two pictures (0, 0 means that the tiles sit in the same position).
Usage: ../.venv/bin/python proto/tile_proto_test.py"""
import base64, os
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(os.path.dirname(HERE), 'mockups'); PAGE = 'file://' + os.path.join(HERE, 'tile-proto.html')
PLACES = [('town centre', 41.1468, -73.4948), ('54 Rocky Brook Rd', 41.19984, -73.48108), ('south end', 41.1150, -73.4900)]
# The best shift of picture b on picture a: the mean grey difference of the edges is the smallest there.
SHIFT = """async ([a, b]) => { const load = s => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = 'data:image/png;base64,' + s; });
  const edge = async s => { const i = await load(s), c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const x = c.getContext('2d'); x.drawImage(i, 0, 0);
    const d = x.getImageData(0, 0, c.width, c.height).data, g = new Float32Array(c.width * c.height), e = new Float32Array(c.width * c.height);
    for (let k = 0; k < g.length; k++) g[k] = (d[4*k] + d[4*k+1] + d[4*k+2]) / 3;
    for (let y = 1; y < c.height - 1; y++) for (let x2 = 1; x2 < c.width - 1; x2++) { const k = y * c.width + x2; e[k] = Math.abs(g[k+1] - g[k-1]) + Math.abs(g[k+c.width] - g[k-c.width]); }
    return { e, w: c.width, h: c.height }; };
  const A = await edge(a), B = await edge(b), M = 12; let best = null, zero = 0;
  for (let dy = -M; dy <= M; dy++) for (let dx = -M; dx <= M; dx++) { let s = 0, n = 0;
    for (let y = 100; y < A.h - 100; y += 2) for (let x = 100; x < A.w - 100; x += 2) { s += Math.abs(A.e[y * A.w + x] - B.e[(y + dy) * B.w + x + dx]); n++; }
    s /= n; if (!dx && !dy) zero = s; if (!best || s < best.s) best = { s, dx, dy }; }
  return { dx: best.dx, dy: best.dy, best: +best.s.toFixed(2), atZero: +zero.toFixed(2) }; }"""

def shot(pw, layer, svc, lat, lng, z, roads=False, path=None):
    b = pw.chromium.launch(channel='chrome'); q = b.new_page(viewport={'width': 1100, 'height': 800})  # a new browser: no image is in memory
    q.goto('%s?layer=%s&svc=%s&lat=%f&lng=%f&z=%d%s' % (PAGE, layer, svc, lat, lng, z, '&roads=1' if roads else ''))
    try: q.wait_for_function('window.__loadMs !== undefined', timeout=90000); ms = q.evaluate('window.__loadMs')
    except Exception: ms = -1
    if roads: q.wait_for_function('window.__roads !== undefined', timeout=30000)
    q.wait_for_timeout(600); png = q.screenshot(path=path, clip={'x': 60, 'y': 0, 'width': 1040, 'height': 760}); n = q.evaluate('[window.__n || document.querySelectorAll(".leaflet-tile").length, window.__level]'); b.close()
    return ms, png, n

with sync_playwright() as pw:
    cmp_b = pw.chromium.launch(channel='chrome'); cmp_q = cmp_b.new_page()
    for svc in ('NewCanaanBasemapPlanimetric', 'NewCanaanOrtho'):
        print('\n' + svc)
        for name, lat, lng in PLACES:
            for z in (14, 16, 17, 18, 19, 20):
                if svc == 'NewCanaanOrtho' and z in (14, 16, 19): continue
                te, pe, ne = shot(pw, 'export', svc, lat, lng, z); tt, pt, nt = shot(pw, 'tile', svc, lat, lng, z)
                s = cmp_q.evaluate(SHIFT, [base64.b64encode(pe).decode(), base64.b64encode(pt).decode()])
                print('  %-18s zoom %d | today %5.1f s (%d images) | tiles %5.2f s (%d tiles, level %s) | shift x %+d y %+d px (difference %.2f, at no shift %.2f)' % (name, z, te / 1000, ne[0], tt / 1000, nt[0], nt[1], s['dx'], s['dy'], s['best'], s['atZero']), flush=True)
    cmp_b.close()
    for z in (18, 20):
        shot(pw, 'tile', 'NewCanaanBasemapPlanimetric', 41.1468, -73.4948, z, True, os.path.join(OUT, 'tile-proto-roads-z%d.png' % z))
        shot(pw, 'export', 'NewCanaanBasemapPlanimetric', 41.1468, -73.4948, z, True, os.path.join(OUT, 'tile-proto-today-z%d.png' % z))

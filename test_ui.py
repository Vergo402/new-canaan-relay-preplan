"""Page test for the New Canaan copy. It drives the built page in Chrome.

Usage: ../.venv/bin/python test_ui.py ["dist/Relay Pumping Pre-plan - New Canaan.html"]
Needs: playwright and Google Chrome (set CHROME_PATH if Playwright cannot find it).
The test does not use the internet. Every network request is answered with
stand-in data. An unmocked request or a console error fails the test.
"""
import json, math, os, re, sys, urllib.parse, pathlib
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
built = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else HERE / 'dist' / 'Relay Pumping Pre-plan - New Canaan.html').resolve()
real = built.read_text(encoding='utf-8')
(HERE / 'out').mkdir(exist_ok=True)
# Behaviour pages use a small hydrant list. The count check uses the real built page.
LNG0, LAT0 = -73.4900, 41.1500
NC_W = [LNG0 - 0.0025, LAT0, 'N-1', 'NC']          # on the road, far from the address
NC_E = [LNG0 + 0.0025, LAT0, 'N-2', 'NC']
DRY = [LNG0 + 0.0005, LAT0 + 0.00005, 'dh-12', 'DRY']  # on the road, the closest to the address
fake = [NC_W, NC_E, DRY]
fake_html = re.sub(r'(id="hydrant-data">).*?(</script>)', lambda m: m.group(1) + json.dumps(fake) + m.group(2), real, count=1, flags=re.S)
assert fake_html != real
(HERE / 'out' / 'test.html').write_text(fake_html, encoding='utf-8')
test_html = HERE / 'out' / 'test.html'
ROAD = [[LNG0 - 0.0030, LAT0], [LNG0 + 0.0030, LAT0]]
ADDR = (LNG0, LAT0 + 0.00025)  # about 90 ft north of the road
RING = [[ADDR[0] - 0.0001, ADDR[1] - 0.0001], [ADDR[0] + 0.0001, ADDR[1] - 0.0001], [ADDR[0] + 0.0001, ADDR[1] + 0.0001], [ADDR[0] - 0.0001, ADDR[1] + 0.0001], [ADDR[0] - 0.0001, ADDR[1] - 0.0001]]
PNG = __import__('base64').b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mO88f7jfwAJHAPb0q7eVQAAAABJRU5ErkJggg==')
CORS = {'Access-Control-Allow-Origin': '*'}
urls, bad, errors, fails = [], [], [], []
HOLD, held = '', []  # v0.35: HOLD is a word in a parcel search. That reply waits in held until the test sends it
GEO, geo = [], []  # the backup address finder: the candidates it gives, and the requests it got
TILE_MODE = ''  # 'abort': the ready-made town tiles do not answer
ELEV, ZMUL = '', 1  # v0.29: ELEV 'fail' makes each ground height request fail; ZMUL scales the stand-in slope (negative: downhill to the north)
ROADS = [{'attributes': {'NameFull': ' TEST HILL ROAD '}, 'geometry': {'paths': [ROAD]}}]  # the road reply; the road join tests change it
FT = 1 / 364000  # one foot north, in degrees of latitude
BUILDINGS, DRIVES, DRIVE_MODE, DEF_RING, reqs = [], [], '', RING, []  # building and driveway replies; DRIVE_MODE '' | 'abort' | 'error'; reqs: the building and driveway requests
KX = 364000 * math.cos(math.radians(LAT0))
def P(x, y): return [LNG0 + x / KX, LAT0 + y / 364000]  # a point x, y feet east and north of the road start
def box_ring(x0, y0, x1, y1): return [P(x0, y0), P(x1, y0), P(x1, y1), P(x0, y1), P(x0, y0)]
def scene(h):
    # a parcel with a building centred 165 ft east and h + 10 ft north of the road start, and an L shaped driveway 12 ft wide from the road to the building
    global RING, BUILDINGS, DRIVES
    RING = box_ring(90, h - 45, 210, h + 45)
    BUILDINGS = [{'attributes': {'OBJECTID': 1}, 'geometry': {'rings': [box_ring(145, h - 5, 185, h + 25)]}}]
    DRIVES = [{'attributes': {'OBJECTID': 7}, 'geometry': {'rings': [[P(-6, -5), P(6, -5), P(6, h - 6), P(140, h - 6), P(140, h + 6), P(-6, h + 6), P(-6, -5)]]}}]
def unscene():
    global RING, BUILDINGS, DRIVES, DRIVE_MODE, ROADS
    RING, BUILDINGS, DRIVES, DRIVE_MODE = DEF_RING, [], [], ''; ROADS = [{'attributes': {'NameFull': ' TEST HILL ROAD '}, 'geometry': {'paths': [ROAD]}}]
def side_road(gap_ft, name='SIDE LANE'):
    # the main road, and a side road that runs north from gap_ft north of it, 55 ft east of the address: the address snaps to the side road
    return [{'attributes': {'NameFull': 'TEST HILL ROAD'}, 'geometry': {'paths': [ROAD]}},
            {'attributes': {'NameFull': name}, 'geometry': {'paths': [[[LNG0 + 0.0002, LAT0 + gap_ft * FT], [LNG0 + 0.0002, LAT0 + 0.002]]]}}]

def handle(route):
    req = route.request; u = req.url; urls.append(u)
    if '/MapServer/17/query' in u or '/MapServer/18/query' in u:
        reqs.append((req.method, u, req.post_data or ''))
        if '/MapServer/18/' in u and DRIVE_MODE == 'abort': route.abort()
        elif '/MapServer/18/' in u and DRIVE_MODE == 'error': route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps({'error': {'code': 400, 'message': 'Unable to complete operation.'}}))
        else: route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps({'features': BUILDINGS if '/MapServer/17/' in u else DRIVES}))
    elif ELEV == 'fail' and ('getSamples' in u or 'epqs.nationalmap.gov' in u): route.abort()
    elif 'getSamples' in u:
        pts = json.loads(urllib.parse.parse_qs(req.post_data or '')['geometry'][0])['points']
        samples = [{'location': {'x': x, 'y': y}, 'locationId': i, 'value': str(100 + ZMUL * ((y - LAT0) * 8900 + (x - LNG0) * 1500)), 'rasterId': 1, 'resolution': 1} for i, (x, y) in enumerate(pts)]
        route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps({'samples': samples}))
    elif '/MapServer/0/query' in u:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
        if HOLD and HOLD in q['where'][0]: held.append(route); return
        feats = [] if 'NOWHERE' in q['where'][0] else [{'attributes': {'ParcelPolygon.StreetAddr': '100 TEST HILL RD'}, 'geometry': {'rings': [RING]}},
                                                         {'attributes': {'ParcelPolygon.StreetAddr': '100 TEST HILL RD EXT'}, 'geometry': {'rings': [[[x + 0.01, y] for x, y in RING]]}}]
        route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps({'features': feats}))
    elif 'geocode.arcgis.com' in u:
        geo.append(u); route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps({'candidates': GEO}))
    elif '/MapServer/29/query' in u:
        route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps({'features': ROADS}))
    elif TILE_MODE == 'abort' and 'tighebond' in u and '/tile/' in u: route.abort()
    elif '/export' in u or '/tile/' in u: route.fulfill(status=200, content_type='image/png', body=PNG)
    elif u.startswith('file:'): route.continue_()
    else: bad.append(u); route.abort()

def ok(name, cond, info=''):
    print(('PASS ' if cond else 'FAIL ') + name + ('  -> ' + str(info) if info != '' else ''))
    if not cond: fails.append(name)
# The licence text of each library is in the built page, before the code of that library.
flat = ' '.join(real.split())
at = [flat.find(t) for t in ('Redistributions in binary form must reproduce the above copyright notice', 'Leaflet 1.9.4, a JS library', 'Permission is hereby granted, free of charge', 'var qrcode = function()')]
ok('the BSD 2-Clause text is before the Leaflet code, and the MIT text is before the QR code', 0 <= at[0] < at[1] < at[2] < at[3], at)

def to_plan(q):  # v0.31: go back to the planner view. Safe to call twice.
    if q.evaluate("document.getElementById('side').classList.contains('set')"): q.click('#btnSettingsBack')
def open_sec(q, key):
    to_plan(q)
    q.evaluate("k => { const s=document.querySelector('#side .sec[data-k=' + k + ']'); if (!s.querySelector('.bd').classList.contains('op')) s.firstElementChild.click(); }", key)
def clear(q):
    open_sec(q, 'route'); q.click('#btnClear'); q.click('#btnClearYes'); q.wait_for_timeout(300)
def pclick(q):  # v0.31: the pump button is in step 2. Open step 2, then click the button.
    open_sec(q, 'lay'); q.wait_for_timeout(250); q.locator('#btnPumps').click()
def status(q): return q.inner_text('#status')
SEEN = "try { localStorage.setItem('nc-relay-nocloud-off', '1'); localStorage.setItem('nc-relay-seen-%s', '1'); } catch (e) {}" % re.search(r'id="btnNews"[^>]*>([^<]+)<', real).group(1)  # v0.31: the list of updates does not open in the older checks
def new_page(b, html, seen=True):
    q = b.new_page(viewport={'width': 1440, 'height': 900})
    if seen: q.add_init_script(SEEN)
    q.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    q.on('pageerror', lambda e: errors.append('PAGEERROR ' + str(e)))
    q.route('**/*', handle); q.goto(html.resolve().as_uri()); q.wait_for_timeout(800); return q
def search(q, text='100 Test Hill Road, New Canaan, CT 06840'):
    open_sec(q, 'addr'); q.fill('#geoText', text); q.click('#geoForm button'); q.wait_for_timeout(600)
def pt(q, lng, lat, dx=0, dy=0):  # page coordinates of a map point, moved by dx and dy pixels
    p = q.evaluate("([lng, lat]) => { const m = window.__relay.map.latLngToContainerPoint([lat, lng]); return [m.x, m.y]; }", [lng, lat])
    bb = q.locator('#map').bounding_box(); return bb['x'] + p[0] + dx, bb['y'] + p[1] + dy
def lay(q, kind, lay_id):
    open_sec(q, 'lay'); q.select_option('#sourceType', kind); q.click(lay_id)

with sync_playwright() as p:
    chrome = os.environ.get('CHROME_PATH')
    b = p.chromium.launch(executable_path=chrome, args=['--no-sandbox']) if chrome else p.chromium.launch(channel='chrome')

    # ---- the real built page: header, rows, counts ----
    pg = new_page(b, built)
    ok('page loads with no console error', not errors, errors)
    ok('no district row and no district select', pg.locator('#setDistrict').count() == 0 and pg.locator('#side .sec[data-k=dist]').count() == 0 and 'district' not in pg.inner_text('#side').lower())
    labels = pg.evaluate("[...document.querySelectorAll('#side .sec[data-k] .su')].map(b => b.firstElementChild.innerText.toUpperCase())")
    ok('exactly three setup rows: 1. ADDRESS, 2. WATER SUPPLY, 3. ROUTE', labels == ['1. ADDRESS', '2. WATER SUPPLY', '3. ROUTE'], labels)
    ok('header subtitle', pg.inner_text('.brand p') == 'New Canaan, CT · Pilot v1.0 · Planning aid only. Verify on site.', pg.inner_text('.brand p'))
    data = json.loads((HERE / 'data' / 'hydrants.json').read_text())
    n_nc, n_dry = sum(1 for h in data if h[3] == 'NC'), sum(1 for h in data if h[3] == 'DRY')
    ok('data: 283 hydrants and 27 dry hydrants', (n_nc, n_dry) == (283, 27), (n_nc, n_dry))
    ct = pg.text_content('#distCount')
    ok('count text has the real counts and the survey sentence', ct == '%d hydrants and %d dry hydrants in New Canaan (town data). The hydrant survey is from 2005 and can be incomplete.' % (n_nc, n_dry), ct)
    ok('status starts without a district step', status(pg) == 'Find the address in step 1.', status(pg))
    ok('the legend shows Hydrant and Dry hydrant', pg.inner_text('.lgd').split() == ['Hydrant', 'Dry', 'hydrant'], pg.inner_text('.lgd'))
    names = pg.evaluate("[...document.querySelectorAll('.leaflet-control-layers label')].map(l => l.innerText.trim())")
    ok('layer names are the New Canaan ones', names == ['Town street map', 'Aerial photo', 'USGS topo map', 'New Canaan town line', 'Hydrants and dry hydrants', '5 ft contours (zoom in close)', 'Buildings'], names)
    ok('settings list the town hydrant source, and no Westchester text anywhere in the page', 'Town of New Canaan GIS (Tighe & Bond), survey 2005' in pg.inner_text('#setView') or 'survey 2005' in pg.evaluate("document.getElementById('setView').textContent")
       and not re.search(r'Westchester|Greenburgh|YHFD|county', pg.evaluate("document.body.innerText"), re.I))
    ok('no map request goes to a Westchester server', urls and not any('westchestergov' in u for u in urls), len(urls))
    tiles = [u for u in urls if 'NewCanaanBasemapPlanimetric/MapServer/tile/' in u]
    ok('the street map uses the ready-made town tiles (level/row/column), and no export image', tiles and all(re.search(r'/tile/\d+/\d+/\d+$', u) for u in tiles) and not any('NewCanaanBasemapPlanimetric/MapServer/export' in u for u in urls), len(tiles))
    ok('the tiles stay in the tile area: under 80 requests for the first view', len(tiles) < 80, len(tiles))
    gaps = pg.evaluate("(() => { const t = [...document.querySelectorAll('.towntiles img')].map(i => [i.offsetLeft, i.offsetTop, i.offsetWidth]), last = Math.max(...t.map(a => a[0])); return t.filter(a => a[0] < last && !t.some(b => b[0] === a[0] + a[2] && b[1] === a[1])).length; })()")
    ok('the tiles touch: each tile has a neighbour at its right edge', gaps == 0, gaps)
    pg.close()
    TILE_MODE = 'abort'; ne = len(errors); mark = len(urls); pg = new_page(b, test_html); pg.wait_for_timeout(1200)
    ok('when no town tile loads, the map changes to the export images', any('NewCanaanBasemapPlanimetric/MapServer/export' in u for u in urls[mark:]) and pg.evaluate("document.querySelectorAll('.towntiles img').length") == 0)
    TILE_MODE = ''; errors[ne:] = [e for e in errors[ne:] if 'ERR_FAILED' not in e]  # each aborted tile logs one console error; it is expected here
    pg.close()

    # ---- address search ----
    q = new_page(b, test_html); mark = len(urls)
    search(q)
    qs = [u for u in urls[mark:] if '/MapServer/0/query' in u]
    prm = urllib.parse.parse_qs(urllib.parse.urlparse(qs[0]).query) if qs else {}
    ok('address search asks only for ParcelPolygon.StreetAddr', qs and prm['outFields'] == ['ParcelPolygon.StreetAddr'] and 'CAMA' not in qs[0], prm.get('outFields'))
    ok('address search normalises the text (upper case, RD, no town, state, or ZIP)', qs and prm['where'] == ["UPPER(ParcelPolygon.StreetAddr) LIKE '100 TEST HILL RD%'"], prm.get('where'))
    f = q.evaluate('window.__relay.found()')
    ok('the shortest exact match gives the point (mean of the ring) and the label', f and abs(f['lng'] - ADDR[0]) < 1e-6 and abs(f['lat'] - ADDR[1]) < 1e-6 and f['label'] == '100 Test Hill Rd, New Canaan', f)
    ok('the address row shows the label and the status says Found', q.evaluate("document.querySelector('#side .sec[data-k=addr] .su span').textContent") == '100 Test Hill Rd, New Canaan' and status(q).startswith('Found: 100 Test Hill Rd, New Canaan.'), status(q))
    mark = len(urls); search(q, "NOWHERE's lane")
    w = urllib.parse.parse_qs(urllib.parse.urlparse([u for u in urls[mark:] if '/MapServer/0/query' in u][0]).query)['where'][0]
    ok('a single quote is doubled and a missing address gives the no-match status', "NOWHERE''S LA%'" in w and status(q).startswith('No match for that address'), (w, status(q)))
    ok('with no town match the page asks the backup finder for the typed text only', len(geo) == 1 and urllib.parse.parse_qs(urllib.parse.urlparse(geo[0]).query)['SingleLine'] == ["NOWHERE's lane, New Canaan, CT"] and 'token' not in geo[0], geo)
    cand = lambda x, y, score=100, typ='StreetAddress', st='29 Nowhere Close': {'address': st, 'location': {'x': x, 'y': y}, 'score': score, 'attributes': {'Addr_type': typ, 'StAddr': st}}
    GEO[:] = [cand(-73.30, 42.0), cand(LNG0, LAT0 + 0.001, 80), cand(LNG0, LAT0 + 0.001, 100, 'StreetAddress'), cand(LNG0 + 0.0003, LAT0 + 0.0004, 100, 'PointAddress')]
    search(q, '29 NOWHERE close'); f = q.evaluate('window.__relay.found()')
    ok('the backup finder gives the first good point inside the town (not out of town, a low score, or a guess along a street)', f and abs(f['lng'] - LNG0 - 0.0003) < 1e-6 and abs(f['lat'] - LAT0 - 0.0004) < 1e-6 and f['label'] == '29 Nowhere Close, New Canaan', f)
    ok('the status says that the backup pin is approximate', status(q).startswith('Found: 29 Nowhere Close, New Canaan. This address is not in the town lot list, so the pin is approximate'), status(q))
    GEO[:] = [cand(-73.30, 42.0)]; search(q, '29 NOWHERE close')
    ok('a backup answer outside the town gives the no-match status', status(q).startswith('No match for that address'), status(q))
    GEO[:] = []; n = len(geo)
    mark = len(urls); search(q, '29 Canaan Cl'); w = urllib.parse.parse_qs(urllib.parse.urlparse([u for u in urls[mark:] if '/MapServer/0/query' in u][0]).query)['where'][0]; f = q.evaluate('window.__relay.found()')
    ok('a known complex street searches its town lot, with no backup call', w == "UPPER(ParcelPolygon.StreetAddr) LIKE '289 NEW NORWALK RD #MAIN%'" and len(geo) == n, (w, len(geo)))
    ok('the complex label has the typed address and the town lot, and the status says that the pin is on the complex', f and f['label'] == '29 Canaan Close (289 New Norwalk Rd), New Canaan' and 'largest building of the complex' in status(q), (f, status(q)))
    search(q)
    ok('a town match does not call the backup finder', len(geo) == n, len(geo))

    # ---- Hydrant auto draw ends on an NC record, never a DRY one ----
    lay(q, 'Hydrant', '#layRev'); open_sec(q, 'route'); q.click('#btnDraft')
    try: q.wait_for_function("window.__relay.state.points.length > 1", timeout=8000)
    except Exception: pass
    st = q.evaluate('window.__relay.state'); mk = [u for u in urls if '/MapServer/29/query' in u]
    ok('the road query uses layer 29 and asks for NameFull', mk and 'outFields=NameFull' in mk[0])
    src = st['sourceHydrant'] or {}
    ok('Hydrant auto draw makes a route that starts on an NC hydrant, not the closer dry one', st['draft'] and src.get('code') == 'NC' and src.get('num') in ('N-1', 'N-2'), (src, status(q)))
    ok('the auto draw status names the town road and the route has PDP values', 'Test Hill Road' in status(q) and q.evaluate("[500, 750, 1000, 1250, 1500, 2000].every(f => window.__relay.state.results[f].segs.every(s => s.pdp >= 50 && s.pdp % 5 === 0))"), status(q))
    ok('the route row says Auto route from hydrant', 'Auto route from hydrant N-' in q.evaluate("document.querySelector('#side .sec[data-k=route] .su span').textContent"))

    # ---- print card footer ----
    q.click('#btnCard'); q.wait_for_timeout(500)
    foot = q.inner_text('#cardBody .foot')
    ok('card footer (v0.29, short): the settings and the safety text, and no Westchester text. The hydrant source is in the Settings view.', foot.startswith('Settings: 5" LDH, maximum PDP 185 PSI') and not re.search('Westchester|Greenburgh', foot) and foot.endswith('The pump operator sets pressures from the gauges on scene.'), foot[-200:])
    q.click('#btnBack')

    # ---- Clear keeps the page working ----
    clear(q)
    open_sec(q, 'route'); q.click('#btnDraft'); ok('after Clear no district is asked for and the next step is the source type', 'district' not in status(q).lower() and 'source type' in status(q), status(q))
    search(q); lay(q, 'Draft site', '#layFwd'); open_sec(q, 'route'); q.click('#btnDraft')
    ok('Draft site auto draw waits for a source click', status(q) == 'Click the water source on the map.', status(q))

    # ---- Draft site: a source click in 75 ft snaps to a dry hydrant ----
    q.evaluate('window.__relay.map.setView([%f, %f], 17, {animate: false})' % (LAT0, LNG0)); q.wait_for_timeout(500)
    x, y = pt(q, DRY[0], DRY[1], 6, 5); q.mouse.click(x, y); q.wait_for_timeout(1200)
    st = q.evaluate('window.__relay.state')
    ok('Draft site source click snaps to the dry hydrant and says so', st['sourceHydrant'] == {'num': 'dh-12', 'code': 'DRY'} and abs(st['points'][0]['lng'] - DRY[0]) < 1e-9 and status(q).startswith('Source set on dry hydrant dh-12. Auto route: draft site to'), (st['sourceHydrant'], status(q)))
    ok('the route row says Auto route from dry hydrant', q.evaluate("document.querySelector('#side .sec[data-k=route] .su span').textContent") == 'Auto route from dry hydrant dh-12')
    # a traced S point and a dragged S marker
    clear(q); search(q); lay(q, 'Draft site', '#layFwd'); open_sec(q, 'route'); q.click('#btnDraw'); q.wait_for_timeout(200)
    x, y = pt(q, DRY[0], DRY[1], -7, 4); q.mouse.click(x, y); q.wait_for_timeout(200)
    st = q.evaluate('window.__relay.state')
    ok('Draft site traced S point snaps to the dry hydrant; forward status says Source set on dry hydrant', st['sourceHydrant'] and st['sourceHydrant']['code'] == 'DRY' and status(q) == 'Source set on dry hydrant dh-12. Now click along the hose path.', status(q))
    x, y = pt(q, LNG0 - 0.0015, LAT0 + 0.0003); q.mouse.click(x, y); q.wait_for_timeout(150)
    q.click('#btnFinish'); q.wait_for_selector('#flowTable', timeout=8000); q.wait_for_timeout(300)
    st = q.evaluate('window.__relay.state')
    ok('a traced route still gives results with PDP values', st['profile'] and all(s['pdp'] >= 50 and s['pdp'] % 5 == 0 for s in st['results']['1250']['segs']), [s['pdp'] for s in st['results']['1250']['segs']])
    q.evaluate("window.__relay.map.setView([%f, %f], 18, {animate: false})" % (st['points'][0]['lat'], st['points'][0]['lng'])); q.wait_for_timeout(400)
    sx, sy = pt(q, DRY[0], DRY[1])
    hdl = q.locator('.vx').first; hb = hdl.bounding_box(); q.mouse.move(hb['x'] + 6, hb['y'] + 6); q.mouse.down(); q.mouse.move(sx + 8, sy + 8, steps=6); q.mouse.up(); q.wait_for_timeout(500)
    st = q.evaluate('window.__relay.state')
    ok('a dragged S marker on a Draft site snaps back to the dry hydrant', st['sourceHydrant'] and st['sourceHydrant']['code'] == 'DRY' and abs(st['points'][0]['lng'] - DRY[0]) < 1e-9, st['sourceHydrant'])
    q.close()

    # ---- Hydrant type never snaps to a dry hydrant; popups; markers ----
    q = new_page(b, test_html); search(q); lay(q, 'Hydrant', '#layFwd'); open_sec(q, 'route'); q.click('#btnDraw')
    q.evaluate('window.__relay.map.setView([%f, %f], 17, {animate: false})' % (LAT0, LNG0)); q.wait_for_timeout(500)
    x, y = pt(q, DRY[0], DRY[1], 4, 4); q.mouse.click(x, y); q.wait_for_timeout(200)
    st = q.evaluate('window.__relay.state')
    ok('Hydrant type: a click on the dry hydrant does not snap', st['sourceHydrant'] is None and abs(st['points'][0]['lng'] - DRY[0]) > 1e-7 and status(q) == 'Source set. Now click along the hose path.', (st['sourceHydrant'], status(q)))
    q.close(); q = new_page(b, test_html)  # a fresh page: the trace is over
    q.evaluate('window.__relay.map.setView([%f, %f], 17, {animate: false})' % (LAT0, LNG0)); q.wait_for_timeout(400)
    x, y = pt(q, DRY[0], DRY[1]); q.mouse.click(x, y); q.wait_for_timeout(300)
    ok('dry hydrant popup text', q.inner_text('.leaflet-popup-content') == 'Dry hydrant dh-12\nTown of New Canaan data', q.inner_text('.leaflet-popup-content'))
    x, y = pt(q, NC_E[0], NC_E[1]); q.mouse.click(x, y); q.wait_for_timeout(300)
    ok('hydrant popup text', q.inner_text('.leaflet-popup-content') == 'Hydrant N-2\nTown of New Canaan data', q.inner_text('.leaflet-popup-content'))
    sq = q.evaluate("(() => { const d = document.querySelector('.dry'); const c = getComputedStyle(d); return [c.backgroundColor, c.width, c.height]; })()")
    ok('dry hydrant draws as a blue square', sq == ['rgb(31, 95, 168)', '11px', '11px'], sq)

    # ---- plan files and storage ----
    q.set_input_files('#fileOpen', files=[{'name': 'w.json', 'mimeType': 'application/json', 'buffer': json.dumps({'app': 'yhfd-relay-calculator', 'points': [{'lat': LAT0, 'lng': LNG0}]}).encode()}]); q.wait_for_timeout(400)
    ok('a Westchester plan file is refused', status(q).startswith('The page could not open that file.') and q.evaluate('window.__relay.state.points.length') == 0, status(q))
    q.set_input_files('#fileOpen', files=[{'name': 'n.json', 'mimeType': 'application/json', 'buffer': json.dumps({'app': 'nc-relay-calculator', 'points': []}).encode()}]); q.wait_for_timeout(400)
    ok('a New Canaan plan file opens and the page keeps working', status(q) == 'Plan opened. It has no route.' and q.locator('#setDistrict').count() == 0, status(q))
    q.click('#btnSettings'); q.click('#btnSaveDefaults'); q.wait_for_timeout(200)
    keys = q.evaluate('Object.keys(localStorage)')
    ok('storage keys start with nc- (the seen mark of the list of updates and the defaults)', sorted(keys) == ['nc-relay-defaults-v1', 'nc-relay-nocloud-off', 'nc-relay-seen-v1.0'], keys)
    q.close()

    # ---- v0.26 road join: a side road that stops short of the road it meets ----
    def hydrant_draft(gap_ft, name='SIDE LANE'):
        global ROADS
        ROADS = side_road(gap_ft, name); q = new_page(b, test_html); search(q); lay(q, 'Hydrant', '#layRev'); open_sec(q, 'route'); q.click('#btnDraft')
        try: q.wait_for_function("window.__relay.state.points.length > 1 || !/Looking/.test(document.getElementById('status').textContent)", timeout=8000)
        except Exception: pass
        q.wait_for_timeout(300); r = (q.evaluate('window.__relay.state'), status(q)); q.close(); return r
    st, s1 = hydrant_draft(30)
    ok('road join: a side road 30 ft short of the main road gets an auto route to a hydrant', st['draft'] and len(st['points']) > 1 and (st['sourceHydrant'] or {}).get('code') == 'NC' and 'Side Lane' in s1, s1)
    st, s1 = hydrant_draft(49)
    ok('road join: 49 ft short still joins (the limit is 50 ft)', st['draft'] and len(st['points']) > 1, s1)
    st, s1 = hydrant_draft(60)
    ok('road join: 60 ft short does not join, and the page says to draw manually', not st['points'] and 'no hydrant in 1 mile by road' in s1 and 'Draw the route manually' in s1, s1)
    st, s1 = hydrant_draft(30, 'MERRITT PARKWAY')
    ok('road join: a parkway is never joined', not st['points'], s1)
    ROADS = [{'attributes': {'NameFull': ' TEST HILL ROAD '}, 'geometry': {'paths': [ROAD]}}]
    q = new_page(b, test_html)
    jb = q.evaluate('''() => { const J = window.__relay.joinBreaks, F = 1 / 364000, L = -73.49, A = 41.15;
      const mk = () => [{ name: 'MAIN', path: [[L - 0.003, A], [L + 0.003, A]] }, { name: 'SIDE', path: [[L, A + 20 * F], [L, A + 0.002]] }];
      const r1 = mk(), j1 = J(r1, 50), r2 = mk(), j2 = J(r2, 50, [L - 0.01, A + 0.0001, L + 0.01, A + 0.01]);
      const loop = [{ name: 'MAIN', path: [[L - 0.003, A], [L + 0.003, A]] }, { name: 'LOOP', path: [[L, A + 30 * F], [L + 0.0003, A + 0.0003], [L - 0.0003, A + 0.0003], [L, A + 30 * F]] }];
      const j3 = J(loop, 50);
      return { n1: j1.length, ft1: j1[0] && Math.round(j1[0].ft), shared: r1[0].path.length === 3 && r1[2] && r1[2].path.length === 2, n2: j2.length, n3: j3.length, ft3: j3[0] && Math.round(j3[0].ft) }; }''')
    ok('road join: one 20 ft join, the join point becomes a shared point on the main road', jb['n1'] == 1 and jb['ft1'] == 20 and jb['shared'], jb)
    ok('road join: a road end outside the search box is not joined', jb['n2'] == 0, jb)
    ok('road join: the start of a closed cul-de-sac loop is joined', jb['n3'] == 1 and jb['ft3'] == 30, jb)
    q.close()

    # ---- driveway line and building address point ----
    def draft_at(h, mode='', roads=None, drives=True):
        global DRIVE_MODE, ROADS
        scene(h); DRIVE_MODE = mode
        if not drives: DRIVES.clear()
        if roads is not None: ROADS = roads
        q = new_page(b, test_html); search(q); f = q.evaluate('window.__relay.found()'); lay(q, 'Hydrant', '#layRev'); open_sec(q, 'route'); q.click('#btnDraft')
        try: q.wait_for_function("/^(Auto route|No auto route|Found)/.test(document.getElementById('status').textContent)", timeout=10000)
        except Exception: pass
        q.wait_for_timeout(500); r = (q.evaluate('window.__relay.state'), status(q), f); q.close(); return r
    def feet(a, b): return math.hypot((a['lng'] - b['lng']) * KX, (a['lat'] - b['lat']) * 364000)
    def mid_ft(p): return ((p['lng'] - LNG0) * KX, (p['lat'] - LAT0) * 364000)
    # (a) the building gives the address point
    scene(400); mark = len(reqs); q = new_page(b, test_html); search(q); f = q.evaluate('window.__relay.found()')
    ok('found is the middle of the building, not the middle of the lot', f and abs(mid_ft(f)[0] - 165) < 1 and abs(mid_ft(f)[1] - 410) < 1, mid_ft(f) if f else f)
    br = [r for r in reqs[mark:] if '/MapServer/17/' in r[1]]; bq = urllib.parse.parse_qs(br[0][2]) if br else {}
    ok('the building request is a POST that asks for OBJECTID and the parcel polygon, and no owner field', br and br[0][0] == 'POST' and bq['outFields'] == ['OBJECTID'] and bq['geometryType'] == ['esriGeometryPolygon'] and 'rings' in bq['geometry'][0] and not re.search('owner|CAMA', br[0][2], re.I), br[:1])
    q.close()
    BUILDINGS = [{'attributes': {'OBJECTID': 2}, 'geometry': {'rings': [box_ring(1000, 1000, 1400, 1300)]}}]  # a large building outside the lot
    q = new_page(b, test_html); search(q); f = q.evaluate('window.__relay.found()'); q.close()
    ok('a building outside the parcel is ignored: found is the middle of the lot', f and abs(mid_ft(f)[0] - 150) < 1 and abs(mid_ft(f)[1] - 400) < 1, mid_ft(f) if f else f)
    BUILDINGS = BUILDINGS + [{'attributes': {'OBJECTID': 3}, 'geometry': {'rings': [box_ring(100, 380, 110, 390)]}}, {'attributes': {'OBJECTID': 4}, 'geometry': {'rings': [box_ring(170, 410, 200, 440)]}}]  # a shed, then a larger house
    q = new_page(b, test_html); search(q); f = q.evaluate('window.__relay.found()'); q.close()
    ok('the largest building inside the parcel wins', f and abs(mid_ft(f)[0] - 185) < 1 and abs(mid_ft(f)[1] - 425) < 1, mid_ft(f) if f else f)
    # (b) the driveway line
    st, s1, f = draft_at(400)
    pts = st['points']; north = [p for p in pts if (p['lat'] - LAT0) * 364000 > 2]; path = [pts[len(pts) - len(north) - 1]] + north if north else pts
    ok('the route follows the driveway: more than 3 points off the road, the last one is the address', len(north) > 3 and feet(pts[-1], f) < 1.5, (len(north), s1))
    ok('the status text says then the driveway', st['draft'] and re.fullmatch(r'Auto route: hydrant N-\d to 100 Test Hill Rd, New Canaan\. It follows Test Hill Road, then the driveway \(\d+ ft\)\. Drag a point to change the line\. Click the line to add a point\.', s1) is not None and not st['draftShort'], s1)
    straight = feet(path[0], path[-1]); along = sum(feet(path[i - 1], path[i]) for i in range(1, len(path)))
    ok('the driveway part is longer than the straight line, and about as long as the L', along > straight * 1.1 and 480 < along < 640, (round(along), round(straight)))
    ok('the status length is the driveway length', abs(int(re.search(r'driveway \(([\d,]+) ft', s1).group(1).replace(',', '')) - along) < 3, (s1, along))
    ok('the driveway route has PDP values', all(s['pdp'] >= 50 and s['pdp'] % 5 == 0 for s in st['results']['1250']['segs']))
    # (c) no driveway outline: the route of today
    st0, s0, f0 = draft_at(400, drives=False); s0 = re.sub(r'N-\d', 'N-x', s0)
    ok('with no driveway outline the route is the straight line and the text of today', st0['draft'] and s0 == 'Auto route: hydrant N-x to 100 Test Hill Rd, New Canaan. It follows Test Hill Road. Drag a point to match the driveway. Click the line to add a point.' and feet(st0['points'][-1], f0) < 1.5 and len([p for p in st0['points'] if (p['lat'] - LAT0) * 364000 > 2]) == 1, s0)
    # (e) a failed driveway request gives the route of today
    ne = len(errors)
    for mode in ('error', 'abort'):
        st1, s2, f1 = draft_at(400, mode)
        ok('a failed driveway request (%s) gives the route and the text of today' % mode, st1['draft'] and re.sub(r'N-\d', 'N-x', s2) == s0 and len(st1['points']) == len(st0['points']), s2)
    gone = [e for e in errors[ne:] if 'ERR_FAILED' in e]; errors[ne:] = [e for e in errors[ne:] if 'ERR_FAILED' not in e]  # the aborted request logs one console error; it is expected here
    ok('the aborted driveway request logged exactly one console error', len(gone) == 1, gone)
    # (f) an address over 500 ft from the road
    st2, s3, f2 = draft_at(700)
    ok('an address 700 ft from the road gets a route with a driveway', st2['draft'] and 'then the driveway (' in s3 and feet(st2['points'][-1], f2) < 1.5, s3)
    st3, s4, f3 = draft_at(700, drives=False)
    ok('the same address with no driveway outline: no road is near this address (as today)', not st3['points'] and 'no road is near this address' in s4, s4)
    # (d) the driveway counts toward the 1 mile limit
    V = 2132  # the road from the address goes 137 ft east, V south, 548 east, V north to hydrant N-2: about 4,950 ft
    LOOP = [{'attributes': {'NameFull': 'TEST HILL ROAD'}, 'geometry': {'paths': [[[LNG0 - 0.0005, LAT0], [LNG0 + 0.0005, LAT0]], [[LNG0 + 0.0005, LAT0], [LNG0 + 0.0005, LAT0 - V * FT], [LNG0 + 0.0025, LAT0 - V * FT], [LNG0 + 0.0025, LAT0]]]}}]
    st4, s5, f4 = draft_at(400, '', LOOP, drives=False)
    ok('control: with no driveway outline the hydrant is under 1 mile by road and the route is made', st4['draft'] and len(st4['points']) > 1, s5)
    st5, s6, f5 = draft_at(400, '', LOOP)
    ok('road alone under 1 mile, road + driveway over: the far text says by road and driveway', not st5['points'] and re.fullmatch(r'No auto route: the nearest hydrant by road and driveway is N-\d, about 5,\d00 ft away\. That is more than 1 mile\. Select a different water source type, or draw the route manually\.', s6) is not None, s6)
    unscene()

    # ---- v0.29 (review of 2026-11-29): no stale result, the card prints the cautions, Clear starts a new plan, the card locks the engines ----
    def plan29(name, pts, **kw):  # a plan file in out/. pts: (ft north, ft east) from the road start, in water order
        st = {'hose': 5, 'cap': 185, 'residual': 20, 'slack': 10, 'hosePerEngine': 1000, 'lay': 'reverse'}; st.update(kw.pop('settings', {}))
        PP = [{'lat': LAT0 + n / 364000, 'lng': LNG0 + e / KX} for n, e in pts]
        d = {'app': 'nc-relay-calculator', 'version': 1, 'name': name, 'notes': 'Gate code 12', 'sourceType': 'Hydrant', 'sourceHydrant': None, 'points': PP, 'flow': 500, 'settings': st, 'manual': {}, 'addr': {'lat': PP[-1]['lat'], 'lng': PP[-1]['lng'], 'label': name}}
        d.update(kw); fp = HERE / 'out' / ('plan29-' + re.sub(r'\W+', '-', name) + '.json'); fp.write_text(json.dumps(d)); return str(fp)
    def open29(q, fp): q.set_input_files('#fileOpen', fp); q.wait_for_selector('#flowTable', timeout=8000); q.wait_for_timeout(400)
    S29 = "(() => { const s=window.__relay.state, box=document.getElementById('staleBox'); return {stale:s.stale, failed:s.failed, box:box?box.innerText:null, table:!!document.getElementById('flowTable'), em:document.querySelectorAll('.em').length, profile:document.getElementById('profile').innerHTML.length, card:document.getElementById('btnCard').disabled, save:document.getElementById('btnSave').disabled, hose:s.profile?Math.round(s.profile.h[s.profile.n-1]):null, pts:s.points.length}; })()"
    CW29 = "[...document.querySelectorAll('#cardBody .blk')].map(b => b.querySelector('.cw') ? b.querySelector('.cw').innerText : '')"
    DRAG29 = "(() => { const m=[]; window.__relay.map.eachLayer(l => { if (l.options && l.options.icon && /class=\"em /.test(l.options.icon.options.html||'')) m.push(!!(l.dragging && l.dragging.enabled())); }); return m; })()"
    ne = len(errors); k = new_page(b, test_html)
    open29(k, plan29('Dogleg', [(0, 0), (1100, 2200), (2200, 0)])); a29 = k.evaluate(S29)
    ELEV = 'fail'
    k.evaluate("(() => { const ms=[]; window.__relay.map.eachLayer(l => { if (l.options && l.options.title==='Drag to move this point') ms.push(l); }); ms[1].fire('contextmenu', {originalEvent:new MouseEvent('contextmenu')}); })()"); k.wait_for_timeout(1500); b29 = k.evaluate(S29)
    ok('v0.29 C1: a point is removed while the ground height read fails: no result table, no engine marker, no profile, and a notice with Try again', b29['pts'] == 2 and b29['stale'] and b29['failed'] and not b29['table'] and b29['em'] == 0 and b29['profile'] == 0 and b29['box'].startswith('No result for this route. The page could not read ground heights.') and k.locator('#btnRetry').count() == 1 and 'could not read ground heights' in status(k), b29)
    ok('v0.29 C1: with no result Make card is disabled and Save plan stays enabled', b29['card'] and not b29['save'], (b29['card'], b29['save']))
    ELEV = ''; k.click('#btnRetry'); k.wait_for_selector('#flowTable', timeout=8000); k.wait_for_timeout(300); c29 = k.evaluate(S29)
    ok('v0.29 C1: Try again gives the result of the new, shorter route and enables Make card', not c29['stale'] and c29['table'] and c29['em'] >= 2 and c29['profile'] > 0 and not c29['card'] and c29['hose'] < a29['hose'] * 0.6 and c29['box'] is None, (a29['hose'], c29['hose']))
    errors[ne:] = [e for e in errors[ne:] if 'ERR_FAILED' not in e]  # each aborted ground height request logs one console error; it is expected here
    clear(k)
    h3 = k.evaluate("(() => { const s=window.__relay.state, b=document.querySelector('#side .sec[data-k=addr]').firstElementChild; return [s.name, s.notes, document.getElementById('planName').value, document.getElementById('planNotes').value, b.classList.contains('req'), b.classList.contains('ok'), s.stale]; })()")
    ok('v0.29 H3: Clear removes the plan name and the notes, and the address step is required again', h3 == ['', '', '', '', True, False, False], h3)
    ok('v0.29 H3: the Clear box says that the name and the notes go', 'The pre-plan name and the notes go too.' in k.text_content('#clearBox'))
    ZMUL = -1.7
    open29(k, plan29('Steep site', [(0, 0), (1000, 0), (2000, 0), (3000, 0)], settings={'hosePerEngine': 5000}))
    pw = [e.inner_text() for e in k.locator('#results .warn').all()]; k.click('#btnCard'); k.wait_for_timeout(600); cw = k.evaluate(CW29)
    down = [t for t in pw if t.startswith('Downhill run')]
    ok('v0.29 H1: a downhill run above 200 PSI: the 500 GPM card block prints the same caution text as the planner', len(down) == 1 and cw[0] == 'Caution. ' + down[0] and 'above the 200 PSI LDH limit' in down[0], (down, cw))
    ok('v0.29: the card footer holds the settings and the safety text only', k.inner_text('#cardBody .foot') == 'Settings: 5" LDH, maximum PDP 185 PSI, intake 20 PSI, slack 10%, 5,000 ft of hose on each engine. Each PDP is a minimum. This card does not show the flow the water source can give. Planning aid only. The pump operator sets pressures from the gauges on scene.', k.inner_text('#cardBody .foot'))
    k.click('#btnBack'); ZMUL = 1
    open29(k, plan29('Hand site', [(0, 500), (1000, 500), (2000, 500), (3000, 500)], manual={'500': [100], '1250': [100], '2000': [100]}))
    pw = ' '.join(e.inner_text() for e in k.locator('#results .warn').all()); k.click('#btnCard'); k.wait_for_timeout(600); cw = k.evaluate(CW29)
    ok('v0.29 H1: a hand-moved relay with a section that is too long: each of the three card blocks prints both cautions; the planner keeps its texts and the Reset button', all(x.startswith('Caution. ') and 'One hose section is longer than 1,000 ft, the supply hose on one engine.' in x and x.endswith('Relay positions were moved by hand.') for x in cw) and 'Relay positions for this flow were moved by hand.' in pw and 'Move the relay engine, or select Reset to automatic.' in pw and k.locator('#btnAuto').count() == 1, cw)
    fit3 = k.evaluate("[document.getElementById('map').getBoundingClientRect().height, document.getElementById('right').scrollHeight - 57.6, document.getElementById('cardBody').classList.contains('tight'), parseFloat(getComputedStyle(document.querySelector('#cardBody .notes')).minHeight)]")
    print('CARD WITH CAUTIONS IN ALL THREE BLOCKS (extreme case, can need a second page):', fit3)
    ok('v0.29: a card that is too long with the map at 1.8 in gives the Notes box no minimum height', abs(fit3[0] - 172.8) < 1 and fit3[2] is True and fit3[3] == 0, fit3)  # v0.33: the box fills the height of the QR row, so the check reads the minimum height
    k.screenshot(path=str(HERE / 'out' / 'v29-card-cautions.png'), full_page=True)
    man = k.evaluate('JSON.stringify(window.__relay.state.manual)'); d1 = k.evaluate(DRAG29); bx = k.locator('.em.R').first.bounding_box()
    k.mouse.move(bx['x'] + 10, bx['y'] + 10); k.mouse.down(); k.mouse.move(bx['x'] + 10, bx['y'] + 70, steps=6); k.mouse.up(); k.wait_for_timeout(400)
    ok('v0.29 M1: on the card preview no engine marker drags, and a drag on a relay changes nothing', len(d1) >= 3 and not any(d1) and k.evaluate('JSON.stringify(window.__relay.state.manual)') == man, d1)
    c = k.evaluate("[...document.querySelectorAll('.em')].map(e => getComputedStyle(e).cursor)")
    ok('v0.36: on the card preview each engine marker shows the default cursor', len(c) >= 3 and set(c) == {'default'}, c)
    k.click('#btnBack'); k.wait_for_timeout(400); d2 = k.evaluate(DRAG29)
    ok('v0.29 M1: back in the planner the engine markers drag again', len(d2) >= 3 and all(d2), d2)
    open29(k, plan29('One caution site', [(0, 1300), (1000, 1300), (2000, 1300), (3000, 1300)], manual={'500': [100]})); k.click('#btnCard'); k.wait_for_timeout(600)
    fit1 = k.evaluate("[document.getElementById('map').getBoundingClientRect().height, document.getElementById('right').scrollHeight - 57.6, document.querySelectorAll('#cardBody .cw').length, document.getElementById('cardBody').classList.contains('tight'), document.querySelector('#cardBody .notes').getBoundingClientRect().height]")
    ok('v0.29 H1: a card with cautions in one flow block fits one page (10.1 in) and the map stays 1.8 in or more', fit1[1] <= 969.6 and fit1[0] >= 172.7 and fit1[2] >= 1, fit1)
    ok('v0.29: a card that fits keeps the 0.45 in Notes box for handwriting', fit1[3] is False and fit1[4] >= 43, fit1)
    k.screenshot(path=str(HERE / 'out' / 'v29-card-one-caution.png'), full_page=True); k.click('#btnBack')
    open29(k, plan29('Plain site', [(0, 900), (800, 900), (1600, 900)])); k.click('#btnCard'); k.wait_for_timeout(500)
    ok('v0.29 H1: a plan with no caution has no caution box on the card', k.locator('#cardBody .cw').count() == 0 and k.locator('#cardBody .blk').count() == 3)
    k.click('#btnBack')
    # ---- v0.30 (review item M4): a plan file is checked when it opens ----
    X4 = '<img src=x onerror="window.__m4=1">'; R4 = [(0, 900), (800, 900), (1600, 900), (2400, 900)]
    open29(k, plan29(X4, R4, notes=X4, sourceHydrant={'num': X4, 'code': X4}, sourceType=X4, settings={'cap': X4, 'lay': 'constructor'}))
    k.click('#btnCard'); k.wait_for_timeout(500)
    m4 = k.evaluate("(() => { const s=window.__relay.state; return [window.__m4 === undefined, document.querySelectorAll('img[src=x]').length, typeof s.settings.cap, s.settings.lay, s.sourceType, document.getElementById('status').textContent, document.getElementById('status').className]; })()")
    ok('v0.30 M4: script text in a plan file does not run and makes no element', m4[0] and m4[1] == 0, m4)
    ok('v0.30 M4: a bad maximum PDP, lay, and source type are not used, and the status names them', m4[2] == 'number' and m4[3] is None and m4[4] == '' and m4[5] == 'Plan opened. 3 settings in the file were not valid: maximum PDP, lay, water source type. The page does not use them. Check step 2.' and m4[6] == 'err', m4)
    k.click('#btnBack')
    open29(k, plan29('M4 hose', R4, settings={'hose': 6}))
    m4 = k.evaluate("[window.__relay.state.settings.hose, document.getElementById('status').textContent, document.getElementById('results').innerText.indexOf('NaN')]")
    ok('v0.30 M4: hose size 6 gives the default hose, the mockup status line, and no NaN', m4 == [5, 'Plan opened. 1 setting in the file was not valid: hose size. The page uses your default for it. Check step 2.', -1], m4)
    open29(k, plan29('M4 relays', R4, manual={'500': [1.5, 'x'], '123': [3]}))
    m4 = k.evaluate("[JSON.stringify(window.__relay.state.manual), document.getElementById('status').textContent, document.getElementById('results').innerText.indexOf('NaN')]")
    ok('v0.30 M4: relay positions that are not whole sample numbers are not used', m4[0] == '{}' and 'not valid: relay positions. The page does not use it.' in m4[1] and m4[2] == -1, m4)
    open29(k, plan29('M4 good', R4, manual={'500': [20]}, settings={'cap': 200, 'residual': 50}))
    m4 = k.evaluate("(() => { const s=window.__relay.state; return [JSON.stringify(s.manual), s.settings.cap, s.settings.residual, s.settings.lay, s.sourceType, document.getElementById('status').textContent.slice(0,16), document.getElementById('status').className]; })()")
    ok('v0.30 M4: a valid plan file opens as before, with its settings and hand positions', m4 == ['{"500":[20]}', 200, 50, 'reverse', 'Hydrant', 'Route calculated', ''], m4)
    # ---- v0.36 fix 1: a plan with a bad route point or with too many points is refused as a whole ----
    open29(k, plan29('Points good', R4))
    P36 = "JSON.stringify((s => [s.points, s.name, s.settings])(window.__relay.state))"
    for label, pts in (('a point with lat null', [{'lat': None, 'lng': -73.79}, {'lat': 41.1, 'lng': -73.79}]), ('401 points', [{'lat': 41.1 + i * 0.00001, 'lng': -73.79} for i in range(401)])):
        was = k.evaluate(P36); k.set_input_files('#fileOpen', plan29('Points bad', R4, points=pts)); k.wait_for_timeout(400)
        got = k.evaluate("[document.getElementById('status').textContent, document.getElementById('status').className]")
        ok('v0.36: a plan file with ' + label + ' is refused and the plan on the page does not change', got == ['The page could not open that file. This file is not a relay plan.', 'err'] and k.evaluate(P36) == was, got)
    P400 = [{'lat': LAT0 + i * 5 / 364000, 'lng': LNG0 + 900 / KX} for i in range(400)]
    open29(k, plan29('Points 400', R4, points=P400)); k.wait_for_timeout(600)
    ST36 = "[window.__relay.state.points.length, document.getElementById('status').textContent, document.getElementById('status').className]"
    got = k.evaluate(ST36); ok('v0.36: a plan file with exactly 400 points opens', got[0] == 400 and got[1].startswith('Route calculated') and got[2] == '', got)
    FULL36 = 'A route can have 400 points at most. Remove a point first.'
    open_sec(k, 'route'); k.click('#btnDraw'); k.wait_for_timeout(400); bx = k.locator('#map').bounding_box(); at = (bx['x'] + 120, bx['y'] + bx['height'] / 2)
    k.mouse.click(*at); k.wait_for_timeout(600); got = k.evaluate(ST36)
    ok('v0.36: with 400 points a map click in drawing mode adds no point and says why', got == [400, FULL36, 'err'], got)
    k.evaluate('window.__relay.state.points.pop()'); k.mouse.click(*at); k.wait_for_timeout(600); got = k.evaluate(ST36)
    ok('v0.36: with 399 points the same click adds a point', got[0] == 400 and got[1] != FULL36, got)
    got = k.evaluate("(() => { const r = window.__relay, a = r.state.points[0]; r.state.points.pop(); r.map.fire('click', {latlng: L.latLng(a.lat, a.lng + 360)}); return [r.state.points.length, r.state.points[0].lng, a.lng]; })()")
    ok('v0.36: a click on a second copy of the world makes a point with a longitude in range', got[0] == 400 and abs(got[1] - got[2]) < 1e-6, got)
    k.click('#btnFinish'); k.wait_for_timeout(1200)
    got = k.evaluate("""(() => { const r = window.__relay, c = document.getElementById('showHandles'); if (!c.checked) c.click(); const find = f => { let x; r.map.eachLayer(l => { if (!x && l.options && f(l.options)) x = l; }); return x; };
      return [[find(o => o.title === 'Click to add a point'), {}], [find(o => o.color === '#111' && o.weight === 8), {latlng: L.latLng(r.state.points[3])}]].map(([l, e]) => { document.getElementById('status').textContent = ''; if (!l) return null; l.fire('click', e); return [r.state.points.length, document.getElementById('status').textContent]; }); })()""")
    ok('v0.36: with 400 points the middle handle and the route line add no point', got == [[400, FULL36], [400, FULL36]], got)
    k.close()

    # ---- v0.31 (port of the Westchester v0.30 and v0.31 checks): the list of updates, pump capacity, relay add and remove ----
    def fresh():
        q = b.new_context(viewport={'width':1440,'height':900}).new_page(); q.add_init_script(SEEN)
        q.on('console', lambda m: errors.append(m.text) if m.type=='error' else None)
        q.on('pageerror', lambda e: errors.append('PAGEERROR '+str(e)))
        q.route('**/*', handle); return q
    UDT = "(() => { const b=document.querySelector('.ud'); return b && !b.hidden && getComputedStyle(b).display!='none' ? b.querySelector('[role=status]').textContent : null; })()"
    # ---- v0.30: the list of updates. These pages do not have the "seen" mark. ----
    e30 = len(errors)
    def fresh30(w=1440, h=900, touch=False):
        q = b.new_context(viewport={'width':w,'height':h}, has_touch=touch, is_mobile=touch).new_page()
        q.add_init_script("try { localStorage.setItem('nc-relay-nocloud-off', '1'); } catch (e) {}")  # v0.32: the no-cloud warning does not open in the v0.30 checks
        q.on('pageerror', lambda e: errors.append('PAGEERROR '+str(e))); q.route('**/*', handle); return q
    def go30(q, f=None): q.goto((f or test_html).resolve().as_uri()); q.wait_for_timeout(700)
    OPEN30 = "document.getElementById('news').open"; KEYS30 = "Object.keys(localStorage).filter(k => k.indexOf('seen') >= 0)"
    n30 = fresh30(); go30(n30)
    vs = n30.evaluate("[...document.querySelectorAll('#news h3 b')].map(x => x.textContent)"); hv = n30.inner_text('#btnNews')
    ok('v0.30: the list of updates opens on the first open, and the focus is on Close', n30.evaluate(OPEN30) and n30.evaluate("document.activeElement.id")=='btnNewsClose')
    ok('v0.30: the newest version is first and equals the header version, the order goes down, and the last is v0.29', vs[0]==hv and vs==sorted(vs, key=lambda v: [-int(n) for n in v[1:].split('.')]) and vs[-1]=='v0.29' and len(set(vs))==len(vs), (vs, hv))
    n30.screenshot(path='out/v30_news.png')
    n30.emulate_media(media='print'); ok('v0.30: the list does not print', n30.evaluate("getComputedStyle(document.getElementById('news')).display")=='none'); n30.emulate_media(media='screen')
    ok('v0.30: no seen mark before the list closes', n30.evaluate(KEYS30)==[], n30.evaluate(KEYS30))
    n30.click('#btnNewsClose'); n30.wait_for_timeout(200); c30 = (n30.evaluate(OPEN30), n30.evaluate(KEYS30))
    n30.reload(); n30.wait_for_timeout(700)
    ok('v0.30: Close keeps one seen mark, and the list does not open again after a reload', c30==(False, ['nc-relay-seen-'+hv]) and not n30.evaluate(OPEN30), c30)
    n30.click('#btnNews'); n30.wait_for_timeout(200); o30 = n30.evaluate(OPEN30); n30.keyboard.press('Escape'); n30.wait_for_timeout(200)
    ok('v0.30: the version in the header opens the list again, Escape closes it, and the focus goes back', o30 and not n30.evaluate(OPEN30) and n30.evaluate("document.activeElement.id")=='btnNews', o30)
    n30.evaluate("localStorage.clear(); localStorage.setItem('nc-relay-seen-v0.29', '1')"); n30.reload(); n30.wait_for_timeout(700)
    ok('v0.30: a seen mark from an older version does not stop the list', n30.evaluate(OPEN30))
    n30.keyboard.press('Escape'); n30.wait_for_timeout(200); n30.reload(); n30.wait_for_timeout(700)
    ok('v0.30: Escape also keeps the seen mark', not n30.evaluate(OPEN30))
    x30 = fresh30(); x30.add_init_script("Object.defineProperty(window, 'localStorage', { get: function () { throw new Error('blocked'); } })"); go30(x30); x30.click('#btnNoCloudOk'); x30.wait_for_timeout(200); bo = x30.evaluate(OPEN30); x30.click('#btnNewsClose'); x30.wait_for_timeout(200)
    ok('v0.30: with blocked storage the list opens, closes, and the page works', bo and not x30.evaluate(OPEN30) and x30.evaluate("!!window.__relay"), bo)
    go30(n30); n30.evaluate("window.__relay.state.drawing = true; window.__relay.state.points = [[41.27,-73.78],[41.271,-73.78]]")
    n30.click('#btnNews'); n30.keyboard.press('Enter'); n30.wait_for_timeout(200)
    ok('v0.30: Enter on Close does not finish a route that the user traces', not n30.evaluate(OPEN30) and n30.evaluate('window.__relay.state.drawing')==True)
    p30 = fresh30(390, 600, True); go30(p30)
    g30 = p30.evaluate("(() => { const d=document.getElementById('news').getBoundingClientRect(), c=document.getElementById('btnNewsClose').getBoundingClientRect(), l=document.querySelector('#news .ls'); return [d.left>=0 && d.right<=innerWidth && d.top>=0 && d.bottom<=innerHeight, c.bottom<=d.bottom && c.height>=44, l.scrollHeight>l.clientHeight, l.scrollWidth<=l.clientWidth]; })()")
    ok('v0.30: on a phone the list fits the screen, scrolls inside, and Close stays in view', g30==[True]*4, g30)
    p30.screenshot(path='out/v30_news_phone.png'); p30.click('#btnNewsClose'); p30.wait_for_timeout(200); p30.screenshot(path='out/v30_phone_closed.png')
    # ---- v0.31 phase: engine pump capacity (optional). No pump data: the page is as before. ----
    e31 = len(errors)
    ZMUL = 1; ELEV = ''
    R4 = [(0, 0), (800, 0), (1600, 0), (2400, 0)]
    CW31 = "[...document.querySelectorAll('#cardBody .blk')].map(b => b.querySelector('.cw') ? b.querySelector('.cw').innerText : '')"
    B31 = dict(settings={'cap':200,'hosePerEngine':3000})  # PDPs: 500 [170], 1000 [180,175], 1500 [165,165,165,160], 2000 [185 x5, 155]
    PD31 = "JSON.stringify([500,750,1000,1250,1500,2000].map(q => window.__relay.state.results[q].segs.map(g => g.pdp)))"
    FT31 = "Object.fromEntries([...document.querySelectorAll('#flowTable tbody tr')].map(r => [r.dataset.q, r.cells[2].innerText.replace(/\\n/g, ' | ')]))"
    ROWS31 = "[...document.querySelectorAll('#results .en')].map(e => e.innerText.replace(/\\n/g, ' | '))"
    def pump31(q, **v):  # set the pump selects like a user
        if q.get_attribute('#btnPumps', 'aria-expanded') != 'true': pclick(q)
        for key, sel in (('all','#pumpAll'),('s','#pumpS'),('r','#pumpR'),('a','#pumpA')): q.select_option(sel, str(v.get(key, 0)))
        q.wait_for_timeout(200)
    k = fresh(); k.goto(test_html.resolve().as_uri()); k.wait_for_timeout(700)
    open_sec(k, 'lay'); k.wait_for_timeout(300)
    s31 = k.evaluate("(() => { const b=document.getElementById('btnPumps'), p=document.getElementById('pumpPanel'), st=document.getElementById('status'), h=[...document.querySelectorAll('#side h2')].find(x => x.textContent.indexOf('4. Read')==0); return [p.hidden, getComputedStyle(p).display, b.textContent, b.getAttribute('aria-expanded'), !!b.closest('.sec[data-k=lay]') && !!(b.compareDocumentPosition(document.getElementById('sourceType')) & 4), p.getAttribute('aria-label'), document.getElementById('right').getBoundingClientRect().left, Object.keys(window.__relay.state.pumps).join(), 'pumps' in window.__relay.state.settings, b.getBoundingClientRect().width]; })()")
    ok('v0.31: the pump panel is hidden at the start and takes no space, and the button is in step 2 above the water source type', s31[:9] == [True, 'none', 'Engine pump capacity ›', 'false', True, 'Your pumps', 400, 'all,s,r,a', False], s31)
    ok('v0.31: the button is full width of the side bar', s31[9] > 340, s31[9])
    open29(k, plan29('P31', R4, **B31))
    h0 = k.evaluate("document.getElementById('results').innerHTML"); pd0 = k.evaluate(PD31)
    ok('v0.31: with no pump data the results have no pump mark and no pump text', k.locator('#results .pm, #results .pl').count() == 0 and 'pump capacity' not in k.inner_text('#results').lower() and 'no pump data' not in k.inner_text('#results') and 'pump, ok' not in k.inner_text('#results').lower())
    k.click('#btnCard'); k.wait_for_timeout(500); c0 = k.evaluate("document.getElementById('cardBody').innerHTML"); k.click('#btnBack'); k.wait_for_timeout(300)
    ok('v0.31: with no pump data the card has no pump caution', 'pump capacity' not in c0.lower() and 'class="cw"' not in c0, c0.count('class="cw"'))
    # open, close, Escape, focus
    pclick(k); k.wait_for_timeout(200)
    o31 = k.evaluate("(() => { const p=document.getElementById('pumpPanel'), r=p.getBoundingClientRect(); return [p.hidden, r.width, document.getElementById('right').getBoundingClientRect().left, document.getElementById('btnPumps').getAttribute('aria-expanded'), document.activeElement.id, innerHeight - r.height]; })()")
    ok('v0.31: the button opens the panel, 270 px wide, as a column left of the map, and the focus goes to Close', o31[:5] == [False, 270, 670, 'true', 'btnPumpsClose'] and abs(o31[5]) < 2, o31)
    pt31 = k.inner_text('#pumpPanel')
    ok('v0.31: the panel texts are as in the mockup', all(t in pt31 for t in ('Your pumps', 'Close ×', 'Optional. "Not known" means no check. The page then assumes that the pump can give each flow.', 'Pump capacity of each engine (GPM)', 'All engines', 'Or set a different engine. Water moves left to right.', 'Source', 'All relays', 'Attack', 'The page keeps each PDP low enough for the pump to give the flow. It adds relay engines when necessary.', 'A flow above a pump rating gets a caution. More relay engines do not help there.', 'The page does not check the water source.', 'Remove this data')), pt31)
    sel31 = k.evaluate("(() => { const o = id => [...document.getElementById(id).options].map(x => x.value + ':' + x.textContent); const n = id => document.getElementById(id).getAttribute('aria-label') || (document.getElementById(id).labels[0] || {}).textContent; return [o('pumpAll'), o('pumpS'), o('pumpR')[0], o('pumpA').length, ['pumpAll','pumpS','pumpR','pumpA'].map(n)]; })()")
    ok('v0.31: the selects hold Not known or All, then the eight ratings with commas, and each has a name', sel31[0] == ['0:Not known','750:750','1000:1,000','1250:1,250','1500:1,500','1750:1,750','2000:2,000','2250:2,250','2500:2,500'] and sel31[1][0] == '0:All' and sel31[2] == '0:All' and sel31[3] == 9 and all(sel31[4]), sel31)
    ok('v0.31: the diagram has the three marks S, R, A in one row', k.evaluate("[...document.querySelectorAll('#pumpPanel .pdg i')].map(x => x.textContent).join('')") == 'SRA')
    k.click('#btnPumpsClose'); k.wait_for_timeout(200)
    ok('v0.31: Close hides the panel, gives back the space, and the focus returns to the button', k.evaluate("[document.getElementById('pumpPanel').hidden, document.getElementById('right').getBoundingClientRect().left, document.activeElement.id, document.getElementById('btnPumps').getAttribute('aria-expanded')]") == [True, 400, 'btnPumps', 'false'])
    pclick(k); k.keyboard.press('Escape'); k.wait_for_timeout(200)
    ok('v0.31: Escape closes the panel and gives the focus back to the button', k.evaluate("[document.getElementById('pumpPanel').hidden, document.activeElement.id]") == [True, 'btnPumps'])
    # all engines 1,500
    pump31(k, all=1500); k.click('#flowTable tr[data-q="2000"]'); k.wait_for_timeout(300)
    ft = k.evaluate(FT31); rw = k.evaluate(ROWS31); wn = [e.inner_text() for e in k.locator('#results .warn.bad').all()]
    nm = ['Source'] + ['Relay %d' % i for i in range(1, 6)]
    ok('v0.31: all engines 1,500: flows up to 1,500 GPM show Pumps OK with source not checked, 2,000 GPM shows Over pump capacity', all('Pumps OK | source not checked' in ft[str(q)] for q in (500,750,1000,1250,1500)) and 'Over pump capacity' in ft['2000'] and 'source not checked' not in ft['2000'] and 'Pumps OK' not in ft['2000'], ft)
    ok('v0.31: the over mark is red and the OK mark is green', k.evaluate("[getComputedStyle(document.querySelector('#flowTable tr[data-q=\"2000\"] .pm')).color, getComputedStyle(document.querySelector('#flowTable tr[data-q=\"500\"] .pm.ok')).color]") == ['rgb(179, 38, 30)', 'rgb(34, 114, 58)'])
    ok('v0.31: 2,000 GPM engine rows: each engine that is over says the PDP, the net, and the capacity', all('At this PDP (180 PSI net) the pump capacity is about 1,300 GPM' in rw[i] and '| 200 | PDP' in rw[i] for i in range(5)) and 'the pump capacity is about 1,500 GPM' in rw[5] and int(re.search(r'\((\d+) PSI net\)', rw[5]).group(1)) == int(re.search(r'\| (\d+) \| PDP', rw[5]).group(1)) - 20 <= 165, rw)  # v0.37: whole lengths. 500 ft sections: 160 friction + climb + 20 gives PDP 200, net 180; capacity 1,500 x (1 - 0.3 x 15/35) = 1,307, shown as 1,300. The last section is shorter, so its net is 165 or less and its capacity is the full 1,500
    ok('v0.31: 2,000 GPM attack row says the flow is above the pump rating', 'This flow is above the 1,500 GPM pump rating' in rw[6], rw[6])
    ex = 'Over pump capacity at this PDP. Source: about 1,300 GPM. Relay 1: about 1,300 GPM. Relay 2: about 1,300 GPM. Relay 3: about 1,300 GPM. Relay 4: about 1,300 GPM. Relay 5: about 1,500 GPM. Attack: 1,500 GPM pump. The flow is above the pump rating. More relay engines do not help.'
    ok('v0.31: the planner shows the caution as a red warning with the engines that are over', ex in wn, wn)
    k.click('#flowTable tr[data-q="1500"]'); k.wait_for_timeout(300); rw = k.evaluate(ROWS31)
    ok('v0.31: 1,500 GPM engine rows say the pump is OK at this PDP, and no warning shows', all('1,500 GPM pump, OK at this PDP' in rw[i] for i in range(4)) and '1,500 GPM pump, OK' in rw[4] and 'OK at this PDP' not in rw[4] and k.locator('#results .warn.bad').count() == 0, rw)
    pd1 = k.evaluate(PD31)
    ok('v0.31: the pump data does not change any PDP in the result', pd0 == pd1, (pd0, pd1))
    # Some pumps OK: only the source has a value
    pump31(k, s=1500); k.click('#flowTable tr[data-q="500"]'); k.wait_for_timeout(300); ft = k.evaluate(FT31); rw = k.evaluate(ROWS31)
    ok('v0.31: only the source rated: Some pumps OK with source not checked, and never Pumps OK', ft['500'] == 'Source engine alone | Some pumps OK | source not checked' and ft['1000'].startswith('1 relay engine | Some pumps OK') and all('Pumps OK' not in v.replace('Some pumps OK', '') for v in ft.values()), ft)
    ok('v0.31: only the source rated: the source row has its line and the other engines say no pump data', '1,500 GPM pump, OK at this PDP' in rw[0] and 'no pump data' in rw[-1], rw)
    k.click('#flowTable tr[data-q="1000"]'); k.wait_for_timeout(300); rw = k.evaluate(ROWS31)
    ok('v0.31: a relay and the attack engine with no rating say no pump data', 'no pump data' in rw[1] and 'no pump data' in rw[2] and 'no pump data' not in rw[0], rw)
    # relay and attack values: different engine
    pump31(k, a=750); k.click('#flowTable tr[data-q="500"]'); k.wait_for_timeout(300); ft = k.evaluate(FT31)
    ok('v0.31: an attack pump of 750 GPM is over for 1,000 GPM and OK for 500 GPM', 'Over pump capacity' not in ft['500'] and 'Over pump capacity' in ft['1000'] and 'Over pump capacity' in ft['2000'], ft)
    pump31(k, r=1000); k.click('#flowTable tr[data-q="1250"]'); k.wait_for_timeout(300); rw = k.evaluate(ROWS31)
    ok('v0.31: a relay rating of 1,000 GPM is over for 1,250 GPM, with the capacity near 1,000 GPM', 'At this PDP (145 PSI net) the pump capacity is about 1,000 GPM' in rw[1] and 'no pump data' in rw[0], rw)
    # source type: a source that is not a hydrant has no residual at its intake
    pump31(k, all=2250); k.click('#flowTable tr[data-q="2000"]'); k.wait_for_timeout(300); ft = k.evaluate(FT31)
    ok('v0.31: a hydrant source: 2,250 GPM pumps are OK at 2,000 GPM', k.evaluate("window.__relay.state.sourceType") == 'Hydrant' and ft['2000'] == '6 relay engines | Pumps OK | source not checked', ft)  # v0.37: whole lengths, 7 sections of 400 ft or less
    open_sec(k, 'lay'); k.select_option('#sourceType', 'Draft site'); k.click('#flowTable tr[data-q="2000"]'); k.wait_for_timeout(300); ft = k.evaluate(FT31); rw = k.evaluate(ROWS31)
    # v0.37: the source section is 400 ft, so the source PDP is 165. At a source that is not a hydrant the net pressure is the PDP, 165, the 100% rating point, so the 2,250 GPM pump is OK.
    ok('v0.31: a source that is not a hydrant: the source engine net pressure equals its PDP (165, the 100% rating point), so the 2,250 GPM pump is OK', 'Over pump capacity' not in ft['2000'] and ft['2000'].startswith('6 relay engines | Pumps OK') and '2,250 GPM pump, OK at this PDP' in rw[0] and '| 165 | PDP' in rw[0] and '2,250 GPM pump, OK at this PDP' in rw[1], (ft['2000'], rw[0]))
    k.select_option('#sourceType', 'Hydrant')
    # v0.37: tells apart "net = PDP at a source that is not a hydrant" from "net = PDP - 20". All pumps 1,500 GPM at 1,500 GPM.
    # The source engine PDP limit is 165 + its intake: Hydrant 185, Draft site 165. So the draft site source has a PDP of 165 or less and lays less hose than the hydrant source.
    sg37 = {}
    for st37 in ('Hydrant', 'Draft site'):
        k9 = fresh(); k9.goto(test_html.resolve().as_uri()); k9.wait_for_timeout(700)
        open29(k9, plan29('P37 ' + st37, R4, sourceType=st37, pumps={'all': 1500, 's': 0, 'r': 0, 'a': 0}, **B31)); sg37[st37] = k9.evaluate("window.__relay.state.results[1500].segs.map(g => [g.hose, g.pdp])"); k9.close()
    ok('v0.37: pump limit of the source engine: Hydrant 165 + 20, Draft site 165, so the draft site source has a lower PDP and lays less hose', sg37['Hydrant'][0][1] > 165 and sg37['Draft site'][0][1] <= 165 and sg37['Draft site'][0][0] < sg37['Hydrant'][0][0], sg37)
    # Remove this data
    pclick(k) if k.get_attribute('#btnPumps', 'aria-expanded') != 'true' else None
    k.click('#btnPumpsClear'); k.wait_for_timeout(300)
    ok('v0.31: Remove this data sets the four values to Not known and removes every mark', k.evaluate("JSON.stringify(window.__relay.state.pumps)") == '{"all":0,"s":0,"r":0,"a":0}' and k.evaluate("['pumpAll','pumpS','pumpR','pumpA'].map(i => document.getElementById(i).value).join()") == '0,0,0,0' and k.locator('#results .pm, #results .pl').count() == 0)
    k.click('#flowTable tr[data-q="500"]'); k.wait_for_timeout(200); h1 = k.evaluate("document.getElementById('results').innerHTML")
    pump31(k, all=1500); k.click('#btnPumpsClear'); k.click('#btnPumpsClose'); k.wait_for_timeout(200); h2 = k.evaluate("document.getElementById('results').innerHTML")
    # proof: fails when a set-then-remove of pump data leaves any change in the HTML of the results
    ok('v0.31: after set then remove the results HTML equals the HTML with no pump data', h1 == h2 and h1 == h0)
    k.click('#btnCard'); k.wait_for_timeout(500); c1 = k.evaluate("document.getElementById('cardBody').innerHTML"); k.click('#btnBack'); k.wait_for_timeout(300)
    ok('v0.31: after set then remove the card HTML equals the card HTML with no pump data', c0 == c1)
    # card
    pump31(k, all=1500); k.click('#btnCard'); k.wait_for_timeout(600)
    cw = k.evaluate(CW31); cb = k.evaluate("[...document.querySelectorAll('#cardBody .blk')].map(b => b.querySelector('.fl b').textContent)")
    ok('v0.31: the panel closes when the card opens', k.evaluate("[document.getElementById('pumpPanel').hidden, getComputedStyle(document.getElementById('pumpPanel')).display]") == [True, 'none'])
    # proof: fails when the card does not print the pump caution in the flow block, or prints it in a block that is not over
    ok('v0.31: the card prints the pump caution in the 2,000 GPM block only, in the same text as the planner', cb == ['500', '1,250', '2,000'] and cw[0] == '' and cw[1] == '' and cw[2] == 'Caution. ' + ex, cw)
    ok('v0.31: the card footer with pump data names the capacity and says a higher PDP lowers it', k.inner_text('#cardBody .foot') == 'Settings: 5" LDH, maximum PDP 200 PSI, intake 20 PSI, slack 10%, 3,000 ft of hose on each engine, pump capacity: all engines 1,500 GPM. Each PDP is a minimum. A higher PDP lowers the pump capacity. This card does not show the flow the water source can give. Planning aid only. The pump operator sets pressures from the gauges on scene.', k.inner_text('#cardBody .foot'))
    k.screenshot(path='out/v31_card.png'); k.click('#btnBack'); k.wait_for_timeout(300)
    pclick(k); k.click('#btnSettings'); k.wait_for_timeout(200)
    ok('v0.31: the Settings view closes the panel', k.evaluate("document.getElementById('pumpPanel').hidden") is True); to_plan(k)
    # plan file round trip
    pump31(k, all=1500, s=2000, r=1250, a=1750); k.click('#btnPumpsClose')
    with k.expect_download() as dl31: k.click('#btnSave')
    sv = json.loads(pathlib.Path(dl31.value.path()).read_text())
    ok('v0.31: the plan file holds the four pump values', sv.get('pumps') == {'all':1500,'s':2000,'r':1250,'a':1750}, sv.get('pumps'))
    f31 = pathlib.Path('out/plan31-saved.json'); f31.write_text(json.dumps(sv))
    k2 = fresh(); k2.goto(test_html.resolve().as_uri()); k2.wait_for_timeout(700); open29(k2, str(f31))
    ok('v0.31: opening the file gives the same pump data, the selects show it, and the status has no note', k2.evaluate("JSON.stringify(window.__relay.state.pumps)") == '{"all":1500,"s":2000,"r":1250,"a":1750}' and k2.evaluate("['pumpAll','pumpS','pumpR','pumpA'].map(i => document.getElementById(i).value).join()") == '1500,2000,1250,1750' and k2.inner_text('#status').startswith('Route calculated') and k2.locator('#flowTable .pm').count() > 0, k2.inner_text('#status'))
    k2.close()
    k3 = fresh(); k3.goto(test_html.resolve().as_uri()); k3.wait_for_timeout(700)
    open29(k3, plan29('P31 bad', R4, pumps={'all':1234, 's':1500, 'r':'x', 'a':-5}, **B31))
    b31 = k3.evaluate("[JSON.stringify(window.__relay.state.pumps), document.getElementById('status').textContent, document.getElementById('status').className, document.getElementById('pumpAll').value, document.getElementById('pumpS').value]")
    ok('v0.31: bad pump values become Not known, the good one stays, and the status names pump capacity one time', b31[0] == '{"all":0,"s":1500,"r":0,"a":0}' and b31[1] == 'Plan opened. 1 setting in the file was not valid: pump capacity. The page does not use it. Check step 2.' and b31[2] == 'err' and b31[3:] == ['0', '1500'], b31)
    k3.close()
    k3 = fresh(); k3.goto(test_html.resolve().as_uri()); k3.wait_for_timeout(700)
    open29(k3, plan29('P31 none', R4, **B31))
    ok('v0.31: a file with no pumps field gives Not known and no note', k3.evaluate("JSON.stringify(window.__relay.state.pumps)") == '{"all":0,"s":0,"r":0,"a":0}' and k3.inner_text('#status').startswith('Route calculated') and k3.locator('#results .pm').count() == 0)
    k3.close()
    k3 = fresh(); k3.goto(test_html.resolve().as_uri()); k3.wait_for_timeout(700)
    open29(k3, plan29('P31 bad2', R4, pumps='lots', settings={'cap':999, 'hosePerEngine':3000}))
    ok('v0.31: pump capacity joins the other bad values in one status line', 'not valid: maximum PDP, pump capacity.' in k3.inner_text('#status') and k3.evaluate("JSON.stringify(window.__relay.state.pumps)") == '{"all":0,"s":0,"r":0,"a":0}', k3.inner_text('#status'))
    k3.close()
    # Clear
    pump31(k, all=1500); k.click('#btnPumpsClose'); open_sec(k, 'route'); k.click('#btnClear'); cf = k.inner_text('#clearBox')
    ok('v0.31: the Clear question says that the pump capacity goes too', 'The pre-plan name and the notes go too. The settings go back to your defaults. The pump capacity goes too.' in cf, cf)
    k.click('#btnClearYes'); k.wait_for_timeout(300)
    ok('v0.31: Clear removes the pump data', k.evaluate("JSON.stringify(window.__relay.state.pumps)") == '{"all":0,"s":0,"r":0,"a":0}' and k.evaluate("document.getElementById('pumpAll').value") == '0')
    k.close()
    # phone
    ZMUL = 1
    ph = b.new_context(viewport={'width':390,'height':800}, has_touch=True, is_mobile=True); pp = ph.new_page(); pp.add_init_script(SEEN)
    pp.on('pageerror', lambda e: errors.append('PAGEERROR '+str(e))); pp.route('**/*', handle); pp.goto(test_html.resolve().as_uri()); pp.wait_for_timeout(700)
    open29(pp, plan29('P31 phone', R4, **B31))
    pclick(pp); pp.wait_for_timeout(300)
    ph31 = pp.evaluate("(() => { const p=document.getElementById('pumpPanel'), r=p.getBoundingClientRect(), e=document.elementFromPoint(innerWidth/2, innerHeight/2); return [getComputedStyle(p).position, r.left, r.top, r.width == innerWidth, r.height == innerHeight, p.contains(e), p.scrollHeight >= p.clientHeight, +getComputedStyle(p).zIndex > 1000]; })()")
    ok('v0.31: on a phone the panel covers the whole screen above the map', ph31 == ['fixed', 0, 0, True, True, True, True, True], ph31)
    pp.screenshot(path='out/v31_phone.png'); pp.click('#btnPumpsClose'); pp.wait_for_timeout(300)
    ok('v0.31: on a phone Close returns to the page', pp.evaluate("[document.getElementById('pumpPanel').hidden, document.activeElement.id, document.elementFromPoint(innerWidth/2, 20) !== null]") == [True, 'btnPumps', True])
    ph.close()
    eAR = len(errors)
    # v0.31: add and remove a relay engine by hand (selected flow only)
    R21 = [(0, 0), (700, 0), (1400, 0), (2100, 0)]; B21 = dict(settings={'cap':200,'hosePerEngine':3000})  # 1,500 GPM: 2 relays at PDP 190; with 1,500 pumps: 3 relays
    RLY31 = "JSON.stringify([500,750,1000,1250,1500,2000].map(q => window.__relay.state.results[q].relays.length))"
    AUTO31 = "window.__relay.state.results[window.__relay.state.flow].auto"
    WARN31 = "[...document.querySelectorAll('#results .warn')].map(e => e.innerText)"
    a = fresh(); a.goto(test_html.resolve().as_uri()); a.wait_for_timeout(600)
    ok('v0.31: with no route there is no Add button, no Remove button and no hint', a.locator('#btnAddRelay, .rmRelay').count() == 0 and 'Add relay engine' not in a.inner_text('#results'))
    open29(a, plan29('P31 add', R21, **B21)); a.click('#flowTable tr[data-q="1500"]'); a.wait_for_timeout(300)
    n0 = json.loads(a.evaluate(RLY31)); i1 = n0[4]
    ok('v0.31: a result shows the Add button and its hint under the engine rows', a.inner_text('#btnAddRelay') == '+ Add relay engine' and a.evaluate("(() => { const b=document.getElementById('btnAddRelay'), h=b.nextElementSibling, e=b.previousElementSibling; return h.className == 'hint' && h.textContent == 'The page puts the new engine at the middle of the longest hose section. Drag it on the map to move it.' && e.classList.contains('en') && b.getBoundingClientRect().width > 300; })()"), n0)
    ok('v0.31: each relay row has a Remove button with a name, and the Source and Attack rows have none', a.evaluate("[...document.querySelectorAll('#results .en')].map(e => e.querySelectorAll('.rmRelay').length + ':' + [...e.querySelectorAll('.rmRelay')].map(b => b.textContent + b.getAttribute('aria-label') + b.dataset.k).join())").__len__() == i1 + 2 and a.evaluate("[...document.querySelectorAll('#results .en')].map(e => e.querySelectorAll('.rmRelay').length).join('')") == '0' + '1' * i1 + '0' and a.get_attribute('.rmRelay >> nth=0', 'aria-label') == 'Remove Relay 1', a.evaluate("[...document.querySelectorAll('#results .en')].map(e => e.querySelectorAll('.rmRelay').length).join('')"))
    ok('v0.31: with no hand change the results have no moved-by-hand warning', not any('by hand' in w for w in a.evaluate(WARN31)) and a.evaluate(AUTO31) is True)
    pre = a.evaluate("({r: window.__relay.state.results[1500].relays, h: window.__relay.state.profile.h})")
    a.click('#btnAddRelay'); a.wait_for_timeout(500); n1 = json.loads(a.evaluate(RLY31))
    ok('v0.31: Add gives one more relay for the selected flow only', n1[4] == i1 + 1 and [x for j, x in enumerate(n1) if j != 4] == [x for j, x in enumerate(n0) if j != 4], (n0, n1))
    ok('v0.31: after Add the layout is by hand, the warning and Reset show, and the focus is on Add', a.evaluate(AUTO31) is False and any('Relay positions for this flow were moved by hand.' in w and 'Reset to automatic' in w for w in a.evaluate(WARN31)) and a.evaluate("document.activeElement.id") == 'btnAddRelay')
    pos = [0] + pre['r'] + [len(pre['h']) - 1]; sec = max(range(len(pos) - 1), key=lambda t: pre['h'][pos[t+1]] - pre['h'][pos[t]]); mid = (pre['h'][pos[sec]] + pre['h'][pos[sec+1]]) / 2
    now = a.evaluate("window.__relay.state.results[1500].relays"); new = [x for x in now if x not in pre['r']]
    ok('v0.31: the new engine sits in the longest hose section, at its middle (within one sample)', len(new) == 1 and pos[sec] < new[0] < pos[sec+1] and abs(pre['h'][new[0]] - mid) <= 30, (pre['r'], now, mid, [pre['h'][x] for x in new]))
    ok('v0.31: the undo box says Relay engine added.', a.evaluate(UDT) == 'Relay engine added.', a.evaluate(UDT))
    a.click('.ud button'); a.wait_for_timeout(500)
    ok('v0.31: Undo takes the added engine back', json.loads(a.evaluate(RLY31)) == n0 and a.evaluate(AUTO31) is True and a.evaluate("JSON.stringify(window.__relay.state.manual)") == '{}')
    a.click('.rmRelay >> nth=0'); a.wait_for_timeout(500); n2 = json.loads(a.evaluate(RLY31))
    ok('v0.31: Remove in a row gives one fewer relay for this flow only, by hand, with the focus on Add and the undo text', n2[4] == i1 - 1 and [x for j, x in enumerate(n2) if j != 4] == [x for j, x in enumerate(n0) if j != 4] and a.evaluate(AUTO31) is False and a.evaluate("document.activeElement.id") == 'btnAddRelay' and a.evaluate(UDT) == 'Relay engine removed.', (n0, n2, a.evaluate(UDT)))
    a.click('#btnAuto'); a.wait_for_timeout(400)
    ok('v0.31: Reset to automatic gives the automatic count again', json.loads(a.evaluate(RLY31)) == n0 and a.evaluate(AUTO31) is True and not any('by hand' in w for w in a.evaluate(WARN31)))
    # the map: a click on a relay engine opens the popup with Remove
    def mclick(sel):
        bb = a.locator(sel).first.bounding_box(); a.mouse.click(bb['x']+bb['width']/2, bb['y']+bb['height']/2); a.wait_for_timeout(500)
    mclick('.em.R')
    pt = a.evaluate("(() => { const p=document.querySelector('.leaflet-popup'); return p ? [p.innerText.replace(/\\n/g,' '), !!document.getElementById('btnPopRemove'), document.getElementById('btnPopRemove') && document.getElementById('btnPopRemove').className] : null; })()")
    ok('v0.31: a click on a relay engine opens the popup with the number, the PDP and the Remove button', pt is not None and pt[0].startswith('Relay 1 · PDP ') and 'Remove relay engine' in pt[0] and pt[1] and pt[2] == 'btn small', pt)
    a.click('#btnPopRemove'); a.wait_for_timeout(500)
    ok('v0.31: the popup button removes that engine, closes the popup, and the layout is by hand', json.loads(a.evaluate(RLY31))[4] == i1 - 1 and a.locator('.leaflet-popup').count() == 0 and a.evaluate(AUTO31) is False and a.evaluate(UDT) == 'Relay engine removed.')
    a.click('.ud button'); a.wait_for_timeout(400); a.click('#btnAuto') if a.locator('#btnAuto').count() else None; a.wait_for_timeout(300)
    # a drag still works and opens no popup
    bb = a.locator('.em.R').first.bounding_box(); x0, y0 = bb['x']+bb['width']/2, bb['y']+bb['height']/2
    r0 = a.evaluate("JSON.stringify(window.__relay.state.results[1500].relays)")
    a.mouse.move(x0, y0); a.mouse.down(); a.mouse.move(x0+40, y0+30, steps=8); a.mouse.up(); a.wait_for_timeout(700)
    ok('v0.31: a drag moves a relay engine and opens no popup', a.evaluate("JSON.stringify(window.__relay.state.results[1500].relays)") != r0 and a.locator('.leaflet-popup').count() == 0 and a.evaluate(AUTO31) is False and a.evaluate(UDT) == 'Engine moved.', (r0, a.evaluate("JSON.stringify(window.__relay.state.results[1500].relays)")))
    a.click('#btnAuto'); a.wait_for_timeout(300)
    # no room: every sample is a relay
    a.evaluate("(() => { const s=window.__relay.state, n=s.profile.n, m=[]; for (let i=1;i<n-1;i++) m.push(i); s.manual[1500]=m; })()")
    pclick(a); a.select_option('#pumpAll', '1500'); a.wait_for_timeout(300); a.click('#btnPumpsClear'); a.click('#btnPumpsClose'); a.wait_for_timeout(200)
    nb = a.evaluate(RLY31); a.click('#btnAddRelay'); a.wait_for_timeout(300)
    ok('v0.31: with no free sample, Add does nothing and the status says so in red', a.evaluate(RLY31) == nb and a.inner_text('#status') == 'No room for one more relay engine.' and a.get_attribute('#status', 'class') == 'err', a.inner_text('#status'))
    a.click('#btnAuto'); a.wait_for_timeout(300)
    # the card
    a.click('#btnCard'); a.wait_for_timeout(600)
    mclick('.em.R')
    ok('v0.31: the card preview has no Add or Remove button and a click on a relay opens no popup', a.locator('#btnAddRelay, .rmRelay').count() == 0 and a.locator('.leaflet-popup').count() == 0 and a.locator('#btnPopRemove').count() == 0, a.locator('.leaflet-popup').count())
    a.click('#btnBack'); a.wait_for_timeout(400)
    ok('v0.31: back in the planner the Add button shows again', a.locator('#btnAddRelay').count() == 1 and a.locator('.rmRelay').count() == i1)
    # the two warning texts
    a.click('.rmRelay >> nth=0'); a.click('.rmRelay >> nth=0'); a.wait_for_timeout(400)
    wn = [w for w in a.evaluate(WARN31)]
    ok('v0.31: a hand layout over the limit says to move, add or reset', 'This layout needs more than 200 PSI. Move a relay engine, select Add relay engine, or select Reset to automatic.' in wn, wn)
    a.click('#btnAuto'); a.wait_for_timeout(300)
    # pump data: the page adds relay engines by itself. 1,500 GPM with a 1,500 GPM pump at PDP 190 is over (net 170 PSI).
    a.click('#flowTable tr[data-q="1500"]'); a.wait_for_timeout(200)
    pdp0 = a.evaluate("JSON.stringify(window.__relay.state.results[1500].segs.map(g => g.pdp))")
    pump31(a, all=1500); n3 = json.loads(a.evaluate(RLY31)); ft = a.evaluate(FT31)
    ok('v0.31: pumps 1,500 and a 1,500 GPM flow that needed PDP 190: the page adds a relay engine itself and the flow shows Pumps OK', min(json.loads(pdp0)) > 185 and n3[4] == n0[4] + 1 and 'Pumps OK' in ft['1500'] and 'Over pump capacity' not in ft['1500'] and a.evaluate(AUTO31) is True and max(json.loads(a.evaluate("JSON.stringify(window.__relay.state.results[1500].segs.map(g => g.pdp))"))) <= 185, (pdp0, n0, n3, ft['1500']))
    ok('v0.31: the flows that did not need it keep their counts', [x for j, x in enumerate(n3) if j != 4] == [x for j, x in enumerate(n0) if j != 4] or all(n3[j] >= n0[j] for j in range(6)), (n0, n3))
    pump31(a, all=1250); ft = a.evaluate(FT31); wn = a.evaluate(WARN31)
    ok('v0.31: pumps 1,250 and 1,500 GPM: the row shows Over pump capacity and the warning ends with the sentence that more relays do not help', 'Over pump capacity' in ft['1500'] and any(w.endswith('The flow is above the pump rating. More relay engines do not help.') for w in wn), (ft['1500'], wn))
    pump31(a, all=1500); a.click('.rmRelay >> nth=0'); a.wait_for_timeout(400); ft = a.evaluate(FT31); wn = a.evaluate(WARN31)
    ok('v0.31: a hand layout with a PDP above the pump limit shows Over pump capacity and no sentence about the pump rating', 'Over pump capacity' in ft['1500'] and any(w.startswith('Over pump capacity at this PDP.') for w in wn) and not any('above the pump rating' in w for w in wn), (ft['1500'], wn))
    a.click('#btnAuto'); a.wait_for_timeout(300)
    pclick(a) if a.get_attribute('#btnPumps', 'aria-expanded') != 'true' else None
    a.click('#btnPumpsClear'); a.click('#btnPumpsClose'); a.wait_for_timeout(400)
    ok('v0.31: removing the pump data gives the first counts again', json.loads(a.evaluate(RLY31)) == n0 and a.evaluate(AUTO31) is True, (n0, a.evaluate(RLY31)))
    a.close()
    # the two over-limit warning texts. A very steep stand-in ground makes 2,000 GPM impossible at 150 PSI.
    ZMUL = 400
    a = fresh(); a.goto(test_html.resolve().as_uri()); a.wait_for_timeout(600)
    open29(a, plan29('P31 steep', [(0, 0), (0, 700), (0, 1400)], settings={'cap':150,'hosePerEngine':3000})); a.click('#flowTable tr[data-q="2000"]'); a.wait_for_timeout(300)
    ok('v0.31: an automatic layout with no solution says the page found none and what to do', 'The page found no layout for this flow at 150 PSI. Lower the flow, or raise the maximum PDP in step 2.' in a.evaluate(WARN31) and a.evaluate(AUTO31) is True, a.evaluate(WARN31))
    a.click('#flowTable tr[data-q="1500"]'); a.wait_for_timeout(200)
    for _ in range(60):
        if a.locator('.rmRelay').count() == 0 or any(w.startswith('This layout needs more than') for w in a.evaluate(WARN31)): break
        a.click('.rmRelay >> nth=0'); a.wait_for_timeout(120)
    wn = a.evaluate(WARN31)
    ok('v0.31: a hand layout over the limit says to move, add or reset', 'This layout needs more than 150 PSI. Move a relay engine, select Add relay engine, or select Reset to automatic.' in wn, wn)
    a.close(); ZMUL = 1
    # ---- v0.31 polish: pump text in the card footer, caution on the Not practical block, phone card bar, caution summary button ----
    ePo = len(errors)
    ZMUL = 1; ELEV = ''
    FOOT = "document.querySelector('#cardBody .foot').innerText"
    FOOT_NO = 'Settings: 5" LDH, maximum PDP 200 PSI, intake 20 PSI, slack 10%, 3,000 ft of hose on each engine. Each PDP is a minimum. This card does not show the flow the water source can give. Planning aid only. The pump operator sets pressures from the gauges on scene.'
    TAIL = ' This card does not show the flow the water source can give. Planning aid only. The pump operator sets pressures from the gauges on scene.'
    NP31 = "[...document.querySelectorAll('#cardBody .blk')].map(b => [b.querySelector('.fl b').textContent, !!b.querySelector('.np'), b.querySelector('.cw') ? b.querySelector('.cw').innerText : null])"
    CS31 = "(() => { const b=document.getElementById('btnCautions'); return b ? b.textContent : null; })()"
    def card31(q): q.click('#btnCard'); q.wait_for_timeout(600)
    def back31(q): q.click('#btnBack'); q.wait_for_timeout(300)
    f = fresh(); f.goto(test_html.resolve().as_uri()); f.wait_for_timeout(700)
    open29(f, plan29('P31 foot', R4, **B31))
    card31(f); t_no = f.evaluate(FOOT); back31(f)
    ok('v0.31: footer with no pump data is the same as before', t_no == FOOT_NO, t_no)
    pump31(f, all=1500); f.click('#btnPumpsClose'); card31(f); t_all = f.evaluate(FOOT); back31(f)
    ok('v0.31: footer with pump all 1,500 names the capacity and says a higher PDP lowers it', t_all == 'Settings: 5" LDH, maximum PDP 200 PSI, intake 20 PSI, slack 10%, 3,000 ft of hose on each engine, pump capacity: all engines 1,500 GPM. Each PDP is a minimum. A higher PDP lowers the pump capacity.' + TAIL, t_all)
    pump31(f, all=1500, s=2000); f.click('#btnPumpsClose'); card31(f); t_s = f.evaluate(FOOT); back31(f)
    ok('v0.31: footer with all 1,500 and source 2,000 adds the source value only', 'pump capacity: all engines 1,500 GPM, source 2,000 GPM. Each PDP is a minimum. A higher PDP lowers the pump capacity.' in t_s and 'relays ' not in t_s and 'attack ' not in t_s, t_s)
    pump31(f, all=1500, s=1500, r=1250, a=1750); f.click('#btnPumpsClose'); card31(f); t_m = f.evaluate(FOOT); back31(f)
    ok('v0.31: footer lists relays and attack when they differ, and leaves out the source when it equals all', 'pump capacity: all engines 1,500 GPM, relays 1,250 GPM, attack 1,750 GPM. Each PDP' in t_m and 'source' not in t_m.split('pump capacity')[1].split('Each PDP')[0], t_m)
    pump31(f); f.click('#btnPumpsClose'); card31(f); t_z = f.evaluate(FOOT); back31(f)
    ok('v0.31: footer goes back to the plain text when the pump data is removed', t_z == FOOT_NO, t_z)
    f.close()
    # Not practical block: a long route where 2,000 GPM needs more than 5 relay engines
    R6 = [(0, 0), (800, 0), (1600, 0), (2400, 0), (3200, 0), (4000, 0)]
    f = fresh(); f.goto(test_html.resolve().as_uri()); f.wait_for_timeout(700)
    open29(f, plan29('P31 np', R6, **B31)); card31(f); n_no = f.evaluate(NP31); back31(f)
    ok('v0.31: Not practical block with no caution prints no caution line', n_no[2][0] == '2,000' and n_no[2][1] is True and n_no[2][2] is None, n_no)
    pump31(f, all=1500); f.click('#btnPumpsClose'); card31(f); n_p = f.evaluate(NP31); back31(f)
    ok('v0.31: Not practical block prints the pump caution that ends with More relay engines do not help.', n_p[2][1] is True and n_p[2][2] is not None and n_p[2][2].startswith('Caution. ') and n_p[2][2].endswith('More relay engines do not help.'), n_p)
    ok('v0.31: only the Not practical block gets the caution here', n_p[0][2] is None and n_p[1][2] is None, n_p)
    f.close()
    # the caution summary button (planner)
    f = fresh(); f.set_viewport_size({'width':1280,'height':600}); f.goto(test_html.resolve().as_uri()); f.wait_for_timeout(700)
    open29(f, plan29('P31 cs', R21, **B21)); f.click('#flowTable tr[data-q="1500"]'); f.wait_for_timeout(300)
    ok('v0.31: with no caution there is no caution button', f.locator('#btnCautions').count() == 0 and f.evaluate("document.querySelectorAll('#results .warn').length") == 0, f.evaluate(CS31))
    f.click('#btnAddRelay'); f.wait_for_timeout(500)
    ok('v0.31: after one hand change the button says 1 caution for 1,500 GPM', f.evaluate(CS31) == '1 caution for 1,500 GPM. Show them ↓' and f.evaluate("document.querySelectorAll('#results .warn').length") == 1, f.evaluate(CS31))
    pump31(f, all=1250); f.click('#btnPumpsClose'); f.wait_for_timeout(300)
    cs2 = f.evaluate(CS31); nw2 = f.evaluate("document.querySelectorAll('#results .warn').length")
    ok('v0.31: two or more cautions give a plural count that equals the number of caution boxes', cs2 is not None and re.match(r'^([2-9]) cautions for 1,500 GPM\. Show them ↓$', cs2) is not None and int(cs2[0]) == nw2, (cs2, nw2))
    f.evaluate("document.getElementById('side').scrollTop = 0"); f.wait_for_timeout(200)
    w0 = f.evaluate("(() => { const s=document.getElementById('side').getBoundingClientRect(), w=document.querySelector('#results .warn').getBoundingClientRect(); return w.top >= s.top && w.bottom <= s.bottom; })()")
    f.evaluate("document.getElementById('btnCautions').click()"); f.wait_for_timeout(1200)
    w1 = f.evaluate("(() => { const sd=document.getElementById('side'), s=sd.getBoundingClientRect(), w=document.querySelector('#results .warn').getBoundingClientRect(); return [w.top >= s.top && w.bottom <= s.bottom, sd.scrollTop]; })()")
    ok('v0.31: a click on the caution button brings the first warning box into the visible part of the side bar (it was out of view before)', w0 is False and w1[0] is True and w1[1] > 0, (w0, w1))
    f.close()
    # screenshots: the planner with cautions (1280x800) and the phone card
    f = fresh(); f.set_viewport_size({'width':1280,'height':800}); f.goto(test_html.resolve().as_uri()); f.wait_for_timeout(700)
    open29(f, plan29('P31 shot', R21, **B21)); f.click('#flowTable tr[data-q="1500"]'); f.wait_for_timeout(300)
    f.click('#btnAddRelay'); f.wait_for_timeout(500); pump31(f, all=1250); f.click('#btnPumpsClose'); f.wait_for_timeout(300)
    f.evaluate("(() => { const sd=document.getElementById('side'), t=document.getElementById('flowTable'); sd.scrollTop = t.getBoundingClientRect().top - sd.getBoundingClientRect().top + sd.scrollTop - 12; })()"); f.wait_for_timeout(300)
    f.screenshot(path='out/v0.31-polish-built-cautions.png')
    card31(f)
    bar = f.evaluate("document.getElementById('cardBar').getBoundingClientRect().height")
    ok('v0.31: at 1280 px the card bar is still one line', bar < 60, bar)
    f.close()
    ph = b.new_context(viewport={'width':375,'height':812}, has_touch=True, is_mobile=True); pp = ph.new_page(); pp.add_init_script(SEEN)
    pp.on('console', lambda m: errors.append(m.text) if m.type=='error' else None); pp.on('pageerror', lambda e: errors.append('PAGEERROR '+str(e))); pp.route('**/*', handle); pp.goto(test_html.resolve().as_uri()); pp.wait_for_timeout(700)
    open29(pp, plan29('P31 phone card', R4, **B31)); pp.evaluate("document.getElementById('btnCard').click()"); pp.wait_for_timeout(700); pp.evaluate("window.scrollTo(0, 0)"); pp.wait_for_timeout(200)
    pb = pp.evaluate("(() => { const r = id => document.getElementById(id).getBoundingClientRect(), p = r('btnPrint'), k = r('btnBack'), bar = r('cardBar'), t = document.querySelector('#cardBar > b').getBoundingClientRect(); return {print:[p.left, p.right], back:[k.left, k.right], bar:[bar.top, bar.bottom, bar.height], head:r('cardHead').top, title:[t.left, t.right], vw:innerWidth, sx:document.documentElement.scrollWidth}; })()")
    pb = pp.evaluate("(() => { const r = id => document.getElementById(id).getBoundingClientRect(), p = r('btnPrint'), k = r('btnBack'), a = document.getElementById('app'); return {print:[p.left, p.right], back:[k.left, k.right], barBottom:r('cardBar').bottom, head:r('cardHead').top, iw:innerWidth, sw:document.documentElement.scrollWidth, app:[a.scrollWidth, a.clientWidth]}; })()")
    ok('v0.31: mobile 375 px: the document stays 375 px wide, Print and Back are inside 0..375', pb['iw'] == 375 and pb['sw'] == 375 and 0 <= pb['print'][0] and pb['print'][1] <= 375 and 0 <= pb['back'][0] and pb['back'][1] <= 375, pb)
    ok('v0.31: mobile 375 px: the card starts at or below the bar, and #app scrolls sideways', pb['head'] >= pb['barBottom'] - 0.5 and pb['app'][0] > pb['app'][1], pb)
    pp.screenshot(path='out/v0.31-polish-built-phone-card.png')
    ph.close()
    pr = fresh(); pr.set_viewport_size({'width':816,'height':900}); pr.goto(test_html.resolve().as_uri()); pr.wait_for_timeout(500)
    pr.evaluate("document.body.classList.add('card')"); pr.emulate_media(media='print')
    ok('v0.31: with print media at 816 px wide the card area has margin-top 0', pr.evaluate("[matchMedia('(max-width:900px)').matches, getComputedStyle(document.getElementById('right')).marginTop]") == [True, '0px'], pr.evaluate("getComputedStyle(document.getElementById('right')).marginTop"))
    pr.close()
    ok('no page errors in the v0.31 polish checks', not [e for e in errors[ePo:] if 'Failed to load resource' not in e], errors[ePo:][:3])
    ok('no page errors in the v0.31 add and remove checks', not [e for e in errors[eAR:] if 'Failed to load resource' not in e], errors[eAR:][:3])
    ok('no page errors in the v0.31 phase', not [e for e in errors[e31:] if 'Failed to load resource' not in e], errors[e31:][:3])
    ok('no page errors in the v0.30 phase', not [e for e in errors[e30:] if 'Failed to load resource' not in e], errors[e30:][:3])

    # ---- v0.31 fork checks: the layout changes of the port in a page with no district row ----
    g = fresh(); g.goto(test_html.resolve().as_uri()); g.wait_for_timeout(600)
    st31 = g.evaluate("(() => { const s=document.getElementById('status').getBoundingClientRect(), b=document.querySelector('.brand').getBoundingClientRect(), l=document.querySelector('#side .su').getBoundingClientRect(); return {inSec:!!document.getElementById('status').closest('.sec'), below:s.top >= b.bottom - 1, above:s.bottom <= l.top + 1, text:document.getElementById('status').textContent, col:getComputedStyle(document.querySelector('#side .su')).gridTemplateColumns, mt:getComputedStyle(document.getElementById('btnPumps')).marginTop}; })()")
    ok('v0.31: the status line is directly below the header and above the first setup row, and says Find the address in step 1.', not st31['inSec'] and st31['below'] and st31['above'] and st31['text'] == 'Find the address in step 1.', st31)
    ok('v0.31: the label column of a setup row is 104 px and the pump button has a 14 px margin above', st31['col'].split(' ')[1] == '104px' and st31['mt'] == '14px', (st31['col'], st31['mt']))
    g.click('#btnSettings'); g.wait_for_timeout(200)
    ok('v0.31: the Settings view has 20 rules (13 before, 6 for pump capacity, 1 for whole hose lengths) and does not show the status line', g.locator('#setView ul li').count() == 20 and not g.is_visible('#status') and 'Pump capacity: optional.' in g.inner_text('#setView ul'), g.locator('#setView ul li').count())
    to_plan(g)
    ok('v0.31: the list of updates and the pump panel say nothing about a district', 'district' not in g.text_content('#news').lower() and 'district' not in g.text_content('#pumpPanel').lower())
    ok('v0.31: the New Canaan list of updates ends at v0.29 and has no Westchester water mains section', 'water mains' not in g.text_content('#news').lower(), g.evaluate("[...document.querySelectorAll('#news h3 b')].map(x => x.textContent)"))
    g.close()
    # ---- v0.32: the warning that the page saves nothing online, and the leave guard ----
    e32 = len(errors)
    def fresh32(w=1440, h=900, touch=False, seen=True):
        q = b.new_context(viewport={'width':w,'height':h}, has_touch=touch, is_mobile=touch).new_page()
        if seen: q.add_init_script(SEEN.replace("localStorage.setItem('nc-relay-nocloud-off', '1'); ", ''))
        q.on('pageerror', lambda e: errors.append('PAGEERROR '+str(e))); q.route('**/*', handle); q.goto(test_html.resolve().as_uri()); q.wait_for_timeout(700); return q
    NC = "document.getElementById('nocloud').open"; NW = "document.getElementById('news').open"
    w32 = fresh32()
    ok('v0.32: the warning opens when the page opens, the focus is on I understand, and the list of updates is closed', w32.evaluate(NC) and w32.evaluate("document.activeElement.id")=='btnNoCloudOk' and not w32.evaluate(NW))
    t32 = w32.inner_text('#nocloud')
    ok('v0.32: the warning names the save steps and the cloud folder tip', all(x in t32 for x in ('Nothing is saved online', 'Save plan file', 'Open plan file', 'Print card', 'Recommended:', 'OneDrive', 'I understand, never show this warning again')), t32[:120])
    w32.screenshot(path='out/v32-no-cloud-warning-built.png')
    w32.emulate_media(media='print'); ok('v0.32: the warning does not print', w32.evaluate("getComputedStyle(document.getElementById('nocloud')).display")=='none'); w32.emulate_media(media='screen')
    w32.click('#btnNoCloudOk'); w32.wait_for_timeout(200); c32 = (w32.evaluate(NC), w32.evaluate("localStorage.getItem('nc-relay-nocloud-off')"))
    w32.reload(); w32.wait_for_timeout(700)
    ok('v0.32: I understand closes the warning, keeps no mark, and the warning opens again after a reload', c32==(False, None) and w32.evaluate(NC), c32)
    w32.click('#btnNoCloudOff'); w32.wait_for_timeout(200); c32 = (w32.evaluate(NC), w32.evaluate("localStorage.getItem('nc-relay-nocloud-off')"))
    w32.reload(); w32.wait_for_timeout(700)
    ok('v0.32: never show closes the warning, keeps one mark, and the warning does not open after a reload', c32==(False, '1') and not w32.evaluate(NC), c32)
    w32.close()
    u32 = fresh32(seen=False); o32 = (u32.evaluate(NC), u32.evaluate(NW)); u32.click('#btnNoCloudOk'); u32.wait_for_timeout(200)
    ok('v0.32: with a new version the list of updates opens only after the warning closes', o32==(True, False) and u32.evaluate(NW), o32)
    u32.keyboard.press('Escape'); u32.wait_for_timeout(200)
    BU = "(() => { const e = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented; })()"
    g32 = [u32.evaluate(BU)]
    u32.evaluate("window.__relay.state.points.push([41.27,-73.78],[41.271,-73.78])"); g32.append(u32.evaluate(BU))
    with u32.expect_download(): u32.evaluate("document.getElementById('btnSave').onclick()")
    g32.append(u32.evaluate(BU)); u32.evaluate("window.__relay.state.name = 'Changed'"); g32.append(u32.evaluate(BU))
    ok('v0.32: the leave guard is off with no route, on with a route, off after Save plan file, and on again after a change', g32==[False, True, False, True], g32)
    u32.close()
    m32 = fresh32(390, 700, True)
    g32 = m32.evaluate("(() => { const d=document.getElementById('nocloud').getBoundingClientRect(); return [...document.querySelectorAll('#nocloud .ft .btn')].map(x => { const r=x.getBoundingClientRect(); return r.left>=d.left && r.right<=d.right && r.bottom<=innerHeight && r.height>=44; }).concat([d.left>=0 && d.right<=innerWidth]); })()")
    ok('v0.32: on a phone the warning fits the screen and both buttons are in view and 44 px or taller', g32==[True]*3, g32)
    m32.screenshot(path='out/v32-no-cloud-warning-built-phone.png'); m32.close()
    ok('no page errors in the v0.32 checks', not [e for e in errors[e32:] if 'Failed to load resource' not in e], errors[e32:][:3])
    # ---- v0.33: the QR code on the card, and a card code that opens a plan ----
    e33 = len(errors)
    LINK33 = 'https://vergo402.github.io/new-canaan-relay-preplan/#p='
    def fresh33(h=''):
        q = b.new_context(viewport={'width':1440,'height':900}).new_page(); q.add_init_script(SEEN)
        q.on('pageerror', lambda e: errors.append('PAGEERROR '+str(e))); q.route('**/*', handle); q.goto(test_html.resolve().as_uri()+h); q.wait_for_timeout(900); return q
    R33 = [(0, 0), (800, 120), (1600, -90), (2400, 200)]
    q33 = fresh33(); open29(q33, plan29('QR site', R33, manual={'500': [900]}, pumps={'all': 1500})); q33.click('#btnCard'); q33.wait_for_timeout(600)
    g33 = q33.evaluate("""(() => { const sv=document.querySelector('#cardBody .qr svg'), r=sv.getBoundingClientRect(), n=document.querySelector('#cardBody .notes').getBoundingClientRect(), f=document.querySelector('#cardBody .foot').getBoundingClientRect(), cap=document.querySelector('#cardBody .qr span');
      return {n:document.querySelectorAll('#cardBody .qr svg').length, w:r.width, h:r.height, cap:cap.textContent, capColor:getComputedStyle(cap).color, fills:[...sv.querySelectorAll('[fill]')].map(e=>e.getAttribute('fill')).join(),
        right:r.left>=n.right && r.left>=f.right, below:f.top>=n.bottom, capAlign:getComputedStyle(cap).textAlign}; })()""")
    ok('v0.33: the card has one QR code, 1.1 in square, black on white, right of the Notes box and the footer', g33['n']==1 and abs(g33['w']-105.6)<1 and abs(g33['h']-105.6)<1 and g33['fills']=='#fff,#000' and g33['right'] and g33['below'], g33)
    c34 = q33.evaluate("(() => { const f = s => { const e = document.querySelector('#cardBody ' + s), c = getComputedStyle(e); return [c.outlineColor, c.backgroundColor]; }; return {src:f('.e.src'), rel:f('.e.rel'), a:f('.e.a')}; })()")
    l36 = q33.evaluate("(() => { const q = s => document.querySelector('#cardBody ' + s), e = [...document.querySelectorAll('#cardBody .blk .g')].find(g => g.querySelectorAll('.e').length > 1).querySelectorAll('.e'), a = e[0].getBoundingClientRect(), b = e[1].getBoundingClientRect(); return [getComputedStyle(q('.g')).paddingTop, getComputedStyle(q('.g')).paddingBottom, getComputedStyle(q('.s')).marginTop, getComputedStyle(q('.e')).borderTopWidth, Math.round(b.left - a.right)]; })()")
    ok('v0.36: the card diagram has the v0.33 spacing, and each colour box is only as wide as its text', l36[:4] == ['7px', '8px', '6px', '0px'] and l36[4] >= 8, l36)
    ok('v0.34: the card engine boxes take the map colours (source blue, relay amber, attack red)', c34['src'][0]=='rgb(31, 95, 168)' and c34['rel'][0]=='rgb(201, 122, 0)' and c34['a'][0]=='rgb(179, 38, 30)', c34)
    ok('v0.34: each card engine box has a tint, not a clear background', all(c34[k][1]!='rgba(0, 0, 0, 0)' for k in c34), c34)
    ok('v0.33: the QR caption reads "Scan to open this pre-plan", centred, black', g33['cap']=='Scan to open this pre-plan' and g33['capAlign']=='center' and g33['capColor']=='rgb(0, 0, 0)', g33)
    PD33 = "(() => { const st=window.__relay.state; return {name:st.name,sourceType:st.sourceType,sourceHydrant:st.sourceHydrant,points:st.points,flow:st.flow,settings:st.settings,manual:st.manual,pumps:st.pumps,addr:window.__relay.found()}; })()"
    same33 = q33.evaluate("""(() => { const st=window.__relay.state; const d=""" + PD33 + """;
      const link='""" + LINK33 + """'+RelayCore.planToLink(d), q=qrcode(0,'M'); q.addData(link); q.make(); let p=''; const n=q.getModuleCount();
      for (let r=0;r<n;r++) for (let c=0;c<n;c++) if (q.isDark(r,c)) p+='M'+(c+4)+' '+(r+4)+'h1v1h-1z';
      return [document.querySelector('#cardBody .qr path').getAttribute('d')===p, document.querySelector('#cardBody .qr svg').getAttribute('viewBox')==='0 0 '+(n+8)+' '+(n+8), link.length, link.indexOf('Gate')]; })()""")
    ok('v0.33: the QR code holds the New Canaan web address and the plan with no notes', same33[0] and same33[1] and same33[2] < 660 and same33[3] < 0, same33)
    q33.screenshot(path='out/v33_card_qr.png', full_page=True)
    q33.click('#btnBack'); q33.wait_for_timeout(300)
    open29(q33, plan29('QR plain', [(0, 900), (800, 900), (1600, 900)])); q33.click('#btnCard'); q33.wait_for_timeout(600)  # a usual card: it must print on one page with the QR row
    q33.emulate_media(media='print'); q33.pdf(path='out/card_qr.pdf', format='Letter', print_background=True, prefer_css_page_size=True); q33.emulate_media(media='screen')
    n33p = len(re.findall(rb'/Type\s*/Page(?![a-zA-Z])', pathlib.Path('out/card_qr.pdf').read_bytes()))
    ok('v0.33: a usual card with the QR row prints on one page', n33p == 1, n33p)
    q33.click('#btnBack'); q33.wait_for_timeout(300)
    open29(q33, plan29('QR site', R33, manual={'500': [900]}, pumps={'all': 1500}))
    lk33 = q33.evaluate("RelayCore.planToLink(" + PD33 + ")")
    SN33 = "(() => { const s=window.__relay.state; return {name:s.name, notes:s.notes, pts:s.points.map(p=>[Math.round(p.lat*1e6),Math.round(p.lng*1e6)]), set:s.settings, manual:s.manual, pumps:s.pumps, flow:s.flow, hyd:s.sourceHydrant, st:s.sourceType, hash:location.hash, status:document.getElementById('status').textContent, cls:document.getElementById('status').className}; })()"
    a33 = q33.evaluate(SN33); q33.close()
    BU33 = "(() => { const e = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented; })()"
    o33 = fresh33('#p=' + lk33); o33.wait_for_selector('#flowTable', timeout=8000); o33.wait_for_timeout(500); c33 = o33.evaluate(SN33)
    ok('v0.33: a page opened with #p= and the link text has the same name, route, settings, relay positions, and pumps, and the hash is gone', {k: v for k, v in c33.items() if k not in ('notes', 'hash', 'status', 'cls')} == {k: v for k, v in a33.items() if k not in ('notes', 'hash', 'status', 'cls')} and c33['hash'] == '' and c33['notes'] == '' and len(c33['pts']) == 4, (a33, c33))
    ok('v0.33: after a card code the status says "Pre-plan opened from a card code." and the leave guard is off', c33['status'] == 'Pre-plan opened from a card code.' and o33.evaluate(BU33) is False, c33['status'])
    o33.evaluate("window.__relay.state.name = 'Changed'"); ok('v0.33: a change after a card code turns the leave guard on', o33.evaluate(BU33) is True); o33.close()
    x33 = fresh33('#p=1~zz'); d33 = x33.evaluate(SN33)
    ok('v0.33: a card code that is not valid gives an error status, the hash is gone, and no route loads', d33['status'] == 'This card code is not valid. Open the plan file.' and d33['cls'] == 'err' and d33['hash'] == '' and d33['pts'] == [], d33['status']); x33.close()
    m36 = fresh33(); CODE401 = m36.evaluate("RelayCore.planToLink({name:'x', sourceType:'Hydrant', sourceHydrant:null, flow:500, settings:{}, manual:{}, pumps:{}, addr:null, points:Array.from({length:401}, (_, i) => ({lat: 41.1 + i * 0.00001, lng: -73.79}))})"); m36.close()
    x36 = fresh33('#p=' + CODE401); d36 = x36.evaluate(SN33)
    ok('v0.36: a card code with 401 points gives the card code error and loads no route', d36['status'] == 'This card code is not valid. Open the plan file.' and d36['cls'] == 'err' and d36['hash'] == '' and d36['pts'] == [], d36['status']); x36.close()
    M33 = [(i * 300, (1500 if i % 2 else -1500)) for i in range(130)]
    y33 = fresh33(); open29(y33, plan29('Many points', M33)); y33.click('#btnCard'); y33.wait_for_timeout(600)
    n33 = y33.evaluate("(() => { const q=document.querySelector('#cardBody .qr'); return {svg:document.querySelectorAll('#cardBody svg').length, text:q.innerText, color:getComputedStyle(q.querySelector('.nq')).color, notes:!!document.querySelector('#cardBody .notes')}; })()")
    ok('v0.33: a route with too many points prints "No code." and no QR', n33['svg'] == 0 and n33['text'] == 'No code. This route has too many points. Open the plan file.' and n33['color'] == 'rgb(0, 0, 0)' and n33['notes'], n33)
    y33.close()
    # ---- v0.35: the old result hides in drawing mode, the card preview locks the route, a late address reply does not win ----
    e35 = len(errors)
    q35 = fresh33(); open29(q35, plan29('Stale test', [(0, 0), (800, 120), (1600, -90)]))
    open_sec(q35, 'route'); q35.click('#btnDraw'); q35.wait_for_timeout(300)
    xy = q35.evaluate("(() => { const m=window.__relay.map, r=m.getContainer().getBoundingClientRect(), c=m.latLngToContainerPoint(m.getCenter()); return [r.x + c.x + 120, r.y + c.y]; })()"); q35.mouse.click(xy[0], xy[1]); q35.wait_for_timeout(300)
    s35 = q35.evaluate("({txt:(document.getElementById('staleBox')||{}).textContent, card:document.getElementById('btnCard').disabled, tbl:document.querySelectorAll('#results table').length, n:window.__relay.state.points.length})")
    ok('v0.35: adding a point in drawing mode hides the old result, with the new text and Make card off', s35['txt'] == 'The route changed. Select Finish to calculate it.' and s35['card'] and s35['tbl'] == 0 and s35['n'] == 4, s35)
    q35.click('#btnFinish'); q35.wait_for_selector('#flowTable', timeout=8000)
    ok('v0.35: Finish gives a result again', q35.evaluate("!document.getElementById('btnCard').disabled && !document.getElementById('staleBox')"))
    q35.click('#btnCard'); q35.wait_for_timeout(600); n35 = q35.evaluate("window.__relay.state.points.length")
    # a point on the route line that is as far as possible from every engine marker
    xy35 = q35.evaluate("""(() => { const m=window.__relay.map, r=m.getContainer().getBoundingClientRect(),
        p=window.__relay.state.points.map(v => { const c=m.latLngToContainerPoint(v); return [r.x + c.x, r.y + c.y]; }),
        k=[...document.querySelectorAll('.em')].map(e => { const b=e.parentElement.getBoundingClientRect(); return [b.x + b.width/2, b.y + b.height/2]; });
        let best=[0, 0, -1];
        for (let i=1; i<p.length; i++) for (let n=1; n<50; n++) { const x=p[i-1][0] + (p[i][0]-p[i-1][0])*n/50, y=p[i-1][1] + (p[i][1]-p[i-1][1])*n/50, d=Math.min(...k.map(c => Math.hypot(x-c[0], y-c[1])));
          if (x > r.left && x < r.right && y > r.top && y < r.bottom && d > best[2]) best=[x, y, d]; }
        return best.slice(0, 2); })()""")
    q35.mouse.move(5, 5); q35.wait_for_timeout(100); q35.mouse.move(*xy35); q35.wait_for_timeout(100)
    hit35 = q35.evaluate("([x, y]) => { const e=document.elementFromPoint(x, y); return [e.tagName, e.classList.contains('leaflet-interactive')]; }", xy35)
    q35.mouse.click(xy35[0], xy35[1]); q35.wait_for_timeout(900)
    ok('v0.35: a click on the route in the card preview leaves the point count unchanged', q35.evaluate("window.__relay.state.points.length") == n35 and hit35 == ['CANVAS', True], (n35, hit35))
    def cur36():  # move the real mouse onto the route line, then read the element under it
        x, y = q35.evaluate("(() => { const m=window.__relay.map, r=m.getContainer().getBoundingClientRect(), p=window.__relay.state.points, a=m.latLngToContainerPoint(p[0]), b=m.latLngToContainerPoint(p[1]); return [r.x + a.x + (b.x-a.x)*0.25, r.y + a.y + (b.y-a.y)*0.25]; })()"); q35.mouse.move(5, 5); q35.wait_for_timeout(100); q35.mouse.move(x, y); q35.wait_for_timeout(100)
        return q35.evaluate("([x, y]) => { const e=document.elementFromPoint(x, y); return [e.tagName, e.classList.contains('leaflet-interactive'), getComputedStyle(e).cursor]; }", [x, y])
    q35.click('#btnBack'); q35.wait_for_timeout(300); open29(q35, plan29('Cursor site', [(0, 900), (800, 900)]))
    c = cur36()
    ok('v0.36: in the planner the mouse on the route line shows the pointer', c == ['CANVAS', True, 'pointer'], c)
    q35.click('#btnCard'); q35.wait_for_timeout(600); c = cur36()
    ok('v0.36: in the card preview the mouse on the route line shows the default cursor', c == ['CANVAS', True, 'default'], c)
    # ---- v0.36: the hydrants draw above the lines and below the engine markers ----
    q35.click('#btnBack'); q35.wait_for_timeout(300); open29(q35, plan29('Hydrant site', [(0, -900), (0, -300)])); q35.wait_for_timeout(400)
    h36 = q35.evaluate("""([lat, lng]) => { const m=window.__relay.map, z=n => +getComputedStyle(m.getPane(n)).zIndex, hp=m.getPane('hydrants'), cv=hp.querySelector('canvas'),
        r=m.getContainer().getBoundingClientRect(), p=m.latLngToContainerPoint([lat, lng]), x=r.x + p.x, y=r.y + p.y, cr=cv.getBoundingClientRect(), k=cv.width / cr.width,
        px=cv.getContext('2d').getImageData(Math.round((x - cr.x) * k), Math.round((y - cr.y) * k), 1, 1).data, e=document.elementFromPoint(x, y);
        return {z: [z('overlayPane'), z('hydrants'), z('markerPane')], pe: getComputedStyle(hp).pointerEvents, alpha: px[3], under: [e.tagName, hp.contains(e)], xy: [x, y], n: window.__relay.state.points.length}; }""", [NC_W[1], NC_W[0]])
    ok('v0.36: the hydrant pane is above the line pane and below the engine marker pane', h36['z'][0] < h36['z'][1] < h36['z'][2], h36['z'])
    ok('v0.36: the hydrant canvas shows the hydrant where the route line crosses it', h36['alpha'] > 200, h36['alpha'])
    ok('v0.36: the hydrant pane takes no clicks; the line canvas is the item under the mouse at the hydrant', h36['pe'] == 'none' and h36['under'] == ['CANVAS', False], (h36['pe'], h36['under']))
    q35.mouse.click(*h36['xy']); q35.wait_for_timeout(900)
    ok('v0.36: a click on the route line at the hydrant still adds a point', q35.evaluate("window.__relay.state.points.length") == h36['n'] + 1, h36['n'])
    q35.evaluate("window.__relay.map.setView([%f, %f], 17, {animate: false})" % (LAT0, LNG0)); q35.wait_for_timeout(400)
    ok('v0.36: the dry hydrant marks are in the hydrant pane', q35.evaluate("[document.querySelectorAll('.leaflet-hydrants-pane .dry').length, document.querySelectorAll('.leaflet-marker-pane .dry').length]") == [1, 0])
    q35.close()
    # the first search reply is slow and the second is fast: the second wins
    r35 = fresh33(); open_sec(r35, 'addr'); HOLD = 'OLD SLOW'; held.clear()
    r35.fill('#geoText', '1 Old Slow Rd'); r35.press('#geoText', 'Enter'); r35.wait_for_timeout(300)
    HOLD = ''; r35.fill('#geoText', '100 Test Hill Rd'); r35.press('#geoText', 'Enter'); r35.wait_for_timeout(900)
    slow35 = held.pop()
    slow35.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps({'features': [{'attributes': {'ParcelPolygon.StreetAddr': '1 OLD SLOW RD'}, 'geometry': {'rings': [[[x + 0.01, y] for x, y in RING]]}}]})); r35.wait_for_timeout(900)
    n35a = r35.evaluate("window.__relay.state.name")
    ok('v0.35: a slow first address reply does not replace the second search', n35a == '100 Test Hill Rd, New Canaan' and 'Found: 100 Test Hill Rd' in r35.inner_text('#status'), (n35a, r35.inner_text('#status')))
    r35.close()
    # ---- v0.36: the report names the page that sent it. A stand-in answers for the helper. ----
    p36 = new_page(b, test_html); sent36 = []
    def helper36(route):
        sent36.append(route.request.post_data); route.fulfill(status=200, content_type='application/json', headers=CORS, body='{"ok":true,"number":1}')
    p36.route('https://script.google.com/**', helper36)
    p36.click('#btnSettings'); p36.fill('#repText', 'Test report.'); p36.click('#btnRepSend'); p36.wait_for_timeout(400)
    body36 = json.loads(sent36[-1]) if sent36 else {}
    ok('v0.36: the report names the page that sent it', body36.get('page') == 'Relay Pumping Pre-plan · New Canaan ' + str(body36.get('version')) and str(body36.get('version')).startswith('v'), body36.get('page'))
    p36.close()
    ok('no page errors in the v0.35 checks', not [e for e in errors[e35:] if 'Failed to load resource' not in e], errors[e35:][:3])
    ok('no page errors in the v0.33 checks', not [e for e in errors[e33:] if 'Failed to load resource' not in e], errors[e33:][:3])
    ok('no unmocked request', not bad, bad[:3])
    ok('no console error in any page', not errors, errors[:3])
    b.close()
print('\n%d FAIL' % len(fails) if fails else '\nALL PASS')
sys.exit(1 if fails else 0)

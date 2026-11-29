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

def open_sec(q, key):
    q.evaluate("k => { const s=document.querySelector('#side .sec[data-k=' + k + ']'); if (!s.querySelector('.bd').classList.contains('op')) s.firstElementChild.click(); }", key)
def clear(q):
    open_sec(q, 'route'); q.click('#btnClear'); q.click('#btnClearYes'); q.wait_for_timeout(300)
def status(q): return q.inner_text('#status')
def new_page(b, html):
    q = b.new_page(viewport={'width': 1440, 'height': 900})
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
    ok('exactly three setup rows: 1. ADDRESS, 2. LAY, 3. ROUTE', labels == ['1. ADDRESS', '2. LAY', '3. ROUTE'], labels)
    ok('header subtitle', pg.inner_text('.brand p') == 'New Canaan, CT · Pilot v0.30 · Planning aid only. Verify on site.', pg.inner_text('.brand p'))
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
    ok('storage keys start with nc-', keys == ['nc-relay-defaults-v1'], keys)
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
    ok('v0.29 H3: the Clear box says that the name and the notes go', 'The plan name and the notes go too.' in k.text_content('#clearBox'))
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
    fit3 = k.evaluate("[document.getElementById('map').getBoundingClientRect().height, document.getElementById('right').scrollHeight - 57.6, document.getElementById('cardBody').classList.contains('tight'), document.querySelector('#cardBody .notes').getBoundingClientRect().height]")
    print('CARD WITH CAUTIONS IN ALL THREE BLOCKS (extreme case, can need a second page):', fit3)
    ok('v0.29: a card that is too long with the map at 1.8 in gives the Notes box no minimum height', abs(fit3[0] - 172.8) < 1 and fit3[2] is True and fit3[3] < 35, fit3)
    k.screenshot(path=str(HERE / 'out' / 'v29-card-cautions.png'), full_page=True)
    man = k.evaluate('JSON.stringify(window.__relay.state.manual)'); d1 = k.evaluate(DRAG29); bx = k.locator('.em.R').first.bounding_box()
    k.mouse.move(bx['x'] + 10, bx['y'] + 10); k.mouse.down(); k.mouse.move(bx['x'] + 10, bx['y'] + 70, steps=6); k.mouse.up(); k.wait_for_timeout(400)
    ok('v0.29 M1: on the card preview no engine marker drags, and a drag on a relay changes nothing', len(d1) >= 3 and not any(d1) and k.evaluate('JSON.stringify(window.__relay.state.manual)') == man, d1)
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
    k.close()

    ok('no unmocked request', not bad, bad[:3])
    ok('no console error in any page', not errors, errors[:3])
    b.close()
print('\n%d FAIL' % len(fails) if fails else '\nALL PASS')
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""Write join-examples.html: before and after maps of the proposed road join, for chosen examples.
Usage: build_join_examples.py <results.json from the prototype run>"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LF = os.path.join(HERE, '..', 'node_modules', 'leaflet', 'dist')
res = {r['road']: r for r in json.load(open(sys.argv[1]))}
PICK = ([('GLEN DRIVE', 'Glen Drive: check only.'), ('DOWN RIVER ROAD', 'Down River Road: check only.')] if os.environ.get('CHECK') else []) + [  # road, title, what it shows
    ('HUSTED LANE', 'Husted Lane: the road line ends on Heritage Hill Road with no shared point (0 ft gap).'),
    ('DOGWOOD LANE', 'Dogwood Lane: the road line stops 18 ft short of Wahackme Road.'),
    ('SHADY LANE', 'Shady Lane: the road line stops 23 ft short of the next road.'),
    ('LOUISES LANE dry', 'Louises Lane, draft site: the lane stops 50 ft short of the cul-de-sac loop. Dry hydrant dh-7 is on the loop.'),
    ('SIWANOY LANE', 'Siwanoy Lane: an auto route works today, but the join changes it. Check that the new route is real.'),
]
ex = []
for road, title in PICK[:2] if os.environ.get('CHECK') else PICK:
    r = res[road]; r['title'] = title; ex.append(r)
issues = json.load(open(os.path.join(HERE, 'data', 'issues.geojson')))
off = [f for f in issues['features'] if f['properties']['kind'] == 'road_off']

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>New Canaan: proposed road join, 5 examples</title>
<style>/*LEAFLET_CSS*/</style><style>
body{margin:0;font:14px/1.45 -apple-system,Helvetica,Arial,sans-serif;color:#1c2126;background:#eef0f2}
.ex{background:#fff;margin:0 0 18px;padding:12px 14px 14px;border-bottom:1px solid #d9dee3}
.ex h2{font-size:16px;margin:0 0 2px}.ex .sub{margin:0 0 10px;color:#5d6670}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.side h3{font-size:13px;letter-spacing:.06em;text-transform:uppercase;margin:0 0 4px;color:#5d6670}
.m{height:430px;border:1px solid #c9ced3}
.st{margin-top:6px;padding:7px 10px;font-size:13px;border-radius:4px}
.bad{background:#fbeceb;color:#8a1c16}.good{background:#e8f5ec;color:#185c2c}.warn{background:#fff5e0;color:#6b4300}
.key{font-size:12px;color:#5d6670;padding:10px 14px;background:#fff;margin-bottom:18px;display:flex;gap:18px;flex-wrap:wrap}
.key i{display:inline-block;vertical-align:middle;margin-right:6px}
.pin{width:22px;height:22px;border-radius:50%;color:#fff;font:700 12px/22px sans-serif;text-align:center;border:2px solid #fff;box-sizing:content-box}
</style></head><body>
<div class="key"><span><i style="width:22px;height:5px;background:#e8590c"></i>Road line not joined today</span><span><i style="width:22px;height:5px;background:#7048e8"></i>Join the fix adds</span>
<span><i style="width:22px;height:6px;background:#ffd21f;outline:1.5px solid #1c2126"></i>Auto route</span><span><i class="pin" style="background:#1f5fa8;width:12px;height:12px;line-height:12px;font-size:9px">S</i>Water source</span><span><i class="pin" style="background:#b3261e;width:12px;height:12px;line-height:12px;font-size:9px">A</i>Address</span></div>
<div id="list"></div>
<script>/*LEAFLET_JS*/</script><script>
var EX = /*EX*/, OFF = /*OFF*/;
var T = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT';
var ExportLayer = L.TileLayer.extend({ getTileUrl: function (c) {
  var ts = this.getTileSize(), nw = L.point(c.x * ts.x, c.y * ts.y), se = nw.add(ts), crs = this._map.options.crs;
  var a = crs.project(this._map.unproject(nw, c.z)), b = crs.project(this._map.unproject(se, c.z));
  return this._url + '?bbox=' + [a.x, b.y, b.x, a.y].join(',') + '&bboxSR=3857&imageSR=3857&size=' + ts.x + ',' + ts.y + '&format=jpg&f=image'; } });
function pin(t, c) { return L.divIcon({ className: '', html: '<div class="pin" style="background:' + c + '">' + t + '</div>', iconSize: [26, 26], iconAnchor: [13, 13] }); }
function ft(n) { return Math.round(n).toLocaleString('en-US') + ' ft'; }
var WHY = { hydrant: 'No auto route: no hydrant joins this address by road in 1 mile.', far: 'No auto route: the nearest hydrant by road is more than 1 mile away.', road: 'No auto route: no road is near this address.' };
EX.forEach(function (e, n) {
  var src = e.src ? 'dry hydrant ' + e.src[2] : 'hydrant';
  var d = document.createElement('div'); d.className = 'ex';
  d.innerHTML = '<h2>' + (n + 1) + '. ' + e.addr.replace(/\b(\w)(\w*)/g, function (m, a, b) { return a + b.toLowerCase(); }) + ', New Canaan</h2><p class="sub">' + e.title + '</p>' +
    '<div class="pair"><div class="side"><h3>Now</h3><div class="m" id="b' + n + '"></div><div class="st"></div></div><div class="side"><h3>With the fix</h3><div class="m" id="a' + n + '"></div><div class="st"></div></div></div>';
  document.getElementById('list').appendChild(d);
  [['b', e.before, false], ['a', e.after, true]].forEach(function (s) {
    var el = document.getElementById(s[0] + n), map = L.map(el, { zoomControl: false, attributionControl: false }).setView([e.at.lat, e.at.lng], 16); // a view first: Leaflet draws lines only on a map with a view
    new ExportLayer(T + '/NewCanaanBasemapPlanimetric/MapServer/export', { tileSize: 512, maxZoom: 21 }).addTo(map);
    L.geoJSON({ type: 'FeatureCollection', features: OFF }, { style: { color: '#e8590c', weight: 6, opacity: s[2] ? 0.35 : 0.9 } }).addTo(map);
    if (s[2]) e.joins.forEach(function (j) { if (!j.skipped) L.polyline([[j.at[1], j.at[0]], [j.to[1], j.to[0]]], { color: '#7048e8', weight: 7 }).addTo(map); });
    var r = s[1], b = L.latLngBounds([[e.at.lat, e.at.lng]]), st = el.parentNode.querySelector('.st');
    if (r.ok) {
      var pts = r.points.map(function (p) { return [p.lat, p.lng]; });
      L.polyline(pts, { color: '#1c2126', weight: 8 }).addTo(map); L.polyline(pts, { color: '#ffd21f', weight: 5 }).addTo(map);
      L.marker(pts[0], { icon: pin('S', '#1f5fa8') }).addTo(map); pts.forEach(function (p) { b.extend(p); });
      st.className = 'st ' + (s[2] && e.before.ok ? 'warn' : 'good');
      st.textContent = 'Auto route: ' + (e.src ? 'dry hydrant ' : 'hydrant ') + r.hyd + ', ' + ft(r.ft) + ' by road, along ' + r.streets.slice(0, 3).map(function (x) { return x.replace(/\b(\w)(\w*)/g, function (m, a, c) { return a + c.toLowerCase(); }); }).join(', ') + '.';
    } else { st.className = 'st bad'; st.textContent = e.src && r.why === 'hydrant' ? 'No auto route: no road joins dry hydrant ' + e.src[2] + ' to this address in 1 mile.' : WHY[r.why] || 'No auto route.'; }
    [e.before, e.after].forEach(function (q) { if (q.ok) q.points.forEach(function (p) { b.extend([p.lat, p.lng]); }); }); // the same view on both sides
    if (e.src) { var dh = L.marker([e.src[1], e.src[0]], { icon: L.divIcon({ className: '', html: '<div style="width:12px;height:12px;background:#1f5fa8;border:2px solid #fff"></div>', iconSize: [16, 16] }) }).addTo(map); b.extend(dh.getLatLng()); }
    L.marker([e.at.lat, e.at.lng], { icon: pin('A', '#b3261e') }).addTo(map);
    map.fitBounds(b.pad(0.15), { maxZoom: 18 }); L.control.scale({ metric: false }).addTo(map);
  });
});
</script></body></html>"""
html = (PAGE.replace('/*LEAFLET_CSS*/', open(os.path.join(LF, 'leaflet.css')).read()).replace('/*LEAFLET_JS*/', open(os.path.join(LF, 'leaflet.js')).read())
        .replace('/*EX*/', json.dumps(ex)).replace('/*OFF*/', json.dumps(off)))
out = os.path.join(HERE, 'join-examples.html'); open(out, 'w').write(html); print('wrote', out, len(html), 'bytes')

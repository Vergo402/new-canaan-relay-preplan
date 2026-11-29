#!/usr/bin/env python3
"""Write proto/driveway-sheet.html: one aerial map for each test building of the driveway line prototype.
Red dashed = the straight line the page draws today. Yellow = the driveway line. Query: ?set=nc-long&from=0&n=12&cols=4&h=300"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__)); LF = os.path.join(HERE, '..', '..', 'node_modules', 'leaflet', 'dist')
sets = {}
for k in ('nc', 'nc-long', 'wc', 'wc-long'):
    p = os.path.join(HERE, 'driveway-line-%s.json' % k)
    if os.path.exists(p): sets[k] = sorted(json.load(open(p)), key=lambda r: -r['road_ft'])
PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><title>Driveway line test</title><style>/*CSS*/</style><style>
body{margin:0;padding:10px;font:13px -apple-system,Helvetica,Arial,sans-serif;background:#eef0f2;color:#1c2126}
#g{display:grid;gap:8px}.t{background:#fff;border:1px solid #c9ced3}.t b{display:block;padding:4px 7px;font-size:12px}.t b.bad{color:#8a1c16}
.key{padding:0 0 8px;display:flex;gap:18px}.key i{display:inline-block;vertical-align:middle;margin-right:6px;width:26px;height:5px}
.pin{width:18px;height:18px;border-radius:50%;background:#b3261e;color:#fff;font:700 11px/18px sans-serif;text-align:center;border:2px solid #fff}</style></head><body>
<div class="key"><span><i style="background:repeating-linear-gradient(90deg,#e03131 0 6px,transparent 6px 10px)"></i>Straight line (the page today)</span><span><i style="background:#ffd21f;outline:1.5px solid #1c2126"></i>Driveway line (the test)</span><span>A = the building</span></div>
<div id="g"></div><script>/*JS*/</script><script>
var S = /*S*/, q = new URLSearchParams(location.search), set = q.get('set') || 'nc-long', from = +(q.get('from') || 0), n = +(q.get('n') || 12);
var pick = q.get('pick') ? q.get('pick').split(',').map(Number) : null;
document.getElementById('g').style.gridTemplateColumns = 'repeat(' + (q.get('cols') || 4) + ',1fr)';
var URLS = { nc: 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT/NewCanaanOrtho/MapServer/export', wc: 'https://giswww.westchestergov.com/arcgis/rest/services/MappingWestchesterCounty_AerialPhoto2025/MapServer/export' };
var X = L.TileLayer.extend({ getTileUrl: function (c) { var ts = this.getTileSize(), nw = L.point(c.x * ts.x, c.y * ts.y), se = nw.add(ts), crs = this._map.options.crs;
  var a = crs.project(this._map.unproject(nw, c.z)), b = crs.project(this._map.unproject(se, c.z));
  return this._url + '?bbox=' + [a.x, b.y, b.x, a.y].join(',') + '&bboxSR=3857&imageSR=3857&size=' + ts.x + ',' + ts.y + '&format=jpg&f=image'; } });
var rows = S[set].map(function (r, i) { r.n = i + 1; return r; }); rows = pick ? pick.map(function (i) { return rows[i - 1]; }) : rows.slice(from, from + n);
rows.forEach(function (r) {
  var d = document.createElement('div'); d.className = 't';
  d.innerHTML = '<b class="' + (r.ok ? '' : 'bad') + '">' + r.n + '. ' + r.zone + ': ' + r.road_ft + ' ft straight' + (r.ok ? ', ' + r.ft + ' ft by driveway' : ', NO LINE: ' + r.why) + '</b><div class="m" style="height:' + (q.get('h') || 300) + 'px"></div>';
  document.getElementById('g').appendChild(d);
  var m = L.map(d.querySelector('.m'), { zoomControl: false, attributionControl: false, zoomSnap: 0.25 }).setView([r.lat, r.lng], 18);
  new X(URLS[set.slice(0, 2)], { tileSize: 512, maxZoom: 21 }).addTo(m);
  var b = L.latLngBounds([[r.lat, r.lng], [r.near_pt[1], r.near_pt[0]]]);
  L.polyline([[r.near_pt[1], r.near_pt[0]], [r.lat, r.lng]], { color: '#e03131', weight: 4, dashArray: '8 7' }).addTo(m);
  if (r.ok) { var p = r.line.map(function (v) { b.extend([v[1], v[0]]); return [v[1], v[0]]; }); L.polyline(p, { color: '#1c2126', weight: 7 }).addTo(m); L.polyline(p, { color: '#ffd21f', weight: 4 }).addTo(m); }
  L.marker([r.lat, r.lng], { icon: L.divIcon({ className: '', html: '<div class="pin">A</div>', iconSize: [22, 22], iconAnchor: [11, 11] }) }).addTo(m);
  m.fitBounds(b.pad(0.2), { maxZoom: 19.5 }); L.control.scale({ metric: false }).addTo(m);
});
</script></body></html>"""
html = (PAGE.replace('/*CSS*/', open(os.path.join(LF, 'leaflet.css')).read()).replace('/*JS*/', open(os.path.join(LF, 'leaflet.js')).read()).replace('/*S*/', json.dumps(sets)))
open(os.path.join(HERE, 'driveway-sheet.html'), 'w').write(html); print('wrote driveway-sheet.html', {k: len(v) for k, v in sets.items()})

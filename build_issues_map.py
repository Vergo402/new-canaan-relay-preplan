#!/usr/bin/env python3
"""Write issues-map.html: one standalone page that shows data/issues.geojson on the town street map. Run find_issues.py first."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
LF = os.path.join(HERE, '..', 'node_modules', 'leaflet', 'dist')
issues = json.load(open(os.path.join(HERE, 'data', 'issues.geojson')))
# v0.26 road join: proto/test_joins.json says which breaks and cut-off hydrants the page now crosses (result 'route ...')
tests = json.load(open(os.path.join(HERE, 'proto', 'test_joins.json')))
fixed = {t['name'] for t in tests if t['result'].startswith('route')}
fixed_roads = {n for t in tests if t['kind'] == 'gap' and t['name'] in fixed for n in t['name'].split(', ')}
for f in issues['features']:
    pr = f['properties']
    if pr['kind'] == 'gap': pr['fixed'] = pr['roads'] in fixed
    elif pr['kind'] == 'cut_off': pr['fixed'] = (pr['type'] + ' ' + pr['num'] + ' on ' + pr['road']) in fixed
    elif pr['kind'] == 'road_off': pr['fixed'] = pr['name'] in fixed_roads
issues = json.dumps(issues)
town = open(os.path.join(HERE, 'data', 'boundary.geojson')).read()

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>New Canaan: auto draw issues</title>
<style>/*LEAFLET_CSS*/</style>
<style>
html,body{margin:0;height:100%;font:14px/1.45 -apple-system,Helvetica,Arial,sans-serif;color:#1c2126}
#app{display:flex;height:100%}
#side{width:340px;flex:none;overflow:auto;border-right:1px solid #d9dee3;background:#fff}
#side h1{font-size:17px;margin:0;padding:14px 16px;background:#1c2126;color:#fff}
#side h1 span{display:block;font-size:12px;font-weight:400;color:#c9d0d6;margin-top:2px}
.grp{border-top:1px solid #d9dee3;padding:10px 16px}
.grp h2{font-size:14px;margin:0 0 4px;display:flex;align-items:center;gap:8px}
.grp p{margin:0 0 6px;color:#5d6670;font-size:13px}
.grp ul{list-style:none;margin:0;padding:0;max-height:180px;overflow:auto}
.grp li{font-size:13px;padding:3px 6px;cursor:pointer;border-radius:4px;display:flex;justify-content:space-between;gap:8px}
.grp li:hover,.grp li:focus{background:#eef2f6;outline:none}
.grp li b{font-weight:600}
.k{display:inline-block;flex:none}
.k.road{width:22px;height:5px;background:#e8590c}
.k.gap{width:12px;height:12px;border-radius:50%;background:#fff;border:3px solid #7048e8;box-sizing:border-box}
.k.far{width:12px;height:12px;border-radius:50%;border:2px dashed #b3261e;box-sizing:border-box}
.k.cut{width:12px;height:12px;border-radius:50%;background:#d0211c;border:3px solid #e8590c;box-sizing:border-box}
.k.fix{width:12px;height:12px;border-radius:50%;background:#fff;border:3px solid #2b8a3e;box-sizing:border-box}
.k.data{width:11px;height:11px;background:#212529;transform:rotate(45deg)}
#map{flex:1}
.lbl{background:#fff;border:1px solid #7048e8;color:#3b2a8a;font-weight:700;font-size:11px;padding:0 4px;border-radius:3px;box-shadow:none}
.lbl.far{border-color:#b3261e;color:#7a1a14}
.lbl:before{display:none}
.dry{width:11px;height:11px;box-sizing:border-box;background:#1f5fa8;border:1.5px solid #fff}
.diam{width:12px;height:12px;background:#212529;border:2px solid #fff;transform:rotate(45deg);box-sizing:border-box}
@media print{#side{display:none}}
</style></head><body>
<div id="app"><aside id="side">
<h1>New Canaan: where the auto draw fails<span>Town of New Canaan GIS data, read 2026-11-28. Updated for page v0.26, which joins road breaks up to 50 ft. Click a line in a list to go to it.</span></h1>
<div class="grp" id="g-gap"><h2><i class="k road"></i><i class="k gap"></i>Road breaks still open</h2>
<p>The road line stops short of the road it meets. The gap is too wide for the page to join, so the auto draw cannot cross. Draw these routes by hand. The number is the gap in feet.</p><ul></ul></div>
<div class="grp" id="g-cut"><h2><i class="k cut"></i>Hydrants on a road that is not joined</h2>
<p>Close to a road, but that road has a break, so the auto draw cannot reach them.</p><ul></ul></div>
<div class="grp" id="g-fix"><h2><i class="k fix"></i>Fixed by the road join (v0.26)</h2>
<p>The page now joins these breaks, so the auto draw crosses them. Each one passed a live test on 2026-11-28. Green marks on the map. A gap over 50 ft here is joined from its other side, where the road ends are nearer.</p><ul></ul></div>
<div class="grp" id="g-far"><h2><i class="k far"></i>More than 150 ft from a road line</h2>
<p>The auto draw does not use these. The dashed line goes to the nearest road line, with its length in feet. A manual route still snaps to them.</p><ul></ul></div>
<div class="grp" id="g-data"><h2><i class="k data"></i>Data problems in the records</h2>
<p>The town survey marks these, or two records disagree.</p><ul></ul></div>
<div class="grp"><p>Not on the map: 39 hydrants the survey marks "obscured" (found, but the GPS view was blocked). A hydrant is a red dot, a dry hydrant a blue square.</p></div>
</aside><div id="map"></div></div>
<script>/*LEAFLET_JS*/</script>
<script>
var ISSUES = /*ISSUES*/, TOWN_LINE = /*TOWN*/;
var T = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT';
// the same image export layer as the planner page
var ExportLayer = L.TileLayer.extend({
  getTileUrl: function (c) {
    var ts = this.getTileSize(), nw = L.point(c.x * ts.x, c.y * ts.y), se = nw.add(ts), crs = this._map.options.crs;
    var a = crs.project(this._map.unproject(nw, c.z)), b = crs.project(this._map.unproject(se, c.z));
    return this._url + '?bbox=' + [a.x, b.y, b.x, a.y].join(',') + '&bboxSR=3857&imageSR=3857&size=' + ts.x + ',' + ts.y + '&format=jpg&transparent=false&f=image';
  }
});
var map = L.map('map', { zoomSnap: 0.5 });
var bases = { 'Town street map': new ExportLayer(T + '/NewCanaanBasemapPlanimetric/MapServer/export', { tileSize: 512, maxZoom: 21, attribution: 'Town of New Canaan GIS, Tighe &amp; Bond' }),
  'Aerial photo': new ExportLayer(T + '/NewCanaanOrtho/MapServer/export', { tileSize: 512, maxZoom: 21, attribution: 'Town of New Canaan GIS, Tighe &amp; Bond' }) };
bases['Town street map'].addTo(map);
var town = L.geoJSON(TOWN_LINE, { style: { color: '#b3261e', weight: 2, fill: false, dashArray: '8 5' }, interactive: false }).addTo(map);
map.fitBounds(town.getBounds(), { padding: [10, 10] });
L.control.layers(bases, null, { collapsed: false }).addTo(map);
L.control.scale({ metric: false }).addTo(map);
function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
function ft(n) { return Math.round(n).toLocaleString('en-US') + ' ft'; }
var labels = L.layerGroup(), noIcon = L.divIcon({ className: '', iconSize: [0, 0] }); // feet labels, shown only when zoomed in
var dryIcon = L.divIcon({ className: '', html: '<div class="dry"></div>', iconSize: [11, 11] });
var diamIcon = L.divIcon({ className: '', html: '<div class="diam"></div>', iconSize: [12, 12] });
var F = ISSUES.features, byKind = {};
F.forEach(function (f) { (byKind[f.properties.kind] = byKind[f.properties.kind] || []).push(f); });
function ll(c) { return [c[1], c[0]]; }
function item(gid, html, latlng, zoom, popup) {
  var li = document.createElement('li'); li.tabIndex = 0; li.innerHTML = html;
  var go = function () { map.setView(latlng, zoom); if (popup) popup.openOn(map); };
  li.onclick = go; li.onkeydown = function (e) { if (e.key === 'Enter') go(); };
  document.querySelector('#' + gid + ' ul').appendChild(li);
}
// 1. off-network roads (orange) and their break points (purple ring, gap in feet)
L.geoJSON({ type: 'FeatureCollection', features: byKind.road_off || [] }, { style: function (f) { return f.properties.fixed ? { color: '#2b8a3e', weight: 4, opacity: 0.7 } : { color: '#e8590c', weight: 6, opacity: 0.9 }; },
  onEachFeature: function (f, l) { l.bindPopup('<b>' + esc(f.properties.name) + '</b><br>' + (f.properties.fixed ? 'Fixed in v0.26: the page joins this road to the road network.' : 'Not joined to the road network.')); } }).addTo(map);
(byKind.gap || []).sort(function (a, b) { return a.properties.ft - b.properties.ft; }).forEach(function (f) {
  var p = f.properties, at = ll(f.geometry.coordinates), to = [p.to[1], p.to[0]];
  var why = p.fixed ? 'Fixed in v0.26. ' + (p.ft < 3 ? 'The road line ended on ' + esc(p.main) + ' with no shared point.' : 'The road line stopped ' + ft(p.ft) + ' short of ' + esc(p.main) + '.') + ' The page now joins it, and the auto draw crosses here.' :
    'The road line stops ' + ft(p.ft) + ' short of ' + esc(p.main) + '. Over the 50 ft join limit: draw the route by hand here.';
  var col = p.fixed ? '#2b8a3e' : '#7048e8';
  var pop = L.popup().setLatLng(at).setContent('<b>' + esc(p.roads) + '</b><br>' + why);
  L.polyline([at, to], { color: col, weight: 3, dashArray: '2 4' }).addTo(map);
  L.circleMarker(at, { radius: p.fixed ? 5 : 7, color: col, weight: 3, fillColor: '#fff', fillOpacity: 1 }).bindPopup(pop).addTo(map);
  if (!p.fixed) L.marker(at, { icon: noIcon, interactive: false }).bindTooltip(p.ft < 1 ? '0 ft' : ft(p.ft), { permanent: true, direction: 'right', offset: [8, 0], className: 'lbl' }).addTo(labels);
  item(p.fixed ? 'g-fix' : 'g-gap', '<span>' + esc(p.roads) + '</span><b>' + (p.ft < 1 ? '0 ft' : ft(p.ft)) + '</b>', at, 18, pop);
});
// 2. cut off: near a road, but that road is not joined
(byKind.cut_off || []).forEach(function (f) {
  var p = f.properties, at = ll(f.geometry.coordinates);
  var pop = L.popup().setLatLng(at).setContent('<b>' + esc(p.type + ' ' + p.num) + '</b><br>Near ' + esc(p.road) + (p.fixed ? '. Fixed in v0.26: the auto draw now reaches it.' : ', which is not joined to the road network.'));
  L.circleMarker(at, { radius: 7, color: p.fixed ? '#2b8a3e' : '#e8590c', weight: 3, fillColor: p.type === 'Dry hydrant' ? '#1f5fa8' : '#d0211c', fillOpacity: 1 }).bindPopup(pop).addTo(map);
  item(p.fixed ? 'g-fix' : 'g-cut', '<span>' + esc(p.type + ' ' + p.num) + '</span><b>' + (p.fixed ? 'now reached' : esc(p.road)) + '</b>', at, 17, pop);
});
// 3. far from any road line: dashed ring and a dashed line to the road, with the length
(byKind.far_link || []).forEach(function (f) {
  var c = f.geometry.coordinates, mid = [(c[0][1] + c[1][1]) / 2, (c[0][0] + c[1][0]) / 2];
  L.polyline([ll(c[0]), ll(c[1])], { color: '#b3261e', weight: 2.5, dashArray: '6 5' }).addTo(map);
  L.marker(mid, { icon: noIcon, interactive: false }).bindTooltip(ft(f.properties.ft), { permanent: true, direction: 'center', className: 'lbl far' }).addTo(labels);
});
(byKind.far || []).sort(function (a, b) { return a.properties.type < b.properties.type ? 1 : a.properties.type > b.properties.type ? -1 : b.properties.ft - a.properties.ft; }).forEach(function (f) {
  var p = f.properties, at = ll(f.geometry.coordinates), dry = p.type === 'Dry hydrant';
  var pop = L.popup().setLatLng(at).setContent('<b>' + esc(p.type + ' ' + p.num) + '</b><br>' + ft(p.ft) + ' from the nearest road line. The auto draw uses only points in 150 ft.');
  L.circleMarker(at, { radius: 10, color: '#b3261e', weight: 2, dashArray: '3 3', fill: false }).bindPopup(pop).addTo(map);
  if (dry) L.marker(at, { icon: dryIcon }).bindPopup(pop).addTo(map); else L.circleMarker(at, { radius: 5, weight: 1, color: '#fff', fillColor: '#d0211c', fillOpacity: 1 }).bindPopup(pop).addTo(map);
  item('g-far', '<span>' + esc(p.type + ' ' + p.num) + '</span><b>' + ft(p.ft) + '</b>', at, 17, pop);
});
// 4. data problems
(byKind.data || []).forEach(function (f) {
  var p = f.properties, at = ll(f.geometry.coordinates);
  var pop = L.popup().setLatLng(at).setContent('<b>' + esc(p.type + ' ' + p.num) + '</b><br>' + esc(p.why) + '.');
  L.marker(at, { icon: diamIcon, zIndexOffset: 500 }).bindPopup(pop).addTo(map);
  item('g-data', '<span>' + esc(p.type + ' ' + p.num) + '</span><b>' + esc(p.why.replace(/^Field survey: /, '')) + '</b>', at, 18, pop);
});
function showLabels() { if (map.getZoom() >= 15) labels.addTo(map); else labels.remove(); }
map.on('zoomend', showLabels); showLabels();
['g-gap', 'g-cut', 'g-fix', 'g-far', 'g-data'].forEach(function (g) { if (!document.querySelectorAll('#' + g + ' li').length && g === 'g-cut') { document.getElementById(g).hidden = true; return; } var h = document.querySelector('#' + g + ' h2'); h.insertAdjacentHTML('beforeend', ' <span style="color:#5d6670;font-weight:400">(' + document.querySelectorAll('#' + g + ' li').length + ')</span>'); });
</script></body></html>"""

html = (PAGE.replace('/*LEAFLET_CSS*/', open(os.path.join(LF, 'leaflet.css')).read())
        .replace('/*LEAFLET_JS*/', open(os.path.join(LF, 'leaflet.js')).read())
        .replace('/*ISSUES*/', issues).replace('/*TOWN*/', town))
out = os.path.join(HERE, 'issues-map.html')
open(out, 'w').write(html)
print('wrote', out, len(html), 'bytes')

#!/usr/bin/env python3
"""Write proto/join-sheet.html: one small map for each join the fix makes across the town (proto/all-joins.json),
so a person can check by eye that each join is a real road connection. Orange = the road line end, purple = the join."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__)); LF = os.path.join(HERE, '..', '..', 'node_modules', 'leaflet', 'dist')
joins = json.load(open(os.path.join(HERE, 'all-joins.json')))
PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><title>Every join the fix makes</title><style>/*CSS*/</style><style>
body{margin:0;padding:10px;font:12px -apple-system,Helvetica,Arial,sans-serif;background:#eef0f2;color:#1c2126}
#g{display:grid;grid-template-columns:repeat(6,1fr);gap:8px}.t{background:#fff;border:1px solid #c9ced3}
.t b{display:block;padding:3px 6px;font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.m{height:170px}</style></head><body><div id="g"></div>
<script>/*JS*/</script><script>
var J = /*J*/, T = 'https://hostingdata3.tighebond.com/arcgis/rest/services/NewCanaanCT';
var X = L.TileLayer.extend({ getTileUrl: function (c) { var ts = this.getTileSize(), nw = L.point(c.x * ts.x, c.y * ts.y), se = nw.add(ts), crs = this._map.options.crs;
  var a = crs.project(this._map.unproject(nw, c.z)), b = crs.project(this._map.unproject(se, c.z));
  return this._url + '?bbox=' + [a.x, b.y, b.x, a.y].join(',') + '&bboxSR=3857&imageSR=3857&size=' + ts.x + ',' + ts.y + '&format=jpg&f=image'; } });
var q = new URLSearchParams(location.search), from = +(q.get('from') || 0), n = +(q.get('n') || 30), z = +(q.get('z') || 19), ortho = q.get('aerial') ? 'NewCanaanOrtho' : 'NewCanaanBasemapPlanimetric';
J.slice(from, from + n).forEach(function (j, k) {
  var d = document.createElement('div'); d.className = 't';
  d.innerHTML = '<b>' + (from + k + 1) + '. ' + j.from + (j.onto !== j.from ? ' to ' + j.onto : '') + ', ' + j.ft.toFixed(1) + ' ft</b><div class="m"></div>';
  document.getElementById('g').appendChild(d);
  var m = L.map(d.querySelector('.m'), { zoomControl: false, attributionControl: false }).setView([j.at[1], j.at[0]], z);
  new X(T + '/' + ortho + '/MapServer/export', { tileSize: 512, maxZoom: 21 }).addTo(m);
  L.polyline([[j.at[1], j.at[0]], [j.to[1], j.to[0]]], { color: '#7048e8', weight: 6 }).addTo(m);
  L.circleMarker([j.at[1], j.at[0]], { radius: 5, color: '#e8590c', weight: 3, fillColor: '#fff', fillOpacity: 1 }).addTo(m);
});
</script></body></html>"""
html = (PAGE.replace('/*CSS*/', open(os.path.join(LF, 'leaflet.css')).read()).replace('/*JS*/', open(os.path.join(LF, 'leaflet.js')).read())
        .replace('/*J*/', json.dumps([j for j in joins if j['ft'] > 3])))
open(os.path.join(HERE, 'join-sheet.html'), 'w').write(html); print('wrote join-sheet.html,', sum(1 for j in joins if j['ft'] > 3), 'joins over 3 ft')

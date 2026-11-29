// Proposed fix, version 2 (prototype, caller side; RelayCore stays the same).
// Version 1 joined "pieces not in the biggest network of the search box". A search box cuts roads at its edge,
// so the biggest network in a box is not always the real road network. Version 2 does not depend on the box.
//
// Rule: a road line end that no other road line uses is a loose end (the start of a closed cul-de-sac loop is one too). Join each loose end to the nearest point
// of another road line when that point is maxFt or less away. Never join to or from a parkway: the Merritt Parkway
// has two separate lines with a median, and a join there would cross the median.
// The join adds the nearest point as a vertex of that line, and a short line from the end to it.
// box [w,s,e,n]: the search box the roads came from. Only an end inside the box can be joined: an end outside it can look
// loose only because the road it meets lies outside the box and is not in the data.
// roads: [{name, path:[[lng,lat],...]}]. Returns the joins made: [{ft, at, to, from, onto}].
function joinBreaks(roads, maxFt, box) {
  var K = 364000, key = function (p) { return p[0].toFixed(5) + ',' + p[1].toFixed(5); }, uses = {}, joins = [];
  var noJoin = function (name) { return /PARKWAY/i.test(name || ''); };
  roads.forEach(function (r, i) { r.path.forEach(function (v) { var k = key(v); (uses[k] = uses[k] || {})[i] = 1; }); }); // the lines that use each point
  var ends = [], seen = {};
  roads.forEach(function (r, i) { if (!noJoin(r.name)) [r.path[0], r.path[r.path.length - 1]].forEach(function (e) { if (Object.keys(uses[key(e)]).length === 1 && (!box || (e[0] > box[0] && e[1] > box[1] && e[0] < box[2] && e[1] < box[3]))) !seen[key(e)] && (seen[key(e)] = 1) && ends.push({ e: e, i: i }); }); }); // no other line uses the end (a closed loop counts as one line, and its end joins once)
  ends.forEach(function (o) {
    var e = o.e, cx = Math.cos(e[1] * Math.PI / 180), best = null;
    roads.forEach(function (r, ri) {
      if (ri === o.i || noJoin(r.name)) return;
      for (var j = 1; j < r.path.length; j++) {
        var a = r.path[j - 1], b = r.path[j], ax = (a[0] - e[0]) * K * cx, ay = (a[1] - e[1]) * K, bx = (b[0] - e[0]) * K * cx, by = (b[1] - e[1]) * K;
        if (Math.min(ax, bx) > maxFt || Math.max(ax, bx) < -maxFt || Math.min(ay, by) > maxFt || Math.max(ay, by) < -maxFt) continue; // quick reject
        var dx = bx - ax, dy = by - ay, L = dx * dx + dy * dy, t = L ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / L)) : 0;
        var d = Math.hypot(ax + t * dx, ay + t * dy);
        if (!best || d < best.d) best = { d: d, ri: ri, j: j, q: [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])] };
      }
    });
    if (!best || best.d > maxFt) return;
    roads[best.ri].path.splice(best.j, 0, best.q); // the join point becomes a shared vertex
    roads.push({ name: roads[best.ri].name, path: [e, best.q] });
    joins.push({ ft: best.d, at: e, to: best.q, from: roads[o.i].name, onto: roads[best.ri].name });
  });
  return joins;
}

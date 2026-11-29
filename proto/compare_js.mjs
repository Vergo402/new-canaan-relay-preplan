// Runs RelayCore.drivewayLine on the rows in the input file. Usage: node compare_js.mjs in.json out.json
import fs from 'fs';
const html = fs.readFileSync(new URL('../src/calculator.html', import.meta.url), 'utf8');
const mod = { exports: {} }; new Function('module', html.match(/<script id="core">([\s\S]*?)<\/script>/)[1])(mod); const C = mod.exports;
const paths = JSON.parse(fs.readFileSync(new URL('roads29-2026-11-28.json', import.meta.url))).features.flatMap(f => (f.geometry || {}).paths || []);
const rows = JSON.parse(fs.readFileSync(process.argv[2]));
const out = rows.map(r => { const t = performance.now(); const l = C.drivewayLine({ lng: r.lng, lat: r.lat }, paths, r.feats); return { ok: !!l, ft: l && l.ft, ms: performance.now() - t }; });
fs.writeFileSync(process.argv[3], JSON.stringify(out));

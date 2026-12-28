/* Builds data/reverse-index.json for the Stock finder and Add a fund pages.
   It runs the page's own script, so company keys, share-class pairs and sectors
   match the dashboard exactly. No separate matching logic lives here. */
const fs = require('fs');
const path = require('path');
const {ROOT, read, LT} = require('./engine.js');

const manifest = JSON.parse(read('data/holdings/manifest.json'));
const aliases = JSON.parse(read('pipeline/series_aliases.json'));
const ids = new Map(), co = [], funds = {};
for (const t of manifest.funds.slice().sort()) {
  const j = JSON.parse(read('data/holdings/' + t + '.json'));
  const f = LT.fromPipeline(j, t);
  if (!f.equities.length) continue;
  const res = LT.lookThrough([{ticker:t, value:100}], {[t]:f}, {});
  const w = [];
  for (const c of res.companies) {
    const v = Math.round(c.dollars * 1000) / 1000;
    if (v <= 0) continue;
    if (!ids.has(c.ticker)) { ids.set(c.ticker, co.length); co.push([c.ticker, c.name || '', c.sector || '']); }
    w.push(ids.get(c.ticker), v);
  }
  if (!w.length) continue;
  funds[t] = {n: j.series || t, d: j.as_of || '', w, a: Object.keys(aliases).filter(a => aliases[a] === t && a !== t).slice(0, 12)};
}
const out = JSON.stringify({co, funds});
fs.writeFileSync(path.join(ROOT, 'data', 'reverse-index.json'), out);
console.log('funds', Object.keys(funds).length, 'companies', co.length, 'KB', Math.round(out.length / 1024));

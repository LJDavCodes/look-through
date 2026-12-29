/* Builds data/reverse-index.json for the Stock finder and Add a fund pages.
   It runs the page's own script, so company keys, share-class pairs and sectors
   match the dashboard exactly. No separate matching logic lives here. */
const fs = require('fs');
const path = require('path');
const {ROOT, read, LT} = require('./engine.js');

const manifest = JSON.parse(read('data/holdings/manifest.json'));
const aliases = JSON.parse(read('pipeline/series_aliases.json'));
const ids = new Map(), co = [], funds = {}, names = [], later = {};
for (const t of manifest.funds.slice().sort()) {
  const j = JSON.parse(read('data/holdings/' + t + '.json'));
  const f = LT.fromPipeline(j, t), label = {n: j.series || t, d: j.as_of || '', a: Object.keys(aliases).filter(a => aliases[a] === t && a !== t).slice(0, 12)};
  // a target-date fund: stored as the funds inside it, and only when each one is here
  const kids = LT.kidsOf(f);
  if (kids.length) {
    if (kids.every(k => manifest.funds.includes(k))) later[t] = {...label, k: f.childFunds.filter(c => LT.kidOf(c)).map(c => [LT.kidOf(c), Math.round(c.pct * 10000) / 10000])};
    continue;
  }
  if (!f.equities.length) continue;
  const res = LT.lookThrough([{ticker:t, value:100}], {[t]:f}, {});
  const w = [];
  for (const c of res.companies) {
    const v = Math.round(c.dollars * 1000) / 1000;
    if (v <= 0) continue;
    if (!ids.has(c.ticker)) { ids.set(c.ticker, co.length); co.push([c.ticker, '', c.sector || '']); names.push(new Map()); }
    const i = ids.get(c.ticker);
    if (c.name) names[i].set(c.name, (names[i].get(c.name) || 0) + 1);
    if (!co[i][2] && c.sector) co[i][2] = c.sector;
    w.push(i, v);
  }
  if (!w.length) continue;
  funds[t] = {n: label.n, d: label.d, w, a: label.a};
}
for (const t in later) if (later[t].k.every(x => funds[x[0]])) funds[t] = later[t];
/* The label is the spelling most funds file, so one filer's old or odd name never
   names a company for everyone. */
co.forEach((c, i) => { c[1] = [...names[i]].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).map(x => x[0])[0] || ''; });
const out = JSON.stringify({co, funds});
fs.writeFileSync(path.join(ROOT, 'data', 'reverse-index.json'), out);
console.log('funds', Object.keys(funds).length, 'companies', co.length, 'KB', Math.round(out.length / 1024));

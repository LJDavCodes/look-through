/* Writes compare/*.html, compare/index.html, compare/style.css and sitemap.xml:
   one static page per pair of funds, from the committed filings.

   The matching and the arithmetic are the page's own (pipeline/engine.js), so a
   comparison page and the tool give one answer. Run it after every data build.

     node pipeline/build_pages.js

   Which pairs. pipeline/funds.txt lists funds by net assets, largest first, but
   carries no dollar figure, so a pair is ordered by the product of its two
   places in that list: the product of sizes is what makes two funds likely to be
   held together. A plain sum would pair the largest fund with everything. No fund
   gets more than PER_FUND pages, and a fund that copies a larger one (an S&P 500
   fund beside VOO) gets one page, against that fund, not a copy of all its pages.

   Which funds. A fund is used only when the tool would show its figures without
   a warning that they are wrong or partial:
     - 90% or more of it is company stock, and under 0.5% sits in other funds
     - its filing's weights sum to within 3% of 100
   Smaller gaps (dates, cash, a sliver in other funds) are printed on the page.

   Rows with no legal ID and no ticker. Some filings give only a name, 7% of IEFA
   among them. The tool matches those on the whole legal name, and leaves them
   apart when the name differs or fits two companies. Where the same name sits unmatched on both sides, the pair is left
   out if the overlap could be off by LOOSE_MAX points. Below that, the page says
   how many and how much. */
const fs = require('fs');
const path = require('path');
const {ROOT, read, LT} = require('./engine.js');

const SITE = 'https://ljdavcodes.github.io/look-through/';
const TARGET = 82, MIN = 60, MAX = 100;
const TWIN = 90;      // two funds this alike would give near-copies of every page
const PER_FUND = 20;  // so the largest fund does not fill the list
const LOW = 1, LOW_MAX = 6;   // pages under 1% overlap all give one answer, so only the largest few are kept
const LOOSE_MAX = 0.25;
const ROWS = 15, ONLY = 10;

/* Not open to an individual investor: sold to institutions, to other funds, or
   only inside a retirement annuity. Nobody outside searches for them. */
const SKIP = {VIIIX: 1, FCFMX: 1, QCSTFX: 1};
/* The class most people know, where the file sits under another one and there is
   no ETF class. Each is checked against series_aliases.json below. */
const KNOWN_AS = {FCNKX:'FCNTX', AICCX:'AIVSX', AFICX:'ANCFX', ANWFX:'ANWPX', CWGCX:'CWGIX', AFMFX:'AMRMX',
  CSPAX:'SMCWX', CNWAX:'NEWFX', FBCCX:'FBGRX', AMCFX:'AMCPX', VPMAX:'VPMCX'};

const aliases = JSON.parse(read('pipeline/series_aliases.json'));
const manifest = JSON.parse(read('data/holdings/manifest.json'));
const built = new Set(manifest.funds);

function die(m) { console.error('FAIL  ' + m); process.exit(1); }
const esc = s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const int = n => n.toLocaleString('en-US');
const pct = (v, d) => (v > 0 && v < 0.005 ? 'under 0.01%' : v.toFixed(d === undefined ? 2 : d) + '%');
const day = d => new Date(d + 'T00:00:00Z').toLocaleDateString('en-US', {timeZone:'UTC', year:'numeric', month:'short', day:'numeric'});
/* a small share is not zero, and should not read as zero */
const share = v => v > 0 && v < 0.05 ? 'under 0.1%' : v.toFixed(1) + '%';
const plural = (n, one, many) => int(n) + ' ' + (n === 1 ? one : many);

/* Filings write many names in capitals. Only those are changed, never the words. */
const KEEP = /^(ETF|MSCI|EAFE|FTSE|SPDR|II|III|US|U\.S\.|EX-US|S&P|REIT|PLC|NV|SA|AG|SE|ASML|HSBC|IBM|AT&T|USA|UBS|SAP|BP|GE|AMD|TJX|CVS|KLA|RTX|CSX|AIA|BHP|ING|BNP|AXA|DBS|NXP|HCA|CME|EOG|PNC|LLC|LP)$/;
function tidy(n) {
  n = String(n || '').trim();
  if (/[a-z]/.test(n)) return n;
  return n.split(' ').map(w => KEEP.test(w) ? w : w.toLowerCase().replace(/(^|[-/(])([a-z])/g, (m, a, b) => a + b.toUpperCase())).join(' ');
}

/* ---------- funds ---------- */
const funds = [], left = {};
read('pipeline/funds.txt').split('\n').map(x => x.trim()).filter(x => x && x[0] !== '#').forEach(src => {
  const out = why => { (left[why] = left[why] || []).push(src); };
  if (SKIP[src]) return out('not sold to individuals');
  if (!built.has(src)) return out('no filing');
  const j = JSON.parse(read('data/holdings/' + src + '.json'));
  if (j.status !== 'ok' || !j.as_of) return out('no company stock or no filing');
  const f = LT.fromPipeline(j, src);
  if (f.equityPct < 90 || f.childPct > 0.5) return out('holds much besides company stock');
  if (Math.abs(f.totalPct - 100) > 3) return out('weights more than 3% away from 100');
  const etf = Object.keys(aliases).filter(a => aliases[a] === src && a.length < 5).sort()[0];
  const t = etf || KNOWN_AS[src] || src;
  if (t !== src && aliases[t] !== src) die(t + ' is not a share class of ' + src);
  funds.push({t, src, f, name: tidy(f.fundName)});
});

/* company-form words only: "Otsuka Corp" and "Otsuka Holdings" are two companies */
const STOP = /^(INC|CORP|CO|LTD|PLC|THE|COMPANY|CORPORATION|INCORPORATED|LIMITED|LLC|NV|SA|AG|AND|CLASS|COM)$/;
const plain = n => String(n || '').toUpperCase().replace(/[&.']/g, '').split(/[^A-Z0-9]+/).filter(w => w && !STOP.test(w)).join('');

/* ---------- one pair, measured by the tool's own functions ---------- */
function measure(a, b) {
  const F = {[a.t]: a.f, [b.t]: b.f};
  const res = LT.lookThrough([{ticker:a.t, value:100}, {ticker:b.t, value:100}], F, {});
  res.fundRows = [{t:a.t}, {t:b.t}];
  const overlap = LT.pairs(res).shared(a.t, b.t);
  const both = [], only = {[a.t]: [], [b.t]: []}, w = {[a.t]: 0, [b.t]: 0};
  res.companies.forEach(c => {
    const x = c.via[a.t], y = c.via[b.t], row = {t:c.ticker, n:tidy(c.name), a:x || 0, b:y || 0};
    if (x !== undefined && y !== undefined) { both.push(row); w[a.t] += x; w[b.t] += y; }
    else only[x !== undefined ? a.t : b.t].push(row);
  });
  return {overlap, both, only, w, loose:loose(a, b, both, only)};
}

/* Companies listed as held by one fund only, whose name the other fund also
   carries. Probably one company, not proven. Two different legal IDs settle it. */
function ids(x) {
  if (!x.ids) { x.ids = {}; x.f.equities.forEach(e => { if (e.lei) x.ids[e.ticker] = 1; }); }
  return x.ids;
}
function loose(a, b, both, only) {
  const out = {n:0, pct:0}, seen = {};
  [[a, b, 'a', 'b'], [b, a, 'b', 'a']].forEach(([x, y, p, q]) => {
    const by = {};
    only[y.t].concat(both).forEach(r => { const k = plain(r.n || r.t); if (k.length > 2) (by[k] = by[k] || []).push(r); });
    only[x.t].forEach(r => {
      const k = plain(r.n || r.t), hit = (by[k] || []).filter(o => !(ids(x)[r.t] && ids(y)[o.t]))[0];
      if (!hit || seen[k]) return;
      seen[k] = 1; out.n++; out.pct += Math.min(r[p], hit[q]);
    });
  });
  return out;
}

/* ---------- pairs ---------- */
const twinOf = {}, cache = {};
const get = (i, k) => cache[i + ':' + k] || (cache[i + ':' + k] = measure(funds[i], funds[k]));
const order = [];
const POOL = Math.min(funds.length, 60);
for (let i = 0; i < POOL; i++) for (let k = i + 1; k < POOL; k++) order.push([i, k]);
order.sort((p, q) => (p[0]+1)*(p[1]+1) - (q[0]+1)*(q[1]+1) || p[1] - q[1]);
/* a twin is settled against the largest fund it copies, before any page is picked */
for (let k = 1; k < POOL; k++) for (let i = 0; i < k; i++) {
  if (twinOf[i] === undefined && funds[i].f.equities.length && get(i, k).overlap >= TWIN) { twinOf[k] = i; break; }
}
const used = {};
let low = 0;
const unsure = [];
const pairs = order.filter(([i, k]) => {
  if (twinOf[i] !== undefined || (twinOf[k] !== undefined && twinOf[k] !== i)) return false;
  if ((used[i] || 0) >= PER_FUND || (used[k] || 0) >= PER_FUND) return false;
  if (get(i, k).loose.pct > LOOSE_MAX) { unsure.push([i, k]); return false; }
  if (get(i, k).overlap < LOW && ++low > LOW_MAX) return false;
  used[i] = (used[i] || 0) + 1; used[k] = (used[k] || 0) + 1;
  return true;
}).slice(0, TARGET)
  .map(([i, k]) => ({a:funds[i], b:funds[k], m:get(i, k)}));
if (pairs.length < MIN || pairs.length > MAX) die(pairs.length + ' pages, expected ' + MIN + ' to ' + MAX + '. Nothing was written.');
pairs.forEach(p => {
  p.file = (p.a.t + '-vs-' + p.b.t).toLowerCase() + '.html';
  if (!isFinite(p.m.overlap) || p.m.overlap < 0 || p.m.overlap > 100.0001) die(p.file + ' has overlap ' + p.m.overlap);
});

/* ---------- the pages ---------- */
const LOGO = '<svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true"><circle cx="12" cy="16" r="9" fill="none" stroke="#588CDA" stroke-width="2.5"/><circle cx="20" cy="16" r="9" fill="none" stroke="#8DB4F5" stroke-width="2.5"/></svg>';
const FONTS = (read('index.html').match(/<link href="https:\/\/fonts\.googleapis\.com[^>]+>/) || [''])[0];
const ICON = (read('index.html').match(/<link rel="icon"[^>]+>/) || [''])[0];
if (!FONTS || !ICON) die('index.html no longer has the font or icon link these pages copy');

function shell(o) {
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data:; base-uri 'none'; form-action 'none'">
<title>${esc(o.title)}</title>
<meta name="description" content="${esc(o.desc)}">
<meta name="theme-color" content="#070A12">
<link rel="canonical" href="${SITE}compare/${o.file}">
<meta property="og:title" content="${esc(o.title)}">
<meta property="og:description" content="${esc(o.desc)}">
<meta property="og:type" content="article">
<meta property="og:url" content="${SITE}compare/${o.file}">
${ICON}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
${FONTS}
<link rel="stylesheet" href="style.css">
</head>
<body>
<!-- Generated by pipeline/build_pages.js. Do not edit by hand. -->
<header class="top"><div class="top-in">
  <a class="brand" href="../">${LOGO}Look-Through</a>
  <nav aria-label="Pages"><a href="./"${o.file ? '' : ' aria-current="page"'}>Fund comparisons</a><a href="../#how">How it works</a></nav>
  <a class="cta" href="../${o.load || ''}">${o.load ? 'Open these two' : 'Open the tool'}</a>
</div></header>
<main class="wrap">
${o.body}
</main>
<footer class="foot">
  <p><a href="../">Look-Through</a> <a href="./">Fund comparisons</a> <a href="https://www.sec.gov/edgar" rel="noopener">SEC EDGAR filings</a> <a href="https://github.com/LJDavCodes/look-through" rel="noopener">Source code on GitHub</a></p>
  <p><strong>Not advice.</strong> It measures what each fund held on its filing date and recommends nothing.</p>
</footer>
</body>
</html>
`;
}

/* A bar drawn as SVG, because these pages allow no inline styles. */
const bar = (v, max, cls) => `<svg class="bar ${cls}" viewBox="0 0 100 4" preserveAspectRatio="none" aria-hidden="true"><rect class="bg" width="100" height="4"/><rect class="fg" width="${(max ? Math.max(0, v) / max * 100 : 0).toFixed(1)}" height="4"/></svg>`;
function ring(v) {
  const r = 52, c = 2 * Math.PI * r;
  return `<svg class="ring" viewBox="0 0 128 128" role="img" aria-label="${share(v)} overlap"><circle class="bg" cx="64" cy="64" r="${r}"/><circle class="fg" cx="64" cy="64" r="${r}" stroke-dasharray="${(c * v / 100).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 64 64)"/><text x="64" y="72" text-anchor="middle"${v > 0 && v < 0.05 ? ' class="long"' : ''}>${share(v)}</text></svg>`;
}
const cell = r => `<td><b>${esc(/\s/.test(r.t) && !/ \+ /.test(r.t) ? '' : r.t)}</b> <span>${esc(r.n || r.t)}</span></td>`;

function gaps(p) {
  const g = [];
  /* The tool warns past a month. A page about one pair says it for any difference:
     two funds on the same index read a few points apart from a month's change. */
  const days = Math.abs(Date.parse(p.a.f.asOf) - Date.parse(p.b.f.asOf)) / 86400000;
  if (days) g.push(`<strong>These two filings are ${plural(days, 'day', 'days')} apart.</strong> Some of the difference between the funds comes from the dates.`);
  [p.a, p.b].forEach(x => {
    const rest = 100 - x.f.equityPct - x.f.childPct;
    if (rest > 0.5) g.push(`<strong>${pct(rest, 1)} of ${x.t} is not company stock.</strong> Cash, bonds, futures and similar positions are left out. The overlap covers company stock only.`);
    if (x.f.childPct >= 0.005) g.push(`<strong>${pct(x.f.childPct)} of ${x.t} reads as other funds, by name.</strong> Those rows are not counted as companies.`);
    if (x.f.unweighted) g.push(`<strong>${plural(x.f.unweighted, 'holding', 'holdings')} in ${x.t} had no weight in the filing.</strong> Company shares leave them out.`);
  });
  const l = p.m.loose;
  if (l.n) g.push(`<strong>${plural(l.n, 'company has', 'companies have')} one name in both filings but no shared ID.</strong> ${l.n === 1 ? 'It is' : 'They are'} listed as separate companies here. Counting ${l.n === 1 ? 'it' : 'them'} as shared would add ${l.pct < 0.005 ? 'under 0.01' : 'at most ' + l.pct.toFixed(2)} points to the overlap.`);
  return g;
}

function completeness(x) {
  const f = x.f;
  return `Every one of the <b>${int(f.rowsTotal)}</b> positions in this filing was read: <b>${int(f.rowsRead)}</b> company stock${f.rowsOther ? ` and ${int(f.rowsOther)} other` : ''}, not a top holdings list.`;
}

function page(p, i) {
  const {a, b, m} = p, A = a.t, B = b.t, v = m.overlap, top = m.both.slice(0, ROWS), g = gaps(p);
  const mx = Math.max(...top.map(r => Math.max(r.a, r.b)), 0);
  const list = t => {
    const o = m.only[t], x = t === A ? 'a' : 'b', s = o.reduce((n, r) => n + r[x], 0), best = o.slice(0, ONLY), hi = best.length ? best[0][x] : 0;
    return `<section class="panel"><h2>Only in ${t}</h2><p class="lead2"><b>${int(o.length)}</b> ${o.length === 1 ? 'company' : 'companies'}, <b>${pct(s, 1)}</b> of the fund</p>` +
      (best.length ? `<table><thead><tr><th>Company</th><th class="num">Share of ${t}</th></tr></thead><tbody>${best.map(r => `<tr>${cell(r)}<td class="num">${pct(r[x])}${bar(r[x], hi, x)}</td></tr>`).join('')}</tbody></table>` +
        (o.length > best.length ? `<p class="note">The ${best.length} largest of ${int(o.length)}.</p>` : '') : `<p class="note">${t === A ? B : A} also holds every company in ${t}.</p>`) + '</section>';
  };
  const near = pairs.filter((q, k) => k !== i && [q.a, q.b].some(x => x === a || x === b)).slice(0, 12);
  const source = x => `<li><b>${x.t}</b> ${esc(x.name)}. Holdings as of <b>${day(x.f.asOf)}</b>, filed ${day(x.f.filed)}.` +
    (x.t !== x.src ? ` Filed under ${x.src}, another share class with the same portfolio.` : '') + ` ${completeness(x)}</li>`;
  const load = `#load=${A},${B}`;
  const body = `<p class="crumb"><a href="./">Fund comparisons</a></p>
<h1>${A} and ${B} overlap</h1>
<p class="lede">${esc(a.name)} and ${esc(b.name)} share <b>${share(v)}</b> by weight.</p>
<section class="gaps" aria-label="What to know first">${g.length ? `<ul>${g.map(x => `<li>${x}</li>`).join('')}</ul>` : '<p>No gaps found in these two filings.</p>'}</section>
<section class="panel hero">${ring(v)}
  <dl>
    <div><dt>In both funds</dt><dd>${int(m.both.length)}</dd><dd class="say">${pct(m.w[A], 1)} of ${A}, ${pct(m.w[B], 1)} of ${B}</dd></div>
    <div><dt>Only in ${A}</dt><dd>${int(m.only[A].length)}</dd><dd class="say">companies</dd></div>
    <div><dt>Only in ${B}</dt><dd>${int(m.only[B].length)}</dd><dd class="say">companies</dd></div>
    <div><dt>Filing dates</dt><dd class="dates">${A} ${day(a.f.asOf)}<br>${B} ${day(b.f.asOf)}</dd></div>
  </dl>
</section>
<section class="panel"><h2>Largest companies in both</h2>${top.length ? `
<div class="key"><span class="a">${A}</span><span class="b">${B}</span></div>
<table><thead><tr><th>Company</th><th class="num">Share of ${A}</th><th class="num">Share of ${B}</th></tr></thead><tbody>${top.map(r => `<tr>${cell(r)}<td class="num">${pct(r.a)}${bar(r.a, mx, 'a')}</td><td class="num">${pct(r.b)}${bar(r.b, mx, 'b')}</td></tr>`).join('')}</tbody></table>
<p class="note">Sorted by the two shares added together.${m.both.length > top.length ? ` The ${top.length} largest of ${int(m.both.length)}.` : ''}</p>` : `<p class="note">No company appears in both filings.</p>`}</section>
<div class="two">${list(A)}${list(B)}</div>
<section class="panel"><h2>Put in your own amounts</h2><p>The tool opens with ${A} and ${B} at $5,000 each. Change the amounts or add more funds.</p><p><a class="cta" href="../${load}">Open ${A} and ${B} in the tool</a></p></section>
<section class="panel"><h2>Filing details</h2><ul class="src">${[a, b].map(source).join('')}</ul>
<h3>How the overlap is measured</h3><p>For each company, take the smaller of its two weights, then add them up. Weights are measured against each fund's company stock. Companies are matched by the legal ID in the filing, then by ticker, then by full legal name. Share classes of one company count as one where the ID shows it. The shares in the tables are of the whole fund, as filed.</p>
<p>Source: SEC Form N-PORT. A fund reports its holdings some weeks after the date they describe, so both funds may hold something different today.</p></section>
${near.length ? `<section class="panel"><h2>More with ${A} or ${B}</h2><ul class="more">${near.map(link).join('')}</ul></section>` : ''}`;
  return shell({file:p.file, load, body,
    title:`${A} vs ${B} overlap: ${share(v)} by weight`,
    desc:`${A} and ${B} share ${share(v)} by weight and ${plural(m.both.length, 'company', 'companies')}. Read from every position in both SEC filings, dated ${day(a.f.asOf)} and ${day(b.f.asOf)}.`});
}
function link(p) { return `<li><a href="${p.file}">${p.a.t} and ${p.b.t}</a><b>${share(p.m.overlap)}</b></li>`; }

function index() {
  const by = new Map();
  pairs.forEach(p => { if (!by.has(p.a)) by.set(p.a, []); by.get(p.a).push(p); });
  const body = `<h1>Fund comparisons</h1>
<p class="lede">How much two funds overlap, by weight. Each figure comes from every position in both SEC filings.</p>
${[...by].map(([f, ps]) => `<section class="panel"><h2>${f.t}</h2><p class="note">${esc(f.name)}</p><ul class="more">${ps.map(link).join('')}</ul></section>`).join('\n')}
<p class="note">${pairs.length} pairs, chosen by fund size. The order is not a ranking. Filing dates are on each page.</p>`;
  return shell({file:'', body, title:'Fund overlap comparisons from SEC filings',
    desc:`Overlap by weight for ${pairs.length} pairs of large ETFs and mutual funds, from every position in each SEC filing.`});
}

/* ---------- write ---------- */
const dir = path.join(ROOT, 'compare');
fs.mkdirSync(dir, {recursive:true});
const files = new Map(pairs.map((p, i) => [p.file, page(p, i)]));
files.set('index.html', index());
/* a pair that is no longer built would keep serving old figures */
const gone = fs.readdirSync(dir).filter(f => f.endsWith('.html') && !files.has(f));
gone.forEach(f => fs.unlinkSync(path.join(dir, f)));
files.forEach((html, f) => fs.writeFileSync(path.join(dir, f), html));
const stamp = String(manifest.generated_at).slice(0, 10);
fs.writeFileSync(path.join(ROOT, 'sitemap.xml'), '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
  ['', 'compare/', ...pairs.map(p => 'compare/' + p.file)].map(u => `  <url><loc>${SITE}${u}</loc><lastmod>${stamp}</lastmod></url>`).join('\n') + '\n</urlset>\n');

const s = pairs.slice().sort((x, y) => x.m.overlap - y.m.overlap), at = q => s[Math.round((s.length - 1) * q)];
const say = p => p.a.t + '/' + p.b.t + ' ' + share(p.m.overlap);
console.log(pairs.length + ' pages, ' + new Set(pairs.flatMap(p => [p.a.t, p.b.t])).size + ' funds, ' + gone.length + ' old pages removed');
console.log('overlap: smallest ' + say(s[0]) + ', quarter ' + say(at(.25)) + ', middle ' + say(at(.5)) + ', three quarters ' + say(at(.75)) + ', largest ' + say(s[s.length - 1]));
console.log('pages with a gap notice: ' + pairs.filter(p => gaps(p).length).length);
Object.keys(left).forEach(k => console.log('left out, ' + k + ': ' + left[k].length + ' (' + left[k].slice(0, 6).join(' ') + ')'));
if (unsure.length) console.log('pairs left out, too many companies without an ID: ' + unsure.map(([i, k]) => funds[i].t + '/' + funds[k].t + ' (' + get(i, k).loose.pct.toFixed(1) + ' points)').join(', '));
if (process.argv.includes('--list')) console.log(pairs.map(say).join('\n'));

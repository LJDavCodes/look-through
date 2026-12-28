/* Runs the SHIPPED script block from index.html against a DOM stub,
   then compares its look-through output to an independently computed
   reference built straight from the source JSON. */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');  // repo root
const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');

/* ---- extract the real shipped script ---- */
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const code = scripts[scripts.length - 1];
if (!code || !code.includes('lookThrough')) {
  console.error('FATAL: could not extract shipped script'); process.exit(1);
}

/* ---- minimal DOM stub ---- */
const listeners = {};
function el(id) {
  return {
    id, value: '', innerHTML: '',
    classList: { add(){}, remove(){} },
    addEventListener(ev, fn) { listeners[id + ':' + ev] = fn; },
    click(){},
  };
}
const nodes = {};
global.document = {
  getElementById(id) { return nodes[id] || (nodes[id] = el(id)); },
  addEventListener(){},
};
global.window = {};
// the fund list and share-class list are separate data files, loaded as the page loads them
eval(fs.readFileSync(path.join(ROOT, 'data', 'known-funds.js'), 'utf8'));
eval(fs.readFileSync(path.join(ROOT, 'data', 'share-classes.js'), 'utf8'));
eval(fs.readFileSync(path.join(ROOT, 'data', 'commodity-funds.js'), 'utf8'));
for (const f of ['companies.js', 'logos.js', 'sectors.js', 'sector-overrides.js']) {
  eval(fs.readFileSync(path.join(ROOT, 'data', f), 'utf8'));
}
global.FileReader = function(){};

eval(code);
const LT = global.window.__LT__;
if (!LT) { console.error('FATAL: __LT__ not exposed'); process.exit(1); }

/* ---- independent reference ---- */
function referenceFund(csvPath) {
  // Deliberately re-implemented: find header by locating the 'Ticker' line,
  // then read named columns. No shared code with the tool.
  const text = fs.readFileSync(csvPath, 'utf8');
  const lines = text.split(/\r?\n/);
  let hr = -1;
  for (let i = 0; i < lines.length; i++) {
    if (/^Ticker,/.test(lines[i])) { hr = i; break; }
  }
  if (hr < 0) throw new Error('reference: no Ticker header in ' + csvPath);

  const splitCSV = (line) => {
    const out = []; let cur = '', q = false;
    for (let i = 0; i < line.length; i++) {
      const c = line[i];
      if (q) { if (c === '"') { if (line[i+1] === '"') { cur += '"'; i++; } else q = false; } else cur += c; }
      else if (c === '"') q = true;
      else if (c === ',') { out.push(cur); cur = ''; }
      else cur += c;
    }
    out.push(cur); return out;
  };

  const header = splitCSV(lines[hr]).map(s => s.trim());
  const ix = (name) => header.findIndex(h => h.toLowerCase() === name.toLowerCase());
  const iT = ix('Ticker'), iN = ix('Name'), iS = ix('Sector'),
        iA = ix('Asset Class');
  // iShares ships two layouts: 'Market Weight' on some funds, 'Weight (%)' on others.
  let iW = ix('Market Weight');
  if (iW < 0) iW = ix('Weight (%)');
  if (iT < 0 || iW < 0) {
    throw new Error('reference: missing columns in ' + path.basename(csvPath) +
                    ' — header was: ' + header.join('|'));
  }

  const eq = new Map(); let otherPct = 0;
  for (let r = hr + 1; r < lines.length; r++) {
    if (!lines[r].trim()) continue;
    const c = splitCSV(lines[r]);
    const t = (c[iT] || '').trim().toUpperCase();
    const w = parseFloat((c[iW] || '').replace(/,/g, ''));
    if (!isFinite(w)) continue;
    const cls = (c[iA] || '').trim();
    if (/^equity$/i.test(cls) && t && t !== '--') {
      eq.set(t, (eq.get(t) || 0) + w);          // same ticker can appear twice
    } else {
      otherPct += w;
    }
  }
  return { eq, otherPct, sectors: (() => {
      const m = new Map();
      for (let r = hr + 1; r < lines.length; r++) {
        if (!lines[r].trim()) continue;
        const c = splitCSV(lines[r]);
        const w = parseFloat((c[iW] || '').replace(/,/g, ''));
        const cls = (c[iA] || '').trim();
        const t = (c[iT] || '').trim().toUpperCase();
        if (!isFinite(w) || !/^equity$/i.test(cls) || !t || t === '--') continue;
        const s = (c[iS] || '').trim() || 'Unclassified';
        m.set(s, (m.get(s) || 0) + w);
      }
      return m;
    })() };
}

/* ---- the portfolio under test ---- */
const PORT = [
  { ticker: 'BROAD',  value: 40000 },
  { ticker: 'GROWTH', value: 25000 },
  { ticker: 'TECH',   value: 12000 },
  { ticker: 'NARROW', value: 8000  },
  { ticker: 'CO001',  value: 5000  },   // held directly, also inside the funds
];
const TOTAL = PORT.reduce((a, b) => a + b.value, 0);

/* ---- run the tool ---- */
const funds = {};
for (const p of PORT) {
  const f = path.join(ROOT, 'testfiles', p.ticker + '_holdings.csv');
  if (fs.existsSync(f)) {
    funds[p.ticker] = LT.readFund(fs.readFileSync(f, 'utf8'), p.ticker + '_holdings.csv');
  }
}
for (const [k, v] of Object.entries(funds)) {
  if (v.error) { console.error(`PARSE FAIL ${k}: ${v.error}`); process.exit(1); }
}

// CO001 has no file and is not on the known-fund list, so it is held directly by default.
const res = LT.lookThrough(PORT, funds, {});

/* ---- build the reference exposure ---- */
const refDollars = new Map();
let refNonEquity = 0;
for (const p of PORT) {
  const f = path.join(ROOT, 'testfiles', p.ticker + '_holdings.csv');
  if (!fs.existsSync(f)) {
    refDollars.set(p.ticker, (refDollars.get(p.ticker) || 0) + p.value);
    continue;
  }
  const ref = referenceFund(f);
  for (const [t, w] of ref.eq) {
    refDollars.set(t, (refDollars.get(t) || 0) + p.value * w / 100);
  }
  refNonEquity += p.value * ref.otherPct / 100;
  const accounted = [...ref.eq.values()].reduce((a, b) => a + b, 0) + ref.otherPct;
  if (100 - accounted > 0.5) refNonEquity += p.value * (100 - accounted) / 100;
}

/* ---- compare ---- */
let fails = 0, checked = 0, worst = 0, worstT = '';
const toolMap = new Map(res.companies.map(c => [c.ticker, c.dollars]));

const allTickers = new Set([...refDollars.keys(), ...toolMap.keys()]);
for (const t of allTickers) {
  const a = refDollars.get(t) || 0;
  const b = toolMap.get(t) || 0;
  checked++;
  const diff = Math.abs(a - b);
  if (diff > worst) { worst = diff; worstT = t; }
  if (diff > 0.51) {                      // half a dollar of rounding slack
    fails++;
    if (fails <= 8) console.log(`  MISMATCH ${t}: reference ${a.toFixed(2)} vs tool ${b.toFixed(2)}`);
  }
}

/* ---- the user's own list: read exactly, or refused with a reason. Never a smaller number. ---- */
{
  const one = (text, want) => {
    const r = LT.readPortfolio(text);
    const got = r.holdings.map(h => h.ticker + '=' + h.value).join(' ');
    if (got !== want || (!want && !r.problems.length)) {
      fails++; console.log(`PASTE TEST FAIL: ${JSON.stringify(text)} read as "${got}", wanted "${want}"`);
    }
  };
  one('VOO, 14000', 'VOO=14000');            one('VOO, 14,500', 'VOO=14500');
  one('VOO, 14,000', 'VOO=14000');           one('VOO $14,500', 'VOO=14500');
  one('VOO\t$1,250,300', 'VOO=1250300');     one('VOO\t$14,000.50', 'VOO=14000.5');
  one('"VOO","14,500.25"', 'VOO=14500.25');  one('brk/b: 500', 'BRK.B=500');
  one('VOO Vanguard index ETF 14,000', 'VOO=14000');
  one('$CASH 2,500', '$CASH=2500');          one('VOO,100\nVOO,50', 'VOO=150');
  for (const bad of ['VOO 14000 IRA 2055', 'VOO, 60%', 'VOO, 14,00', 'VOO 14k', 'VOO 50 shares', 'VOO, -500',
                     'VOO', 'cash, 5000', 'VOO 14 500', 'VOO ($500)', 'VOO 1.2.3']) one(bad, '');
  one('ticker,value\nVOO,14,500\nQQQ,"6,000"', 'VOO=14500 QQQ=6000');
  one('"Positions for account ...1"\n\n"Symbol","Description","Qty (Quantity)","Price","Mkt Val (Market Value)","Gain $"\n' +
      '"VOO","VANGUARD S&P 500","10","$500.00","$5,000.00","$1.00"\n"Cash & Cash Investments","--","--","--","$120.50","--"\n' +
      '"Account Total","--","--","--","$5,120.50","$1.00"', 'VOO=5000 $CASH=120.5');
  one('Account Number,Account Name,Symbol,Description,Quantity,Last Price,Last Price Change,Current Value,Today\'s Gain/Loss Dollar,Percent Of Account\n' +
      'X1,IRA,SPAXX**,HELD IN MONEY MARKET,,,,$250.10,,1%\nX1,IRA,FXAIX,FIDELITY 500,10,$200.00,+$1.00,"$2,000.00",+$5.00,9%\n' +
      'X1,IRA,Pending Activity,,,,,$20.00,,\n\n"The data and information"', 'SPAXX=250.1 FXAIX=2000');
  one('Account Number,Investment Name,Symbol,Shares,Share Price,Total Value,\n1,VANGUARD S&P 500 ETF,VOO,2,500,1000.00,\n\n' +
      'Account Number,Trade Date,Settlement Date,Transaction Type,Symbol,Shares,Share Price\n1,2026-01-02,2026-01-03,Buy,VTI,5,300', 'VOO=1000');
  one('Symbol,Quantity\nVOO,10', '');
  // cash is non-equity and is never counted as a fund
  const c = LT.lookThrough([{ ticker: '$CASH', value: 100 }], { $CASH: { cash: true, equities: [], equityPct: 0, otherPct: 100, totalPct: 100 } }, {});
  if (c.coverage.M !== 0 || c.noStock !== 100) { fails++; console.log('CASH TEST FAIL'); }
  // a fund that holds only funds was read, not seen through
  const t = LT.lookThrough([{ ticker: 'TDF', value: 100 }], { TDF: { equities: [], equityPct: 0, otherPct: 1, childPct: 99, childFunds: [{ name: 'x', pct: 99 }], totalPct: 100 } }, {});
  if (t.coverage.N !== 0 || t.coverage.X !== 0) { fails++; console.log('COVERAGE TEST FAIL: a fund of funds is not looked through'); }
}

/* ---- known funds are not companies; unknown tickers are held directly and labelled ---- */
{
  const r = LT.lookThrough([{ ticker: 'FXAIX', value: 10000 }, { ticker: 'AAPL', value: 5000 }], {}, {});
  const fundOk = !r.companies.some(c => c.ticker === 'FXAIX') &&
                 r.pending.some(p => p.ticker === 'FXAIX') &&
                 r.coverage.M === 1 && r.coverage.N === 0;
  const directOk = r.companies.some(c => c.ticker === 'AAPL' && c.via.direct) &&
                   r.direct.some(d => d.ticker === 'AAPL');
  if (!fundOk) { fails++; console.log('FUND TEST FAIL: FXAIX (known fund, no file) must be pending, not a company'); }
  if (!directOk) { fails++; console.log('FUND TEST FAIL: AAPL (not a known fund, no file) must be held directly'); }
  // the five-letter X rule: ZQKJX is not on the list, and must still be a fund awaiting its file
  const xr = LT.lookThrough([{ ticker: 'ZQKJX', value: 10000 }, { ticker: 'ZQKJY', value: 5000 }], {}, {});
  const xOk = xr.pending.some(p => p.ticker === 'ZQKJX') && !xr.companies.some(c => c.ticker === 'ZQKJX') &&
              xr.direct.some(d => d.ticker === 'ZQKJY');
  if (!xOk) { fails++; console.log('FUND TEST FAIL: unlisted five-letter ticker ending in X must be a fund (ZQKJX); ZQKJY must be held directly'); }
  console.log(`five-letter X rule test: ${xOk ? 'PASS' : 'FAIL'}`);
  console.log(`known-fund default test: ${fundOk && directOk ? 'PASS' : 'FAIL'}`);
}

/* ---- share classes: a known pair must never appear as two rows ---- */
const PAIR_CSV = [
  'Example Share Class Fund',
  'Fund Holdings as of,"Dec 19, 2026"',
  '',
  'Ticker,Name,Sector,Asset Class,Market Value,Weight (%)',
  'GOOGL,ALPHABET INC CLASS A,Communication,Equity,3000,3.00',
  'GOOG,ALPHABET INC CLASS C,Communication,Equity,2400,2.40',
  'BRK.B,BERKSHIRE HATHAWAY INC CLASS B,Financials,Equity,1500,1.50',
  'BRK.A,BERKSHIRE HATHAWAY INC CLASS A,Financials,Equity,900,0.90',
  'AAPL,APPLE INC,Information Technology,Equity,4000,4.00',
  'CASH,CASH,Cash,Cash,88200,88.20',
].join('\n');
const pairFund = LT.readFund(PAIR_CSV, 'PAIRFUND_holdings.csv');
let pairFails = 0;
if (pairFund.error) {
  pairFails++;
  console.log('PAIR TEST FAIL: could not read fixture: ' + pairFund.error);
} else {
  const pr = LT.lookThrough([{ ticker: 'PAIRFUND', value: 10000 }], { PAIRFUND: pairFund }, {});
  const tickers = pr.companies.map(c => c.ticker);
  for (const t of ['GOOGL', 'GOOG', 'BRK.A', 'BRK.B']) {
    if (tickers.includes(t)) {
      pairFails++;
      console.log('PAIR TEST FAIL: ' + t + ' appears as its own row');
    }
  }
  // 10,000 at 3.00 + 2.40 = 540; 10,000 at 1.50 + 0.90 = 240
  for (const [label, dollars] of [['GOOGL + GOOG', 540], ['BRK.A + BRK.B', 240]]) {
    const row = pr.companies.find(c => c.ticker === label);
    if (!row) {
      pairFails++;
      console.log('PAIR TEST FAIL: no merged row ' + label);
    } else if (Math.abs(row.dollars - dollars) > 0.01) {
      pairFails++;
      console.log(`PAIR TEST FAIL: ${label} is $${row.dollars.toFixed(2)}, expected $${dollars}`);
    }
  }
  console.log(`share-class roll-up test: ${pairFails === 0 ? 'PASS' : 'FAIL'} (${pr.companies.length} rows)`);
}
fails += pairFails;

console.log('');
console.log('=== LOOK-THROUGH VERIFICATION ===');
console.log(`portfolio                $${TOTAL.toLocaleString()}`);
console.log(`funds unwrapped          ${res.fundsUsed}`);
console.log(`distinct companies       ${res.companies.length}`);
console.log(`tickers compared         ${checked}`);
console.log(`mismatches (> $0.51)     ${fails}`);
console.log(`largest difference       $${worst.toFixed(4)} (${worstT})`);
console.log('');
console.log(`non-equity  tool $${res.nonEquity.toFixed(2)}  reference $${refNonEquity.toFixed(2)}  ` +
            `diff $${Math.abs(res.nonEquity - refNonEquity).toFixed(2)}`);

/* sum check: every dollar must be somewhere */
const sumCompanies = res.companies.reduce((a, b) => a + b.dollars, 0);
console.log(`dollars in companies     $${sumCompanies.toFixed(2)}`);
console.log(`+ non-equity             $${res.nonEquity.toFixed(2)}`);
console.log(`= $${(sumCompanies + res.nonEquity).toFixed(2)}  vs portfolio $${TOTAL}  ` +
            `(off by $${Math.abs(sumCompanies + res.nonEquity - TOTAL).toFixed(2)})`);

console.log('');
console.log('=== TOP 8 BY TRUE WEIGHT ===');
res.companies.slice(0, 8).forEach(c => {
  const via = Object.keys(c.via).filter(v => v !== 'direct');
  console.log(`  ${c.ticker.padEnd(6)} ${c.pct.toFixed(2).padStart(6)}%  $${Math.round(c.dollars).toLocaleString().padStart(8)}  via ${via.join(',') || 'direct'}`);
});

console.log('');
console.log('=== OVERLAP (what the tool is for) ===');
res.overlaps.slice(0, 6).forEach(c => {
  const via = Object.keys(c.via).filter(v => v !== 'direct');
  const parts = via.map(v => `${v} ${(c.via[v] / TOTAL * 100).toFixed(2)}%`).join(' + ');
  const biggest = Math.max(...via.map(v => c.via[v] / TOTAL * 100));
  console.log(`  ${c.ticker.padEnd(6)} combined ${c.pct.toFixed(2)}%  = ${parts}`);
  console.log(`         largest single fund shows only ${biggest.toFixed(2)}%`);
});

console.log('');
console.log(`top5 ${res.top5.toFixed(2)}%   HHI ${Math.round(res.hhi)}   leakage files ${res.leakage.length}`);
console.log('');
/* rows with neither legal ID nor ticker: one company under two spellings, and
   companies with nearly the same name that must stay apart */
{
  const {read, LT} = require('../pipeline/engine.js');
  const k = n => LT.companyKey(null, n, null);
  const same = [['KYOCERA CORPORATION', 'Kyocera Corp'], ['Otsuka Holdings Co., Ltd.', 'Otsuka Holdings Co Ltd'],
    ['BRAMBLES LIMITED', 'Brambles Ltd'], ['COLES GROUP LIMITED', 'Coles Group Ltd']];
  const apart = [['Otsuka Corp', 'Otsuka Holdings Co Ltd'], ['SoftBank Corp', 'SoftBank Group Corp'], ['Siemens AG', 'Siemens Ltd'],
    ['Heineken NV', 'Heineken Holding NV'], ['Toho Co Ltd', 'Toho Holdings Co Ltd'], ['Nomura Co Ltd', 'Nomura Holdings Inc'],
    ['Emaar Properties PJSC', 'Emaar Economic City'], ['Orica Limited', 'Old Republic International Corp']];
  const bad = same.filter(([a, b]) => k(a) !== k(b)).concat(apart.filter(([a, b]) => k(a) === k(b)));
  const pair = (a, b) => {
    const files = {}; [a, b].forEach(t => files[t] = LT.fromPipeline(JSON.parse(read('data/holdings/' + t + '.json')), t));
    const r = LT.lookThrough([{ticker:a, value:1}, {ticker:b, value:1}], files, {});
    r.fundRows = [{t:a}, {t:b}];
    return LT.pairs(r).shared(a, b);
  };
  const o = pair('VEA', 'IEFA');
  if (!(o > 74 && o < 82)) bad.push(['VEA/IEFA overlap', o.toFixed(1)]);   // 71.3 before names were matched
  bad.forEach(b => { fails++; console.log('  name matching: ' + b.join(' / ')); });
  console.log(`name matching: ${same.length + apart.length + 1 - bad.length} of ${same.length + apart.length + 1} right, VEA/IEFA ${o.toFixed(1)}%`);
}
/* the page's security policy names this exact script; a stale hash is a dead page */
try { console.log(require('child_process').execFileSync('node', [path.join(ROOT, 'scripts', 'csp.js')], {stdio:'pipe'}).toString().trim()); }
catch (e) { fails++; console.log(String(e.stderr).trim()); }

console.log(fails === 0 ? 'RESULT: PASS — tool matches independent reference' : `RESULT: FAIL — ${fails} mismatches`);
process.exit(fails === 0 ? 0 : 1);

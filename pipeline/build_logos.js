/* Writes data/logos.js: company marks for the badges, from the simple-icons
   package (icon files CC0; each mark still belongs to its owner).

   Usage: npm pack simple-icons && tar xzf simple-icons-*.tgz
          node pipeline/build_logos.js <path to the unpacked "package" folder>

   The list is by hand. Matching on names alone gave Stryker, Lumen, Kirby, CTS
   and Icon the marks of unrelated projects, and Rolls-Royce the car maker's.
   Left out: any mark with a licence of its own, any owner that publishes usage
   rules (Apple, Meta, Netflix, Visa and others), and any doubtful match. A
   company not listed keeps its initials. Check the source before adding one. */
const fs = require('fs'), path = require('path');
const PKG = process.argv[2];
if (!PKG) { console.error('give the path to the simple-icons package'); process.exit(2); }

/* ticker: [slug, how the company's name starts]. The name must agree too,
   because tickers repeat across countries. */
const PICK = {
  NVDA:['nvidia','NVIDIA'], ABBV:['abbvie','ABBVIE'], KO:['cocacola','COCACOLA'], INTC:['intel','INTEL'],
  BAC:['bankofamerica','BANKOFAMERICA'], TSLA:['tesla','TESLA'], CSCO:['cisco','CISCO'], MRK:['merck','MERCK&CO'],
  PLTR:['palantir','PALANTIR'], BA:['boeing','BOEING'], CAT:['caterpillar','CATERPILLAR'], WFC:['wellsfargo','WELLSFARGO'],
  MCD:['mcdonalds','MCDONALD'], DASH:['doordash','DOORDASH'], QCOM:['qualcomm','QUALCOMM'], AXP:['americanexpress','AMERICANEXPRESS'],
  ABNB:['airbnb','AIRBNB'], FDX:['fedex','FEDEX'], MMM:['3m','3M'], FTNT:['fortinet','FORTINET'], TGT:['target','TARGET'],
  ROK:['rockwellautomation','ROCKWELL'], FFIV:['f5','F5'], UAL:['unitedairlines','UNITEDAIRLINES'], NKE:['nike','NIKE'],
  T:['atandt','AT&T'], TTWO:['taketwointeractivesoftware','TAKETWO'], GM:['generalmotors','GENERALMOTORS'], AZO:['autozone','AUTOZONE'],
  LUV:['southwestairlines','SOUTHWEST'], FOXA:['fox','FOX'], PAYX:['paychex','PAYCHEX'], COIN:['coinbase','COINBASE'],
  AKAM:['akamai','AKAMAI'], MDB:['mongodb','MONGODB'], SHEL:['shell','SHELL'], DT:['dynatrace','DYNATRACE'], SIE:['siemens','SIEMENSAG'],
  SAP:['sap','SAP'], NTNX:['nutanix','NUTANIX'], '6501':['hitachi','HITACHI'], LYFT:['lyft','LYFT'], '2454':['mediatek','MEDIATEK'],
  NYT:['newyorktimes','NEWYORKTIMES'], M:['macys','MACY'], AAL:['americanairlines','AMERICANAIRLINES'], SONY:['sony','SONY'],
  ETSY:['etsy','ETSY'], NGG:['nationalgrid','NATIONALGRID'], Z:['zillow','ZILLOW'], YETI:['yeti','YETI'], WU:['westernunion','WESTERNUNION'],
  RACE:['ferrarinv','FERRARI'], ABBN:['abb','ABB'], BCS:['barclays','BARCLAYS'], UPWK:['upwork','UPWORK'], 'BT/A':['bt','BTGROUP'],
  '6701':['nec','NEC'], RNO:['renault','RENAULT'], PAYO:['payoneer','PAYONEER'], ADS:['adidas','ADIDAS'], CA:['carrefour','CARREFOUR'],
  UAA:['underarmour','UNDERARMOUR'], SONO:['sonos','SONOS'], '7270':['subaru','SUBARU'], ZAL:['zalando','ZALANDO'], '000270':['kia','KIA'],
  SGE:['sage','SAGE'], COUR:['coursera','COURSERA'], BIDU:['baidu','BAIDU'], PSO:['pearson','PEARSON'], ARLO:['arlo','ARLO'],
  TCOM:['tripdotcom','TRIPCOM'], '3690':['meituan','MEITUAN'], STUB:['stubhub','STUBHUB'], UI:['ubiquiti','UBIQUITI']
};

let data = JSON.parse(fs.readFileSync(path.join(PKG, 'data', 'simple-icons.json'), 'utf8'));
data = new Map((data.icons || data).map(x => [x.slug, x]));
const out = {}, skipped = [];
for (const [t, [slug, start]] of Object.entries(PICK)) {
  const icon = data.get(slug), file = path.join(PKG, 'icons', slug + '.svg');
  /* a mark removed upstream, or given terms since, drops out on the next run */
  if (!icon || icon.license || icon.guidelines || !fs.existsSync(file)) { skipped.push(t); continue; }
  const d = fs.readFileSync(file, 'utf8').match(/ d="([^"]+)"/);
  if (d && /^[MmLlHhVvCcSsQqTtAaZz0-9 ,.\-+e]+$/.test(d[1])) out[t] = [start, d[1]]; else skipped.push(t);
}
fs.writeFileSync(path.join(__dirname, '..', 'data', 'logos.js'),
  '/* Built by pipeline/build_logos.js from simple-icons. Marks belong to their owners. */\nvar LOGOS=' + JSON.stringify(out) + ';\n');
console.log(Object.keys(out).length + ' logos, skipped: ' + (skipped.join(' ') || 'none'));

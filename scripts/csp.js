/* The content security policy names the page's own script by its hash, so an
   edited script does not run until the hash is refreshed.
     node scripts/csp.js          check, exit 1 when stale
     node scripts/csp.js --write  refresh it after editing the script in index.html */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const file = path.resolve(__dirname, '..', 'index.html');
const html = fs.readFileSync(file, 'utf8');
const code = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const want = code.map(c => "'sha256-" + crypto.createHash('sha256').update(c).digest('base64') + "'").join(' ');
const re = /(script-src 'self' )('sha256-[^']*'(?: 'sha256-[^']*')*)/;
const have = (html.match(re) || [])[2];
if (!have) { console.error('FAIL  index.html has no script hash in its content security policy'); process.exit(1); }
if (have === want) console.log('ok    script hash matches the content security policy');
else if (process.argv.includes('--write')) { fs.writeFileSync(file, html.replace(re, (m, a) => a + want)); console.log('script hash refreshed'); }
else { console.error('FAIL  the script changed, so browsers will block it. Run: node scripts/csp.js --write'); process.exit(1); }

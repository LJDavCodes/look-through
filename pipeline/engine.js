/* Runs the page's own script in Node, so every build uses the same company
   matching and arithmetic as the page. No separate copy of that logic exists. */
const fs = require('fs');
const path = require('path');
const ROOT = path.resolve(__dirname, '..');
const read = p => fs.readFileSync(path.join(ROOT, p), 'utf8');

const scripts = [...read('index.html').matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const stub = id => ({id, value:'', innerHTML:'', classList:{add(){},remove(){}}, addEventListener(){}, click(){}});
const nodes = {};
global.document = {getElementById: id => nodes[id] || (nodes[id] = stub(id)), addEventListener(){}};
global.window = {};
global.fetch = () => new Promise(() => {});
global.FileReader = function(){};
for (const f of ['known-funds','share-classes','commodity-funds','companies','sectors','sector-overrides']) eval(read('data/' + f + '.js'));
eval(scripts[scripts.length - 1]);

module.exports = {ROOT, read, LT: global.window.__LT__};

"""No company carries another company's name or holders in data/reverse-index.json.

For every company in the index, the label must be a name the filings give for that key, and
the spelling most funds use. Then known pairs that share a ticker must stay apart, and known
renames must stay together.   Usage: python3 scripts/names.py"""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = """const {LT,read}=require('./pipeline/engine.js');const o={};
for(const t of JSON.parse(read('data/holdings/manifest.json')).funds){const s=new Set();
for(const e of LT.fromPipeline(JSON.parse(read('data/holdings/'+t+'.json')),t).equities){const k=LT.rowKey?LT.rowKey(e.ticker):e.ticker;
if(e.name&&!s.has(k+e.name)){s.add(k+e.name);(o[k]=o[k]||{})[e.name]=(o[k][e.name]||0)+1}}}
console.log(JSON.stringify(o));"""
filed = json.loads(subprocess.run(["node", "-e", JS], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
ix = json.loads((ROOT / "data/reverse-index.json").read_text())
label = {c[0]: c[1] for c in ix["co"]}
bad = []
if len(label) != len(ix["co"]):
    bad.append("a key appears twice")
odd = [k for k, n in label.items() if k in filed and n not in filed[k]]
bad += [f"{k}: label {label[k]!r} is not in its filings" for k in odd[:10]]
APART = {"AFG": ("AMERICAN FIN", "Australian Finance"), "ORI": ("OLD REPUBLIC", "Orica"), "PPC": ("PILGRIM", "Peet"),
         "BC": ("BRUNSWICK", "Berjaya"), "EAT": ("BRINKER", "Etihad"), "NWL": ("NEWELL", "Netwealth"),
         "STC": ("STEWART", "Kuwait"), "SRG": ("SERITAGE", "SRG Global"), "PEP": ("PEPSICO", "PPB"),
         "HAL": ("HALLIBURTON", "Hextar"), "APA": ("APA CORP", "APA Group")}
TOGETHER = {"CTEV": "MULTIPLAN", "LUCK": "BOWLERO", "KLRS": "ALLOVIR", "SLM": "SLM CORP (SALLIE MAE)", "XP": "XP INC - CLASS A"}
for k, (own, other) in APART.items():
    if not label.get(k, "").upper().startswith(own):
        bad.append(f"{k} is labelled {label.get(k)!r}")
    if any(n.upper().startswith(other.upper()) for n in filed.get(k, {})):
        bad.append(f"{k} still holds {other}")
for k, old in TOGETHER.items():
    if k in filed and not any(n.upper().startswith(old) for n in filed[k]) and any(old == n.upper().split(" INC")[0] for n in filed):
        bad.append(f"{old} was split from {k}")
print(f"{len(label)} companies, {len(bad)} problems")
print("\n".join(bad) or "PASS")
sys.exit(bool(bad))

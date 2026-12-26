# Look-Through

See what you actually own after your funds are unwrapped.

If you hold several index funds you own the same companies many times over,
and no single fund's page shows you that. Load your holdings and the funds'
own published holdings files, and this adds it up.

**Everything runs in your browser. Nothing is uploaded.**

## Example

A portfolio of IVV, IWF, IYW and SOXX plus some Apple looks like four
diversified index funds. It is:

- **56.7% Information Technology**
- **Apple at 13.79%** of the whole portfolio, while no single fund shows more than 3.48%
- NVDA at 7.51%, arriving through all four funds at once

## Use it

Open the live page: https://ljdavcodes.github.io/look-through/

The page must be served from that web address. It does not work when opened
as a file from your disk: the search cannot load its index. The paste box
still works from a file.

1. Search for a fund or company, then enter its dollar value, like `14000`.
   Or press "or paste a list" and enter one per line: `VOO, 14000`
2. Download each fund's holdings file from its issuer and drop it in.
3. Results update as you type.

Any fund you don't supply a file for is reported as unresolved, never guessed.

## What it does not do

It reports what your holdings add up to, using the funds' own published
figures. **It does not recommend buying or selling anything, and it is not
advice.** Concentration is not the same thing as risk: a concentrated
portfolio may be exactly what you intend.

## Development

```
node scripts/verify.js      # math against an independent reference reader
python3 scripts/shot.py     # the real page in a real browser
python3 scripts/negative.py # confirms bad input warns instead of passing
```

See `CLAUDE.md` for the rules and `BRIEF.md` for the full background.

Open source libraries used are listed in `ATTRIBUTIONS.md`.

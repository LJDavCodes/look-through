# Truefolio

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

Open the live page: https://ljdavcodes.github.io/truefolio/

The page must be served from that web address. It does not work when opened
as a file from your disk: the search cannot load its index. The paste box
still works from a file.

1. Search for a fund or company, then enter its dollar value, like `14000`.
   Or press "or paste a list" and enter one per line: `VOO, 14000`
2. Results update as you type.

514 fund portfolios were covered on December 28, 2026, under 1,998 tickers.
Those two numbers measure different things. One portfolio often sells under
several tickers, one per share class: VOO and VFIAX hold the same stocks and
differ in fee. So 514 counts separate sets of holdings, and 1,998 counts what
you are able to type. The live count is under How it works.

Of the 514, 378 hold company stock directly and are split into companies. The
rest are mostly bond, target-date and commodity funds. The page recognizes and
labels them, with no companies listed. Holdings come from each fund's own SEC
Form N-PORT filing, and most portfolios need no files at all. For a fund that is not
covered, drop in its holdings file and it will be read. Note that most issuers
do not publish one: of the large issuers, only iShares offers a holdings CSV
on its fund pages.

A fund that is neither covered nor supplied is reported as unresolved, never
guessed from its name.

## What it does not do

It reports what your holdings add up to, using the funds' own published
figures. Vanguard Target Retirement and LifeStrategy funds are split through the filings of
the funds inside them. Any other fund that holds funds is reported as not unwrapped, with their child
funds named, rather than counted as if the child funds were companies. **It does not recommend buying or selling anything, and it is not
advice.** Concentration is not the same thing as risk: a concentrated
portfolio may be exactly what you intend.

## Development

```
node scripts/verify.js      # math against an independent reference reader
python3 scripts/shot.py     # the real page in a real browser, uploaded files
python3 scripts/served.py   # the page over HTTP, against the committed data
python3 scripts/negative.py # confirms bad input warns instead of passing
```

`shot.py` loads the page from disk, so it cannot reach the fund data; use
`served.py` for anything that depends on it.

See `CLAUDE.md` for the rules and `BRIEF.md` for the full background.

Open source libraries used are listed in `ATTRIBUTIONS.md`.

# Truefolio — project brief

A browser-only tool that unwraps ETFs into the companies you actually own,
then shows what those companies are. No server, no account, no data leaves
the browser.

## Status

**Built and verified:** the look-through engine and page (`index.html`).
**Not built:** the fundamentals layer (needs sec.gov, blocked in the session
where this was written).

## The one-line pitch

Every research site starts with "enter a ticker", which assumes you already
know what to look up. This starts with what you own, which most people have
never actually seen.

Worked example from the verified test run. A portfolio of IVV, IWF, IYW and
SOXX plus some Apple looks like four diversified index funds. It is:

- **56.7% Information Technology**
- **Apple 13.79%** of the whole portfolio, while no single fund shows more than 3.48%
- NVDA 7.51%, arriving through all four funds at once

That gap between 3.48% and 13.79% is the product.

## Architecture (settled, with reasons)

**Browser-only for anything touching the user's holdings.** Their portfolio
never leaves the page. This is not just a privacy nicety; it removes servers,
accounts, hosting and a database from the project entirely.

**Fundamentals are pre-computed, never fetched live.** A scheduled job runs
the Python, writes static JSON, and the page reads it. Fundamentals change
quarterly, so a nightly rebuild is more current than the data is. This is what
makes a research site possible with no backend.

**Do not fetch prices in v1.** Checked and rejected:
- Stooq: every URL now returns a JavaScript proof-of-work browser check, the
  old CSV endpoint 404s, and its licence forbids redistribution.
- data.sec.gov: explicitly does not support CORS, so no browser can call it.
- Alpha Vantage, Twelve Data, Finnhub, FMP, Massive, Marketstack: all send
  CORS headers and work from browser fetch, but all require a key.

The overlap and concentration analysis needs no prices at all. Only the
volatility section would, and volatility is the one number every free site
already shows.

## Dependencies and licences

| Library | Stars | Licence | Use |
|---|---|---|---|
| `dgunning/edgartools` | 2,990 | MIT | XBRL financials from SEC EDGAR |
| `JerBouma/FinanceToolkit` | 5,655 | MIT | 1,400+ ratios and valuation metrics |
| `JerBouma/FinanceDatabase` | 9,756 | MIT | 300,000+ symbols, sector/industry |

MIT permits commercial use, modification and closed source. Keep the copyright
notices. Add an attributions file.

**Do not use OpenBB.** GitHub reports its licence as NOASSERTION; it is AGPL,
whose network clause requires publishing your entire source if you run it as a
website. It is also a 76,794-star competitor doing exactly this.

## Next job: the fundamentals pipeline

Write `pipeline/build.py`, run as a scheduled GitHub Action:

1. Read the set of tickers appearing in common ETF holdings plus a direct list.
   Do **not** try to cover the whole market; a few hundred names is the job.
2. `edgartools` → XBRL facts per company.
3. `financetoolkit` → metrics.
4. Write one small JSON per ticker into `data/`, plus a manifest.
5. Commit the output. The site is static and reads it.

`set_identity()` must be called before any EDGAR request; the SEC requires a
contact string in the User-Agent and will throttle without one.

Scope the metrics tightly. Revenue, margin, growth, a valuation multiple and
a leverage figure answer "what is this company" for someone who just found out
they own it. A 1,400-metric dump does not.

## Things already found the hard way

**iShares ships two different header layouts.** Some funds use `Market Weight`
with a `Type` column; others use `Weight (%)` with no `Type`. A parser matching
only one silently drops funds. Both are handled; keep it that way when adding
Vanguard and State Street.

**Filename ticker guessing is unreliable and was a real bug.** `IVV_holdings.csv`
parsed as ticker `IVV_HO`, because `\b` treats underscore as a word character.
Every fund then failed to match, the page reported zero funds unwrapped and
still displayed a green "Everything resolved". Fixed three ways: tokenise on
non-alphanumerics, let the user edit the ticker per file, and report any file
that matched no holding as a loud warning. **Keep all three.** The failure mode
to design against is not an error message, it is a confident wrong answer.

**Issuer weights do not sum to exactly 100%.** IVV's published weights sum to
100.04%, IWF's to 99.96%, because 505 holdings are each rounded to two decimals.
On a $90,000 portfolio that is a $6 reconciliation difference. It is the
issuer's rounding, not a bug. The tool flags only deviations above 3%, which is
the right threshold; a partial or truncated download is what that catch is for.

**Funds hold cash, bonds and futures.** These must never be attributed to a
company. They are tracked separately and reported as a dollar figure, so the
percentages honestly describe the equity portion.

## Rules to hold

**It measures. It never recommends.** "You hold 31% semiconductors across four
funds" is information. "You should trim semis" is investment advice, and this
is being built by someone heading into a licensed industry. No buy/sell
language, no scores that function as verdicts, no "overweight/underweight"
framing.

**Gaps go above the numbers, not below them.** Unreadable files, unmatched
files, non-equity holdings and skipped lines are rendered before the results.
A look-through is only as complete as the files behind it, and a user who does
not know what is missing is worse off than one who got no answer.

**Never guess a holding.** A fund with no file supplied is reported as
unresolved, not estimated from its name.

## Testing

`scripts/verify.js` extracts the shipped `<script>` block from `index.html` and
runs it against an independently written reference reader, comparing every
company's dollar exposure. Current result: **744 companies, 0 mismatches,
largest difference $0.0000**.

This matters because an earlier project's batch test checked whether results
looked *plausible* rather than whether they were *right*, and passed 160 files
while three were badly wrong. The reference must stay independently written.

`scripts/shot.py` drives the real page in Chromium, uploading real files through
the actual file input. It is what caught the ticker bug, which no unit test saw.
`scripts/negative.py` confirms a mismatched file produces a warning rather than
a false success. Keep both; the browser path is where the real bugs live.

Test data is generated by `scripts/mkfiles.py` from genuine iShares holdings,
reproducing the issuer's real preamble, column names, percent-scale weights and
`--` nulls.

## Holdings source — decided 2026-12-25

The tool originally asked the user to download a holdings file from the issuer
for every fund they own. That step is being replaced as the default.

**Why it had to change.** Two findings, both checked rather than assumed:

1. The interface audit found that **no competitor asks users to download a
   holdings file per fund.** Every one resolves fund holdings itself. There is
   no precedent to borrow and no published drop-off data, because nobody ships
   this step.
2. Checking the issuer sites directly explains why. Only iShares publishes a
   downloadable holdings CSV. State Street gates holdings behind a terms
   agreement that requires declaring an investor type. Vanguard publishes no
   holdings file on its investor fund pages at all. The step was not merely
   high-friction; for two of the three largest issuers it was impossible.

**What replaces it: SEC Form N-PORT, via the pipeline.**

Every registered mutual fund and ETF files Form NPORT-P with the SEC monthly,
disclosing its complete portfolio. It is the same source the more careful
competitors use — Investatis states "All holdings derive from official U.S. SEC
Form N-PORT and Form N-CEN filings."

`edgartools`, already a dependency for fundamentals, parses it:

```python
from edgar import Fund
fund = Fund("VOO")              # ticker, series ID or class ID
portfolio = fund.get_portfolio()  # latest holdings
```

So fund holdings come from the same nightly job as fundamentals, ship as static
JSON, and the user supplies nothing.

**The trade-off is freshness, and it must be disclosed, not hidden.** N-PORT is
a filing, not a daily feed, and carries a lag that issuer files do not.
Morningstar's own disclosure on comparable data reads: "It is possible that a
fund's portfolio could be up to eight months old at the time of publication."

**Measured 2026-12-25 on EDGAR, and the answer is not uniform.**

Vanguard Index Funds (CIK 0000036405), accession 0000036405-26-000663, the
filing covering the total stock market fund whose share classes include VTI:

    Filing date        2026-11-27
    Period of report   2026-09-30
    Age on 2026-12-25  86 days

VOO (series VANGUARD 500 INDEX FUND, same trust, read 2026-12-25 through
edgartools 6.7.0): filing date 2026-11-27, period 2026-09-30, age 86 days,
58 days from period end to filing. The accession number for this filing was
not recorded.

So Vanguard's most recent *public* holdings were a quarter-end, almost three
months old. The form is titled "Monthly Portfolio Investments Report", but the
latest publicly available period was not a month-end. Do not read the form's
name as a freshness guarantee.

iShares, Inc. (CIK 0000930667) filed NPORT-P on 2026-12-23, 2026-11-23 and
2026-10-23 — a monthly cadence. The period of report on those was not opened
and is **unconfirmed**; check it before relying on iShares being fresher.

**What this means for the design.** Freshness varies by filer, so the tool
cannot state one. Every fund must carry its own as-of date taken from its
filing, shown next to its figures, and the page must flag when the dates across
a portfolio differ materially — a portfolio mixing 86-day-old and 25-day-old
holdings is being compared across different moments, and the user should know.
This is what Investatis does: "SEC Form N-PORT: VOO (2026-06-30) QQQM
(2026-05-31) SCHD (2026-05-31)".

An 86-day lag is also a real argument for keeping the user-file path prominent
rather than hiding it. Someone who wants current holdings for an iShares fund
can still supply the issuer CSV.

**Both paths stay.** Pipeline-supplied holdings become the default so the tool
works with zero effort. User-supplied files remain supported for funds the
pipeline does not cover and for anyone who wants data fresher than the last
filing. The existing parser is not wasted; it stops being a requirement.

**Rules that do not change.** Every fund shows its own as-of date, from the
filing. A fund the pipeline has no holdings for is reported as unresolved, never
estimated. The coverage line still states what share of the portfolio was looked
through. Nothing about the user's holdings is uploaded: the pipeline publishes
fund data, and the join still happens in the browser.

## First real pipeline run — 2026-12-25

Run on GitHub Actions (`probe-holdings.yml`, run 51863436417) against the
author's own three-fund portfolio. Built 3, failed 0. edgartools 6.8.0 with
pyarrow 26.0.1, so the `<27` ceiling held.

    TICKER   AS OF        HOLDINGS  SERIES NAME
    QQQM     2026-08-31        102  Invesco NASDAQ 100 ETF
    VOO      2026-09-30        505  VANGUARD 500 INDEX FUND
    VXUS     2026-10-31       8824  VANGUARD TOTAL INTERNATIONAL STOCK IND

**Three funds, three different as-of dates.** On the run date that is 116, 86
and 55 days old, spanning 61 days between the oldest and newest. This is not an
edge case; it is what an ordinary three-fund portfolio looks like. The page
cannot state one freshness figure, and the per-fund date cannot be a footnote.
A combined weight computed across these three is a measurement taken at three
different moments, and the user has to be told that.

**For QQQM the user-file route is far fresher than the pipeline.** Invesco
publishes a daily holdings export; N-PORT gives 2026-08-31. That is the
strongest argument yet for keeping both paths and making the file upload
visible rather than hiding it behind the pipeline.

**Non-equity categories are wider than DE and STIV.** VXUS returned EP (54),
DFE (144) and DBT (3) alongside DE (60) and STIV (2). The pipeline excludes
them correctly, because it counts only `EC` as a holding rather than
blacklisting known non-equity codes — the right way round. Keep it that way:
an allow-list of one code cannot be surprised by a category nobody has seen.
Do not switch to excluding named categories.

**Series names resolve.** `general_info.series_name` gives real fund names, so
the "ETF Shares" problem from the first probe is gone.

## Fund universe — how it is chosen, 2026-12-26

**The problem.** The SEC's ticker-to-series file carries no popularity signal,
so there is nothing in it to rank by. Ranking issuers by how many funds they
run is a bad proxy: of 6,072 ETF-like tickers across 268 issuers, the second
largest by fund count has 334 funds and is not a household name. Plenty of
issuers ship hundreds of niche products nobody holds.

**The source.** The SEC publishes N-PORT as a quarterly structured dataset
(`2026q3_nport.zip`, 462 MB). Its `FUND_REPORTED_INFO.tsv` is 4.5 MB and
carries `SERIES_ID` and `NET_ASSETS` for all 13,200 series. Ranking by net
assets is objective, comes from the filings, and needs no third-party AUM
table to scrape or cite. `pipeline/make_universe.py` reads only that table;
the 952 MB holdings table in the same archive is never extracted.

**One file per series, not per ticker.** Share classes of a series hold the
same portfolio. VTI and VTSAX were storing the same 3,517 holdings twice, VXUS
and VTIAX the same 8,824. The build now stores each portfolio once and
`pipeline/series_aliases.json` points every other class at it: 514 files cover
1,998 tickers.

**Nothing that works is dropped.** Every ticker already in `funds.txt` is kept
whatever its rank. This earned itself immediately: 14 kept tickers fell outside
the top 500, including **SPY** — it files no N-PORT, so it has no net-assets
row to rank by, and a pure ranking would have silently dropped one of the most
widely held ETFs there is. GLD, MDY and SPLG are in the same position.

**Result:** 514 series, **269,920 equity rows**, 29 MB, 438 ok / 74 no company
stock / 2 not covered / 0 errors. Search index: 12,101 companies.

That build's own log says 282,766 rows, and it was counting three files that
should not have been there: VOO, VTI and VXUS became share-class aliases and
stopped being written, but the copies from the 84-fund build were still on
disk, so the size report and the guard both counted them. 505 + 3,517 + 8,824
is exactly the 12,846-row difference. The build now prunes anything the
manifest does not list before it reports or guards, so the figures it prints
describe what it actually built. Prefer 269,920.

To widen it, re-run `make-universe.yml` with a larger count. Expect the size
guard to need a reason; that is the point of it.

## Stored shape: non-equity is totals, not rows

The pipeline once stored every non-equity position. At 84 funds that was
**86,187 bond and cash rows against 82,686 equity rows** — more than half the
bytes, for data nothing read one by one. IUSB alone carried 18,368 rows to
produce a single figure. The page uses one percentage and a per-category
breakdown, both aggregates.

`non_equity` is now `count`, `value_usd`, `pct_value` and a `by_category` map
of the same three. This halved the store before the universe grew, which is
most of why 6× the funds cost only 3.5× the bytes.

The page still reads the old row shape when present, so data and code can be
updated in either order. Verified identical on BND, IUSB, VOO and VXUS before
committing.

**Do not reintroduce per-row non-equity storage** without a feature that reads
it. Naming individual bond positions is not something the page does or has been
asked for.

## The size guard, and its door

`pipeline/guard_holdings.py` refuses a commit when total size moves more than
50%, the fund count falls, or more than a quarter of funds fail to read. It has
fired twice in anger and was right both times: dropping non-equity rows (53%
down) and expanding the universe (250% up).

The fix for a deliberate change is **a stated reason**, not a higher limit. The
reason is printed into the run log, so a build that skipped the size check
always carries its justification. The waiver is narrow and tested: with a
reason supplied, a build that also drops a fund still fails.

## Fund-of-funds: child funds were being counted as companies

**The bug.** A fund that holds other funds lists them where companies would be.
In an N-PORT filing a child fund carries an LEI and a name and no ticker:

    {"lei": "HJ2RZRUQEVF2A5SPRB21",
     "name": "Vanguard Morningstar Total Stock Market Index Fund",
     "ticker": null, "pct_value": 54.61}

The page turned each one into a company. A VTTSX holder was told they held
**"4 companies, top four 99.4%"** with a **"Concentration index 4,350"**, one
of them a bond fund counted as company stock. VTTSX holds thousands of
companies and is about as diversified as a portfolio gets, so the page
reported close to the opposite of the truth with no warning. This is the
second confident wrong answer in this project, after the ticker bug.

It was not only the 56 wholesale fund-of-funds. **VNQ holds 140 companies and
14.61% of Vanguard Real Estate II Index Fund**, and that sister fund was
showing as the holder's third largest company. Partial contamination is harder
to notice than the wholesale case.

**Where the weight goes.** Child-fund weight is its own bucket. It is not
company stock. It is also **not non-equity**: calling it non-equity would
describe VNQ's 14.61% as cash or bonds. It is equity the tool cannot see
through. It stays inside `totalPct` so it is not mistaken for weight the
filing failed to account for, which the page reports as non-equity, and it
renders above the numbers like a missing file.

**Detection: no ticker AND a fund-like name.** Checked against all 514
committed funds. Every plain equity fund scores 0.0% (VTSAX, VFIAX, QQQM, SPY,
FXAIX, VGT, SCHD, VYM) and every flagged row is a real fund, including the
ones that look like false positives: VNQ 14.61% Vanguard Real Estate II Index
Fund, DFSTX 7.81% The DFA Investment Trust Company, FADMX 15.37% Fidelity
Hanover Street Trust. Requiring a **null ticker** is what keeps fund-sounding
companies out, because a REIT called "...Realty Trust" has a ticker and a
child fund does not. Do not loosen that half of the rule.

An uploaded issuer file cannot produce this bug: a row only becomes a company
if it has a ticker, so a child fund already falls into non-equity there. That
is still the wrong bucket, and it is left alone rather than risk the verified
fixture result.

`scripts/served.py` asserts all of it, including the two exact strings the bug
produced.

## Can a fund-of-funds be unwrapped? Measured 2026-12-26

The join key exists: `FUND_REPORTED_INFO.tsv` in the quarterly N-PORT dataset
carries `SERIES_ID` and `SERIES_LEI` together. Chaining it with
`company_tickers_mf.json` (ticker -> seriesId) gives LEI -> a ticker we hold.
13,159 LEIs map; 329 reach a file we hold.

That is not enough on its own: 50 of 56 fund-of-funds still have 20% or more
of their weight unresolved. The reason splits three ways, and they need
different answers.

**1. The child files N-PORT but has no ticker. Fixable, and worth it.**
57 rows, 1,575 weight points. The largest single unresolved child in the whole
universe is *Vanguard Morningstar Total Stock Market Index Fund* at 538 points,
with *Vanguard Total International Stock Index Fund* at 360. Their LEIs *are*
series LEIs, so the funds file N-PORT; they simply have no entry in the SEC
ticker file, because they are internal classes held inside other Vanguard
funds rather than sold to the public.

The universe is built from tickers, so a fund with no ticker can never enter
it however far the ranking is extended. **Unwrapping these means building by
`SERIES_ID`, not by ticker.** That is a bounded change: it would unwrap the
Vanguard target-date and LifeStrategy families, which already resolve between
8.4% and 51.6% and whose entire remainder is a handful of these classes:
VTINX, VTWNX, VTTVX, VTHRX, VSMGX, VTTHX, VFORX, VASGX, VTIVX, VFIFX, VTTSX,
VLXVX, VFFVX. Those are among the most widely held funds in US retirement
accounts.

**2. The child is reported at the registrant level. Not fixable.**
298 rows, 1,664 weight points, and almost all of it is Fidelity: *Fidelity
Salem Street Trust* 564 points, *Fidelity Concord Street Trust* 383, *Fidelity
Investment Trust* 243, plus *MASTER INVESTMENT PORTFOLIO* 100. These LEIs are
not series LEIs at all. They name an umbrella trust holding dozens of series,
so there is no single portfolio to resolve to, however many funds get built.
The Fidelity Freedom funds (FFFEX, FDTKX, FCTKX, FFFFX, FFFGX, FFFHX, FFPCX)
are unwrappable for this reason and will stay that way. Reporting them as not
unwrapped, with their children named, is the permanent answer, not a stopgap.

**3. The child carries no LEI at all.** 240 rows, 1,164 points. Nothing to
join on. Name matching is the only route and is not worth the risk of a wrong
company.

**Update 2026-12-29.** Built for the eleven Vanguard Target Retirement funds, then the four LifeStrategy funds, which hold the same children. VSCGX and VASIX sit outside the top 500, so they were added to `funds.txt` by hand on 2026-12-29. `make_universe.py` keeps every ticker already listed. Their children
already have filings here, so no build by series id was needed.

**Conclusion.** Do not build general fund-of-funds unwrapping. Build by series
id for the Vanguard families, where the data supports it and the funds are
widely held, and leave the rest reported honestly as not unwrapped. Roughly
60% of the unresolved weight cannot be joined at all, so a feature that
claimed to unwrap fund-of-funds generally would be claiming more than the
filings support.

## Sector exposure is empty for every pipeline fund

Found 2026-12-26 while making sectors expandable. A two-fund portfolio of VOO
and QQQM produces **one sector: "Unclassified", 517 companies**. Checked across
60 funds and 17,175 holding rows: every row carries exactly `ticker`, `name`,
`lei`, `pct_value`, and **zero rows carry a sector**.

N-PORT does not classify holdings by sector. It has an asset category (EC, DBT,
STIV) which says stock versus bond, not technology versus healthcare. So sector
exposure only works for funds whose issuer file was uploaded with a sector
column, which is the minority path now that 2,000 tickers resolve automatically.

This matters more than it first looks:

- README's headline example is "**56.7% Information Technology**", and the tool
  cannot produce that for any fund it covers itself.
- Sector concentration is the most screenshot-able output and the most likely
  reason someone shares the tool.
- The section currently renders a single Unclassified row, which looks broken
  rather than looking like a gap.

### Measured 2026-12-26: SIC covers the weight, but misclassifies the mega-caps

Coverage is not the problem. Joining ticker -> CIK -> SIC through the SEC's
quarterly financial statement data sets (three quarters merged, 6,866 CIKs)
reaches **97%+ of portfolio weight** on every broad fund tested: VFIAX 97.2,
QQQM 99.7, VTSAX 97.2, VGT 99.9, SCHD 97.0, VYM 96.1, VNQ 82.8. By count it
reaches only 36%, because 3,042 of the 12,101 index entries are all-digit
foreign listings with no SEC CIK. Weight is what matters, and weight is fine.

**The mapping is what is wrong.** VFIAX, an S&P 500 fund, comes out as:

    36.7%  Information Technology      (real: about 33%)
    16.2%  Industrials                 (real: about 8%)
     8.6%  Financials                  (real: about 13%)
     1.6%  Communication Services      (real: about 9%)

Information Technology at 36.7% is close enough to look right, which is the
trap. Communication Services at 1.6% is impossible: that index holds Alphabet,
Meta, Netflix, Disney, Comcast, Verizon and AT&T, which are roughly 9% between
them.

The cause is structural, not a bug in the bucket table. **SIC is a 1970s
classification and GICS is not.** Alphabet and Meta both file under SIC 7370,
computer programming and data processing, so they land in Information
Technology; GICS puts them in Communication Services. IT is inflated by very
nearly the amount Communication Services is missing.

**Why this cannot just be shipped.** Vanguard publishes sector weights on its
own fund pages. A user who sees 36.7% here and 33% there concludes the tool is
wrong, and then disbelieves the company figures too, which are correct. That is
the confident wrong answer arriving through a side door.

Two honest ways forward, and they combine:

1. **Say what it is.** Label the section "grouped by the SEC's SIC code", and
   state plainly that it differs from the GICS sectors fund pages publish.
   Cheap, immediately honest, still useful for relative comparison.
2. **Override the top names by weight.** Weight is concentrated: correcting a
   few hundred companies by hand fixes most of the error, because the
   misclassified mega-caps are exactly the ones carrying the weight. Bounded
   work, and the overrides are checkable against any published fund page.

What must not happen is presenting SIC-derived buckets as though they were the
sectors a fund page shows.

Sector data has to come from somewhere else. It is a ticker-to-sector mapping,
roughly 12,100 companies in the search index, and it is static enough to ship
as a data file. SEC `submissions` carries an SIC code per filer, which is a real
classification and free, though SIC is not GICS and maps coarsely. Deciding the
source is the open question; the page is already built to display it.

Until then the section should say plainly that sector data is not available for
these funds, rather than showing everything as Unclassified.

### Shipped 2026-12-27

`pipeline/build_sectors.py` writes `data/sectors.js` from the SIC join.
`data/sector-overrides.js` holds 156 hand corrections. The page labels the
section as grouped from SEC filing data and says it is not GICS. A sector column
in an uploaded file wins over both.

VFIAX against S&P 500 weights at 2026-09-30, the filing date:

| Sector | This tool | Published |
|---|---|---|
| Information Technology | 39.9 | 39.7 |
| Financials | 11.1 | 11.4 |
| Communication Services | 9.8 | 9.9 |
| Health Care | 9.2 | 9.3 |
| Consumer Discretionary | 8.5 | 8.6 |
| Industrials | 8.0 | 8.0 |

The published figures are S&P's index weights as returned by a web search. The
pages were not opened from this environment. The earlier "about 33%" for
technology was out of date. Only this fund has been validated.

Foreign listings reuse US tickers, so a ticker is mapped only when a company
name agrees with the SEC registrant, and the page repeats that test for tickers
two companies share. Foreign companies show as Unclassified: VOO plus VXUS
leaves about 30% of a 2:1 portfolio without a sector.

## Competitors, checked properly 2026-12-26

An earlier conclusion in this project was that Morningstar retired Instant
X-Ray in April 2025 and the one free replacement was ISIN-native and aimed at
European investors. **That is wrong, and acting on it would be a mistake.**
A direct search finds at least seven live tools doing portfolio look-through,
most of them free:

- **myfinancialfreedomtracker.com** reads SEC N-PORT, free with no login, up to
  150 holdings merged into one view with a Sources column, sector and country
  breakdowns, weighted expense ratio, a concentration alert over 10%, and it
  unpacks "every layer" when an ETF owns other ETFs.
- **guardfolio.ai** licensed full holdings, whole-portfolio look-through,
  read-only sync with 30+ brokers, free two-fund checker, paid above that.
- **snowball-analytics.com** free overlap with expense ratios and sector
  distributions.
- **bestfolio.app**, **wealthypot.com**, **dividendvision.com**,
  **marketxls.com** all free, all N-PORT or similar look-through.

On features this tool is behind, not ahead. Several of them already have the
three things still open here: sectors, expense ratios and fund-of-funds.

**The one real edge, and it is a real one.** myfinancialfreedomtracker's own
FAQ says its look-through "covers only each fund's largest disclosed
positions", which "can be well under half of the fund" for broad index funds.
This tool reads the entire filing: 3,517 rows for VTSAX, 8,824 for VTIAX,
269,920 across the universe. A top-positions look-through cannot tell you your
true weight in a company held at 0.4% in four funds, which is exactly the
finding this tool is built to deliver.

The second edge is the honest-gaps rule. Today's fund-of-funds bug is the
example: the failure was shipped, found and reported rather than smoothed over.
Competitors showing a partial look-through as if it were complete have the
same class of problem and no stated policy about it.

**What this changes.** "Nobody does this" is not true and must not be used.
Completeness and honesty about coverage are the positioning, and both need to
be provable on the page: say how many of a fund's rows were read, out of how
many the filing contains, next to the result.

## Open gap: LEI is carried but not used

`pipeline/holdings.py` reads `lei` from N-PORT and writes it into its output.
Nothing consumes it. `index.html` has no LEI handling, so share-class rollup
still depends entirely on the hand-maintained `data/share-classes.js`.

LEI identifies the **issuer**, so GOOGL and GOOG carry one LEI between them.
Grouping by LEI derives the rollup instead of maintaining a list, which is what
Investatis does: "dual-class shares & matching-LEI cross-listings rolled up".

**Do this only after the pipeline has produced real output once.** The consumer
should not be written against a format that has never been emitted; that is how
the parser got eight bugs the first time round.

When the output exists:

- Group companies by `lei` where present, falling back to ticker plus the pair
  map where it is absent. User-supplied issuer files carry no LEI, so the
  fallback path stays live and `data/share-classes.js` is not deleted.
- Add LEI to the synthetic fixtures in `scripts/mkfixtures.py`, with one pair
  sharing an LEI under different tickers, so `verify.js` can prove the grouping
  works and fail if it regresses.
- Keep the existing test that fails when a known pair appears as two rows.

## Roadmap after the pipeline

Build in this order. Each one is justified by what it costs versus what it adds.

### 1. "Would this fund actually add anything?" — build this first

The question an index investor actually has is not "what do I own", it is
"should I buy this next one". Answer it directly:

> You already own **68%** of what is in VTI.
> Adding $5,000 would move your Apple weight from 13.79% to 13.91%.
> 142 of its 3,600 holdings are new to you, together worth 4% of the position.

**Cost: nothing.** No new data, no new dependency, no pipeline work. It is the
look-through engine you already have, run against one more holdings file and
diffed against the current result.

**Spec**

- A second drop zone: "a fund you're considering", plus an optional dollar amount.
- Compute the candidate's company weights exactly as for a held fund.
- Report:
  - **Overlap by weight**: the sum over companies of `min(yourWeight, candidateWeight)`,
    expressed as a percentage of the candidate. This is the honest definition —
    not the count of shared tickers, which flatters every broad fund.
  - **Genuinely new exposure**: companies in the candidate that you hold at 0%,
    with their combined weight in the candidate.
  - **Before/after**: your top 10 weights now, and after the hypothetical purchase.
    Requires the dollar amount; if absent, show overlap only and say why.
- State the overlap definition on the page. Two tools using different
  definitions will disagree, and the user deserves to know which is being used.
- **No verdict.** Never "this is redundant" or "this is a good diversifier".
  Report the overlap and let them decide.

### 2. Holdings-based style analysis

Standard factor analysis regresses portfolio *returns* on factor returns, which
needs price history — the thing with no free CORS-enabled source. Avoid it.

Instead measure style from the **characteristics of the companies held**, which
the fundamentals pipeline already produces. This is a real institutional
technique (holdings-based style analysis) and needs no prices at all.

**Spec**

- From the look-through company list, compute weighted-average:
  - **Size**: median market cap of holdings, and the share of the portfolio in
    the largest decile.
  - **Value**: weighted price-to-book and price-to-earnings.
  - **Profitability**: weighted operating margin or return on equity.
- Present as "your portfolio leans toward large, expensive, profitable
  companies" with the numbers underneath, not as a factor-loading table.
- Compare against a plain broad-market fund the user supplies, so the numbers
  have a reference point. An absolute P/B of 4.2 means nothing alone.
- Coverage must be explicit: if fundamentals are missing for 18% of the
  portfolio by weight, say so next to every figure.

Ken French's data library (via `pandas-datareader`, 3,289★) is the canonical
source if returns-based factor analysis is ever added. Not needed for the above.

### 3. Fee drag — useful, but the data is the obstacle

Blending the expense ratios across funds and compounding over 30 years produces
a number people react to. **No free expense-ratio dataset was found on GitHub**,
so the ratios have to be typed in from each fund's page.

Build it only if the rest is working, and make entry trivial: one small box per
fund in the existing file list, prefilled blank, skipped silently if empty.
Show the annual dollar cost first and the 30-year compounded figure second,
with the assumed return stated plainly on screen.

### Deliberately excluded: insider and 13F signals

`edgartools` gives Form 3/4/5 insider transactions and 13F institutional
holdings free, and "what executives at the companies you own are doing with
their own shares" is an appealing feature.

It is excluded on purpose. It is only interesting if someone trades on it, which
converts a measuring tool into a signalling tool. That breaks the rule this
project is built on, and that rule is what keeps the project safe for someone
heading into a licensed industry. The capability is available at any time if
that judgement changes; the default is no.

## Dependency note

`edgartools` (2,990★, MIT) covers XBRL financials, Form 3/4/5 and 13F in one
library. Three data types, one dependency. No separate insider or 13F parser is
needed — the ones on GitHub are all under 3 stars.

## Open questions

- Vanguard and State Street holdings formats are unverified. Get one real file
  from each before writing their parsers. Do not infer the format.
- Headerless and credit-card-style exports are unhandled.
- Whether a user will tolerate downloading a holdings file per fund is the real
  product risk, and no amount of code answers it. The first person who tries it
  will.

## Fund coverage findings (2026-12-26)

From the committed build f6e181b, 84 funds, 18 MB.

Three states, shown on the page:
- Unwrapped: the filing holds company stock.
- Resolved, no company stock: the filing is read and holds only non-equity rows (bond funds, cash). 11 funds in this build, including BND. Shown plainly, kept out of company figures, not a gap.
- Not read or not covered: the fund could not be read, or the pipeline cannot cover its type.

Ticker resolution is two steps, and both are load-bearing. The pipeline tries
the SEC's own file, `company_tickers_mf.json` (about 28,700 fund tickers), for
a series ID. **If the ticker is not in that file it falls back to the direct
ticker lookup.** The fallback is not a nicety: see below.

**Absence from the SEC file does not mean the fund is uncoverable.** This was
got wrong once and shipped as a regression, so it is written down.

On 2026-12-26 the mapping file was made the sole route, replacing the ticker
lookup. The reasoning was that SPY and MDY are absent from the file, therefore
N-PORT could not cover them. The build disproved it: SPY went 503 holdings to
0, MDY 400 to 0, exactly the 903-row drop in that run. Both had been resolving
by ticker and returning full holdings all along. The change fixed nothing and
broke two funds, one of them among the most widely held ETFs there is.

Fixed in d2ec9df by making the file a first try and the ticker lookup a
fallback. The following build matched the committed data exactly: 84 funds,
82,686 rows, no fund losing a single row.

**Commodity products are a hand-maintained list**, `data/commodity-funds.js`.
They count as non-equity and hold no company stock. The page says the label
comes from that list and not from a filing. Which commodity each holds is left
out: it drifts and changes no figure. The trusts and pools on the list file no
N-PORT. PDBC is a registered fund and does file it, so the page uses its filing
if the pipeline ever builds one. An uploaded file always wins.

**Verified status of the awkward cases, from real builds:**

- **SPY** — covered. 503 holdings, resolved through the ticker fallback.
  A unit investment trust and absent from the SEC file, and covered anyway.
- **MDY** — covered. 400 holdings, same route.
- **GLD** — permanently uncoverable. SPDR Gold Trust (CIK 1222333) has zero
  N-PORT filings ever. It files 10-K, 10-Q, 8-K, FWP and 424I as an operating
  company, not a registered investment company. Confirmed on EDGAR by the
  project owner. `pipeline/holdings.py` lists it in `PERMANENTLY_UNCOVERABLE`,
  so the monthly run skips it without a lookup. Do not retry it.
- **SPLG** — not covered. `CompanyNotFoundError` from both routes. Absent from
  the SEC file although every sibling in SPDR Series Trust (CIK 1064642) is
  present, so it looks like a gap in the SEC's data rather than a fund type.

A fund that resolves by neither route gets status `not_covered` with a plain
reason, and the page offers a file upload rather than showing an error.

**Rule for anyone changing resolution again:** run the build without committing
and compare per-fund holding counts against the committed data. No fund may
lose rows. The per-fund counts are printed in the build log, so this needs no
artifact download. SPY is the pinned regression case.

# Truefolio

A browser-only tool that unwraps ETFs into the companies you actually own.
No server, no account, no database. The user's holdings never leave the page.

Full background, specs and roadmap: **BRIEF.md**. Read it before planning work.
This file is the short version plus the rules.

## What exists

- `index.html` — the whole tool. One file: markup, styles and script.
  **Verified**: 744 companies, 0 mismatches against an independently written
  reference reader.
- `scripts/verify.js` — extracts the shipped `<script>` from `index.html` and
  checks its output against that reference. Run it after any parser change.
- `scripts/shot.py` — drives the real page in Chromium, uploading files through
  the actual file input. Loads from `file://`, so it cannot reach
  `data/holdings`; it only tests the uploaded-file path.
- `scripts/served.py` — serves the repo and drives the page over HTTP, which is
  the only way to test share-class aliases and anything else that fetches the
  pipeline data. Checks that a typed ticker resolves to the series file that
  holds it, and that the page discloses the redirect instead of relabelling.
- `scripts/negative.py` — confirms a mismatched file warns instead of silently
  passing.
- `scripts/mkfiles.py` — builds issuer-format test CSVs from real holdings data.
- `pipeline/holdings.py` — fetches fund holdings from SEC Form N-PORT and
  writes one JSON per series into `data/holdings/`. Working and proven.
- `pipeline/make_universe.py` — chooses which funds to build, ranked by net
  assets from the SEC's quarterly N-PORT dataset. Writes `funds.txt` and
  `series_aliases.json`.
- `pipeline/guard_holdings.py` — refuses a data commit on a large size change,
  a fund-count drop, or widespread read failures. A deliberate change passes by
  giving a reason, never by raising the limit.
- `pipeline/build_fundamentals.py` — annual figures from each company's latest
  10-K, from the SEC's quarterly data sets, into `data/fundamentals.json`. Drops
  a figure it cannot trust. No quarterly figures, no foreign filers, no prices.
- `pipeline/build.py` — older fundamentals skeleton. Untested and unused.
- The site is served at `ljdavcodes.github.io/truefolio`. It must be served
  over HTTP, not opened from disk: a `file://` page cannot fetch the data.
- `pipeline/build_pages.js` writes `compare/*.html` and `sitemap.xml`: 82 static
  pages, one per pair of large funds. It runs the page's own script through
  `pipeline/engine.js`, so there is one copy of the matching. Never hand-edit a
  page. Rerun it after the holdings or the company list change. It leaves out a
  fund or pair the tool could not show cleanly, and prints why.
- `scripts/check_pages.py` recomputes every figure on those pages from the raw
  filings with separate code. Three random pages by default, `--all` for all.
- `scripts/pages.py` drives the pages, the `#load=VOO,QQQ` link and the security
  policy in Chromium.
- `scripts/folios.py` drives several portfolios, share links, backups and two open tabs.
  Storage: one list lives in `look-through-holdings`. A second one starts the book in
  `underlay-portfolios`, and the first key then mirrors the open portfolio.
  Backup files say `app: truefolio`. Restore also takes `underlay`, the name before 2026-12-28. Keep both.
- `pipeline/build_previous.py` keeps each fund's previous filing in `data/previous`, about three
  months older, for the What changed page. The monthly build moves the replaced file there and
  fetches only what is missing. The newest filing is not always the newest period: an amendment
  for an old period arrives late, so `pick_report` in holdings.py chooses by period.
- `scripts/changes.py` recomputes the changes from the raw filings, then drives the page.
- The SEC's server fails now and then. `settle` in holdings.py retries a fund that lost a good record
  and then keeps its last good filing, named in the manifest under `kept`. More than a quarter kept or
  failed fails the run. `scripts/test_settle.py` covers this without the network. After hand-restoring
  a holdings file, rebuild sectors, fundamentals, companies, the reverse index and the pages in that order.
- `scripts/tools.py` checks risk after adding, the stress test, the monthly report, the stock filters
  and the live coverage count against the raw files.
- `scripts/ui.py` checks search, dropdowns and loading screens. `scripts/mixes.py` works out every Mixes
  figure again from returns.json. Both take a folder for screenshots. Keys: `truefolio-recent`, `truefolio-mix`.
- `scripts/gains.py` works out every figure on Gains and losses again. `scripts/names.py` checks that no
  company carries another one's name or holders.
- `scripts/entry.py` checks unknown tickers, the picker, fund types, direct links and the landing comparison.
- `SIGNUP_URL` at the top of the script is the hosted form for filing emails. Empty or not https shows nothing.
  The link never carries portfolio data. Emails are not built. `scripts/signup.py` checks this.
- `scripts/visit.py` checks the panel for changes since the last visit, and the calendar file.
- `scripts/dividends.py` works out every dividend figure again. `scripts/landing.py` presses each landing
  page link and checks the search examples.
- `scripts/compare.py` works out Compare funds again from the raw filings, fees and returns.
- `scripts/limits.py` checks limits the reader sets (`underlay-limits`, this browser only). The site never
  suggests a number. Unread money makes a figure a floor, so "under" shows only when it holds with that money added.
- `scripts/history.py` checks Portfolio over time with a stopped clock and real earlier filings.
- `scripts/target.py` works out every Vanguard target-date fund again from the raw filings.
- `scripts/overlap.py` checks the Overlap page against the raw filings. Run it after any change to that page.
- `scripts/csp.js` checks the script hash in the security policy. **After any edit
  to the script in `index.html`, run `node scripts/csp.js --write`.** With a stale
  hash the browser blocks the script and the page is dead. `verify.js` fails on it.

## Rules

**It measures. It never recommends.** "You hold 31% semiconductors across four
funds" is information. "You should trim semis" is investment advice. No
buy/sell language, no scores that work as verdicts, no overweight/underweight
framing. This is being built by someone heading into a licensed industry.

**Gaps go above the numbers.** Unreadable files, unmatched files, non-equity
holdings and skipped lines render *before* results. A user who does not know
what is missing is worse off than one who got no answer.

**Never guess a holding.** A fund with no file supplied is reported as
unresolved, never estimated from its name.

**The failure mode to design against is a confident wrong answer, not an error
message.** This has already happened once here — see BRIEF.md on the ticker bug.

## Design

**DESIGN.md is authoritative.** Read it before any visual change. The
"Calm pass" section wins, then "Visualizer": graphs first, few words, flat dark
cards, one accent, a checked five-hue chart palette, green only for a computed
good reading, no red, a gap notice above the numbers.

`pipeline/build_logos.js` writes `data/logos.js` from a hand-checked list. Name
matching alone gave several companies the wrong mark, so check each source.

`pipeline/build_fees.py` also writes `data/returns.json` for the Mixes page: ten
calendar years for the index funds in its hand-kept BLOCKS list. A fund with a
missing year, or whose years do not compound to its printed average, is left out.
The same run writes `data/past.json`, `ticker -> [last year, returns]`, for Compare and the fund pages:
every share class whose own prospectus chart agrees with an average printed beside it. A class with no
chart stays out. Never copy another class's returns.

`pipeline/build_prices.py` writes `data/prices.json`: quarter-end share prices, value over shares, from
three index funds that file for the same dates. A split counts only when the price moved to match it.

`pipeline/build_charts.py` writes `data/charts/0.json` to `63.json`: month-end prices since 2019 for about
12,000 companies, value over shares in seven index funds that file in different months. Splits are moved out
only when funds agree. Spin-offs are not, and the page says so. `shardOf` in index.html and `shard` there must match.

`pipeline/build_commodities.py` writes `data/commodities.json`: value per share, size, ounces or coins, and a
yearly cost for commodity and crypto trusts, from 10-Ks and 10-Qs. Its docstring lists what it drops. What each
one holds is the hand list `HOLDS`: add a new ticker there too. `scripts/chart.py` checks both files and both pages.

`pipeline/build_dividends.py` writes `data/dividends.json`: dividends per share from 10-Ks, and a yield
over the price in one Vanguard fund's filing. Its docstring lists the checks. Visa tags one quarter as the
year and spin-offs report money sent to a parent, so never loosen a check to gain coverage. On the page,
absent means unknown and 0 means none paid. Never count unknown as zero.

`data/commodity-funds.js` also lists crypto trusts and coins. Names come from the SEC ticker list. Before
adding a ticker, check `data/search-index.json`: one that is also a company there stays out.

`pipeline/build_fees.py` writes `data/fees.json`, one expense ratio per share class
from SEC prospectus data. It drops a fee that disagrees with the filing's own
dollar example. Never fill a missing fee by hand or from a fund's name.

**Optional fields** the page shows when present: `pe`, `fwd_pe`, `pe_date` per
company in `data/fundamentals.json`. No source yet: SEC filings carry no price.

`pipeline/build_reverse_index.js` writes `data/reverse-index.json` for the Company
lookup and Add a fund pages. Run it after the holdings data changes.

## Working practices

**Never read a data file into context.** Holdings files run to hundreds of rows
and the repo carries thousands of JSON files. Write a script that processes the
file and prints a short summary instead. This is the single largest avoidable
cost in this project.

**Run `/clear` between tasks.** This file carries the durable context, so the
chat history does not need to. Finish the parser, clear, start the pipeline.

**Model routing.** Before starting a task, state which model it needs. If the
current model is lower than that, stop and ask the user to switch. Haiku for
builds, logs and mechanical edits. Sonnet for UI and data wiring. Opus for parser
and resolution logic, where a silent wrong answer is possible.

**Push verbose work to subagents** so test output stays out of the main context.

**Test against real files, never assumed formats.** Eight parser bugs in a
previous project came from building against guessed layouts. iShares alone ships
two different header layouts.

## Open

- **The niche is crowded.** At least seven live look-through tools, most free,
  several with sectors, expense ratios and fund-of-funds already. The earlier
  "Morningstar retired X-Ray and the only free replacement is European"
  conclusion is wrong. The real edge is that this reads the *entire* filing
  while the closest free competitor covers only "largest disclosed positions,
  well under half of the fund". See BRIEF.md "Competitors".
- **Name: Truefolio**, chosen 2026-12-28 to replace the working name Look-Through,
  which is the trade's generic word for this analysis and is used by True Wealth and
  PortfolioPilot. A web search found no investing product called Truefolio. No
  trademark or domain check has been done; do both before paying for either. The
  repo and the address follow the name. The storage key `look-through-holdings` keeps the
  old one: changing it would lose every saved list.
- **Fund coverage is 516 series / ~2,000 tickers**, 269,920 equity rows.
  Widen it by re-running `make-universe.yml` with a larger count.
  See BRIEF.md "Fund universe".
- **58 of the 516 funds hold other funds**, and 55 more hold some. Their child
  funds are no longer counted as companies, and the weight is reported above
  the numbers. **The eleven Vanguard Target Retirement funds and the four LifeStrategy funds are unwrapped**,
  approved by the user on 2026-12-29 for those funds only: `OPENS` in index.html lists their five children by legal ID,
  `withKids` loads them, and `scripts/target.py` checks all fifteen. STAR and every other
  family stay closed. Measured earlier: Vanguard target-date
  funds *can* be unwrapped, but only by building children by `SERIES_ID`,
  since those children file N-PORT and have no ticker. Fidelity Freedom funds
  cannot be unwrapped at all: their children are reported at the registrant
  level, naming an umbrella trust rather than one portfolio. About 60% of
  unresolved child weight cannot be joined on any key. See BRIEF.md
  "Fund-of-funds" and "Can a fund-of-funds be unwrapped?".
- **Issuer holdings files are not a reliable input.** Checked directly on
  2026-12-25: only iShares publishes a downloadable holdings CSV on its fund
  pages. State Street gates holdings behind a terms agreement requiring the
  visitor to declare an investor type. Vanguard's investor fund pages publish
  characteristics and sector weights but no holdings file and no export.
  Do not write Vanguard or State Street parsers; there is nothing to parse.
  See BRIEF.md "Holdings source" for what replaces them.
- **Companies are matched by LEI, then by ticker.** `pipeline/build_companies.py`
  writes `data/companies.js`, and `companyKey` in index.html applies it. Tickers
  repeat across countries (SAN, AIR, PRU) and 44% of rows have none. Rebuild it
  before the fund index. Correct a wrong join in `DIFFERENT` or `APART` there.
- **Sectors come from SEC SIC codes plus hand overrides, not GICS.**
  `pipeline/build_sectors.py` writes `data/sectors.js`; corrections live in
  `data/sector-overrides.js`. Validate against Communication Services,
  Financials and Industrials, not the technology figure. Foreign companies are
  Unclassified. See BRIEF.md "Sector exposure".
- **Some filings name a company with no legal ID and no ticker** (7.1% of IEFA).
  Those rows are matched on the whole name, legal form included, through `names` in
  `data/companies.js`. A name that fits two companies stays unmatched. Known miss:
  DFAI and DFIC list Toho of Kobe as "TOHO Co.,Ltd.", which joins Toho of Tokyo
  (0.002% of the fund). `fullName` in index.html and `full_name` in
  `build_companies.py` must stay the same.
- The fund-name test catches a few companies, such as Vanguard International
  Semiconductor and Nippon Building Fund: 0.15% of VXUS.
- Headerless and credit-card-style exports are unhandled.

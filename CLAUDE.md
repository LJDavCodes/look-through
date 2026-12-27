# Look-Through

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
- `pipeline/build.py` — fundamentals. **Skeleton only**, untested.
- The site is served at `ljdavcodes.github.io/look-through`. It must be served
  over HTTP, not opened from disk: a `file://` page cannot fetch the data.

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

Every finance tool is dark mode, neon red/green, dense grid. This one is not,
on purpose: a terminal says *act fast*, this says *read this carefully*.

**DESIGN.md is authoritative.** Read it before any visual change; the summary
below is a reminder, not a spec.

- IBM Plex Sans for text, IBM Plex Mono for figures. Mono means "measured
  quantity" and is never used for small labels
- Near-white `#FCFCFB` as the base — not cream, never black
- One accent `#1F5C4D`, and it appears **only on a difference**: the corrected
  figure, a combined overlapping weight, a weight bar. Never on a heading,
  a button border or a divider. If colour appears, it means "this is the part
  you did not know"
- No tracked-out ALL-CAPS labels, no middle-dot meta strings, no arrow glyphs
  on links. These are the tells DESIGN.md bans
- **No red/green anywhere.** This shows composition, not gains and losses.
  Trading colors would import exactly the mental model the tool exists to break.
- Warnings in muted amber. A missing file is a gap in evidence, not a crisis.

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
- **Name.** Working name only. Throughline, Plumbline and TrueWeight were all
  checked and are taken; Plumbline is already finance software. Decide when
  someone other than the author needs to find it.
- **Fund coverage is 514 series / ~2,000 tickers**, 269,920 equity rows.
  Widen it by re-running `make-universe.yml` with a larger count.
  See BRIEF.md "Fund universe".
- **56 of the 514 funds hold other funds**, and 55 more hold some. Their child
  funds are no longer counted as companies, and the weight is reported above
  the numbers; they are not yet unwrapped. Measured: Vanguard target-date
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
- **Sector exposure is empty for every pipeline fund.** N-PORT carries no
  sector, so all 514 funds produce one "Unclassified" row. SEC SIC codes reach
  97%+ of portfolio weight, so coverage is solved, but SIC is not GICS: it puts
  Alphabet and Meta in Information Technology, giving an S&P 500 fund 36.7% IT
  and 1.6% Communication Services against a real ~33% and ~9%. Do not ship
  SIC buckets as if they were the sectors a fund page publishes. See BRIEF.md
  "Sector exposure".
- Headerless and credit-card-style exports are unhandled.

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
  the actual file input.
- `scripts/negative.py` — confirms a mismatched file warns instead of silently
  passing.
- `scripts/mkfiles.py` — builds issuer-format test CSVs from real holdings data.
- `pipeline/build.py` — **skeleton only**, untested. See its header.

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

- Newsreader for headings, Public Sans for body, tabular monospace for figures
- Warm paper `#fbfaf7` as the base — not white, never black
- One accent `#3a5a40`, used sparingly enough that it still means something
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

**Model routing.** Opus for architecture and parser logic, where silent bugs are
the real risk. Sonnet for the pipeline and UI work, where this file already says
what to do. `model: haiku` for simple subagents.

**Push verbose work to subagents** so test output stays out of the main context.

**Test against real files, never assumed formats.** Eight parser bugs in a
previous project came from building against guessed layouts. iShares alone ships
two different header layouts.

## Open

- **Name.** Working name only. Throughline, Plumbline and TrueWeight were all
  checked and are taken; Plumbline is already finance software. Decide when
  someone other than the author needs to find it.
- **Vanguard and State Street holdings formats are unverified.** Get one real
  file from each before writing their parsers. Do not infer the format.
- Headerless and credit-card-style exports are unhandled.

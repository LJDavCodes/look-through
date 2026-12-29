# Design direction

A prompt and a set of constraints for building this interface. Hand this to the
agent together with CLAUDE.md.

## Landing page and sidebar, added 2026-12-28. Owner's call, wins over every section

- Name: Truefolio. Mark: a clear sheet over a solid blue one.
- `#home` is the landing page: slim top bar, one headline, two buttons, a framed
  preview, six feature tiles, links to comparisons. A tile's button opens that tool
  with the reader's own list, or with the example, unsaved. The logo always opens it, also
  with a saved portfolio. Without a portfolio the Dashboard address shows it too.
- The preview is computed in the browser from the filings and names its funds and
  date. Never a screenshot, never typed-in figures. If the filings do not load, it
  says so and shows no numbers.
- Every other page has the sidebar: 232px from 1100px, a 72px icon rail from 700px,
  tabs along the bottom on a phone.
- The first screen shows the bar, the headline and the top half of the preview. The
  preview lies tilted and lifts flat as the reader scrolls; tiles fade in once. The
  page keeps its normal scroll speed. Reduced motion turns all of this off.
- The faint grid and the blue glow belong to the landing page only. The app stays flat.
- The help button is the page's own dark at 20% opacity. It opens with a sweep of
  light, over empty space, and stays still for reduced motion.
- The example never replaces a saved list. It opens as an unsaved preview.


### Menu and Portfolio over time, added 2026-12-28

- Four main pages: Dashboard, Overlap, What changed, Compare funds. Company lookup, Explore and
  Mixes sit under Tools. A phone shows the four plus a Tools tab. This replaces older tab lists.
- What changed has two sides: Fund filings (`#changed`) and Over time (`#history`).
- History lives in the browser (`underlay-history`), one entry per day the holdings or a filing
  changed. An entry is saved only when every fund loaded and every line was read: half a portfolio
  would read as a sale. Examples and shared links keep none. Backups carry it, share links never do.
- Every move is split in two: your changes, and new filings. The two always add up to the move.
- Lines are steps. A weight holds until the next entry, so a slope would invent values.
- No history is ever made up. With one entry the page says when it starts and shows no chart.
- Coverage gives two numbers, counted live on How it works: fund portfolios, and the tickers that
  reach them. One number alone misleads.

### Limits, stress test, report and discovery, added 2026-12-28

- Limits: the reader's own numbers, on the Dashboard. No number is suggested. Bars share one scale.
- Stress test (`#stress`, under Tools): falls the reader types, or one real calendar year with each
  sector moved by a sector fund's return. The most specific line wins and lines never add up. Money
  that was not read stays unmoved and the page says the real change could be larger.
- Report (`#report`, third side of What changed): one month of the saved history, made to print. It
  uses the same entries as Over time. Fees, limits and falls show only in the current month, because
  the history does not store them. Paper prints black on white.
- Risk on a company page shows the loss now and after adding an amount. New money grows the total too.
- "Held by the same funds" counts funds holding both stocks out of funds holding either.

### Price over time, added 2026-12-29

- One chart, `linePlot`, on Company lookup, Explore and commodity pages. Never a second chart style for prices.
- One scale at a time: price, change, or how far below its high. Two companies share the change scale, never two axes.
- The date and "month-end" or "quarter end" always show. The chart never says live, and never names a trend.
- The landing preview copies the dashboard's top: sidebar, value card, three figures, finding. Change both together.

### Gains and losses, added 2026-12-29

- `#gains`, under Tools, and one panel on the Dashboard. Prices are quarter ends from `data/prices.json`.
  The page always says they are not live. The reader picks the dates.
- Order: the reader's own change in dollars, size and style, sectors, sector by size, what made and lost
  the reader money, then the biggest movers.
- Blue is up and grey is down, always with a sign. No red. A list of gainers is never a list of ideas.
- Dollars use the shares held now. The page says how much of the portfolio the prices cover.
- A group under 80% covered shows nothing. An unclear split gives no figure, never a guess.

### Typed tickers and fund types, added 2026-12-29

- A typed ticker found in no filing, company list or fund list is not a company. The Dashboard names it,
  offers a one-letter correction when there is one, and leaves the money out of company figures. The
  reader can say it is real (`truefolio-known`). Nothing is judged before the lists load.
- Every fund carries "ETF" or "Mutual fund" beside its ticker, read from the ticker's shape. A fund with
  both shows its ETF first in Explore, with that class's fee. Other shapes get no label.
- Notices name the issue. "Some figures need a note" is gone.
- Explore opens on all sectors. With no portfolio it asks for one and offers the example.
- The top of the landing page holds one message and one main action. The two-fund comparison sits right
  below the example, and is the only one on the page. The bar groups tools. Sections sit one
  `--gap` apart (120px, 88px on a tablet, 72px on a phone), and nothing sets its own.
- `share.png` is drawn by `scripts/share_image.py` and dated on its face. Redraw it after a data update.

### Since your last visit, added 2026-12-29

- One Dashboard panel: what changed since the last visit day, and when the next filings are expected.
- The filing email signup is a plain link in two places: beside Add to my calendar, and at the bottom of What
  changed. It says the emails are not built. No popup, no banner, no embedded form.
- A visit counts only when everything loaded. With no record the panel makes no claim. A quiet stretch
  says nothing changed. The record (`truefolio-visit`) stays in the browser and out of backups.
- The calendar file names no fund and no amount, because calendars sync to other companies.
- Expected day: 60 days after the next quarter end, then the first 16th. The site updates on the 15th.

### Overlap, rebuilt 2026-12-28

- Order: figures, every source of one company, the ranking, what each holding adds, held more
  than once beside the fund grid, change a holding, then the full list, folded.
- Rank by dollars. The number of funds sits beside each company as a button that opens its sources.
- Direct stock is its own light grey (`#a9b5c7`), never the grey used for smaller funds.
- Change a holding reruns `lookThrough` with one amount changed. Nothing is saved. It shows what
  moves and never says which amount is better. No overlap score, no grade, no "too much".
- `scripts/overlap.py` works the figures out again from the raw filings. Run it after any change.

### What changed, added 2026-12-28

- `#changed` compares each fund's newest filing with the one before, `#changed=VOO` one fund.
  Dollars are held at today's amounts, so every move comes from the funds.
- A weight moves with prices and with trades. The page says so above the figures and never says
  bought or sold. Joined and left are facts from the two filings.

### Several portfolios, sharing and backup, added 2026-12-28

- A bar above the dashboard switches, adds and shares portfolios. Rename, delete and backup sit in
  the edit panel. Delete takes two presses. An empty new portfolio is not kept.
- Nothing overwrites a saved portfolio: Keep on an example or a shared link adds one, and so does restore.
- A share link carries the holdings after `#share=`, which never reaches a server. Percentages come first,
  and never carry dollars or the portfolio's name. A damaged link opens nothing.

### Compare, company links and search, added 2026-12-28

- Compare funds is a page inside the app (`#compare=VOO,QQQ`), two to four funds, no portfolio
  needed. The 82 static pages stay for search engines. Both use `comparePair` in index.html.
- Every company name links to its overview (`#finder=NVDA`), every fund name to `#add=VOO`. Use
  `coLink` and `fundLink`. Links look like plain text until hover. Back returns to the same place.
- Every search box works one way: matches show as chips under the box, Enter takes the first,
  and the lists below stay put.

## Dashboard, added 2026-12-27. This section wins where the older text disagrees

The owner chose a dashboard site over the single-column disclosure page.

- Three pages: Dashboard (first), Overlap checker and How it works, each with
  its own address. With no holdings the Dashboard is a home page. A footer on
  every page holds links, sources and the disclaimer.
- A round + button, top
  right, opens the panel for adding holdings.
- Dark ground with a faint grid and glow, rounded panels, a tile row for the
  headline figures. This replaces the near-white ground, the no-cards rule and
  the tabs.
- The list of holdings is saved in the browser's local storage. Nothing is
  uploaded.
- Unchanged: gaps show above the numbers on both pages, no red or green, no
  advice, mono only for figures.

## Calm pass, added 2026-12-28. This wins over every section

- Text `#E2E8F0`, labels `#A6B3C6`. No pure white text.
- Cards are lifted by a 6% white border with an 8% top edge. No glow, no
  gradient, 24px padding on desktop, 16px on a phone.
- One accent, blue, for things you act on: active tab, main button, links,
  focus. Amber only warns. Green only marks a computed good reading.
- Chart hues, solid, checked for color blindness on the card color:
  `#588CDA #B88842 #8371C1 #37ACAB #A04C69`, grey `#56627A` for the rest. Plain
  desaturation of the old set failed the check, so rerun it before any change.
- The gap notice is one line above the figures on both pages. It turns amber and
  states the dollars when a gap makes the company figures too low. The full list
  sits at the bottom of the Dashboard and the notice opens it.
- One sentence under a heading. The rest goes under "How is this calculated?".
- No threshold beside a figure. "47.1%, over 35%" implies a norm and reads as
  advice. Print the figure alone, in a neutral pill.
- An overlap figure for one pair is labeled as one pair, never as the portfolio.
- Comparison pages (`compare/`) share this look through `compare/style.css`:
  gaps, then figures, then tables. No scripts and no inline styles on them.
- A figure with no data says "No data" and why. Never a sample number.
- Tabs: see Menu, above. How it works is a small ?
  button that opens to "See how it works" on hover or focus, not a tab. Explore has a
  Stocks and Funds switch and replaces Stock picker and Add a fund.
- Mixes compares fixed example mixes side by side. Answers set filters and which
  three stock shares show. Never rank a mix, call one ideal or best, say it suits
  the reader, or give odds of reaching a goal. The limits of a ten-year record
  stay visible beside the chart. The owner chose this over naming one portfolio.
- Mixes, 2026-12-28: age sets the time frame and brings up three common rules (100, 110,
  120 minus age), always shown together with the points they disagree by. Counts are of past
  starting years and never called a chance. Every question must change a figure on the page.
- Search: one matching rule for every box (`find`). A close spelling shows only when nothing
  matches, is labeled, and is never picked by Enter alone. / or Ctrl K searches everything.
- Dropdowns: the native select stays and holds the value. The styled menu opens over it for a
  mouse or keyboard. A phone keeps its own picker.
- Loading: grey shapes in place of content, and a top bar tied to real downloads (`grab`). The
  dashboard shows no figure until every filing is in, failed, or 12 seconds pass. No fake delay,
  no motion when the device asks for none.
- Dashboard order, 2026-12-29, by the question each part answers: value and key figures, the finding
  (one company and every source of it), jump buttons, what is new, what you own, concentration and
  limits, funds with fees and income, full detail (map and sector table), then the gaps. Notices for
  gaps and crossed limits stay at the top. On a first visit the visit panel sits below real news.
- Closed at first, on every screen size: What is new, Direct and through funds, Your limits, Dividends,
  Full detail. Each is a native `details.fold` from `foldBox`. Closing removes no figure from the page.
  A data gap inside a closed panel shows in its heading. A link or button that leads into one calls
  `unfold` first. The example is under 6,000px tall at 390px wide, and `scripts/ui.py` checks this.
- Price charts keep the Low label and the dates on separate rows, and drop dates that do not fit.
  Commodity and crypto tickers have one page, `#add=X`. `#finder=X` goes there.
- Compare: two pickers face to face, then gaps, overlap, a fact table with the difference in the
  middle, mirrored bars, the two held at a split the reader sets, and returns only where both exact
  tickers have them. A sector figure names the share with no sector once that passes a tenth. No
  winner, no color for lower or higher.
- Dividends: a dashboard panel, company pages, a filter and a sort in Explore, fund pages, Compare, the
  monthly report. Each says how much of the stock has data. Under 60% there is no yield. "At least" when
  money is left out. No forecast, no "income goal", and a high yield is never praised.
- Landing page: every tile, picture and name opens the exact thing it shows, scrolled into view and outlined.
- Search: Funds, Companies, Commodities, Crypto, Yours. An empty box shows examples of each. Pages still
  match when typed.
- Stress test, before a portfolio: the landing page's example, worked out live and named as one.
- "Different from your portfolio" is a filter the reader controls. Every rule it
  uses is a visible button or menu, and the note says it is not advice. Never
  call it a list to buy, a pick or a recommendation, and never score a stock.
- Dates read "Sep 2026". The exact day goes under Filing details.
- Logos: only from `data/logos.js`, served by this site, one color, neutral
  badge. Leave out any owner with its own licence or usage rules. Others keep
  initials. The footer says whose marks they are.

## Visualizer, added 2026-12-27. This wins over everything below and above

- Graphs first, few words. No marketing sections. Long notes go behind a
  disclosure. Gap notices stay.
- One header button, "Add your portfolio". Tabs appear once a portfolio exists:
  Dashboard, Overlap checker, Company lookup, Stock picker, Add a fund, How it
  works. The picker shows measured facts only: no price, forecast or rating.
  Its "Falls 10%" figures are arithmetic on the holding and say so.
- Charts use one fixed set of hues checked for color blindness:
  see the Calm pass above, grey for the rest. No red or
  green. Color follows the sector or the fund, never rank on a filtered view.
- Reference polish, 2026-12-27, owner's call: green marks a good reading (Active,
  no loss years). Red is still never used. Figures are bold sans with
  tabular numerals, which replaces the mono rule. Pills, gradients and arrows
  are allowed.
- Every pill is computed. "Active": a 10-K in the past 15 months. There is no
  risk pill: the page shows liabilities, loss years and the current ratio, and no verdict.
  A figure with no data gets no tile.
- The same parts run on every page: badge, name, ticker tag, KPI cards, layered
  bars. Company badges in lists stay neutral, so color there means sector or fund.
- Add a fund measures overlap. It never ranks funds as good or recommends one.

## What this thing actually is

Not a dashboard. Not a portfolio tracker. It is a **disclosure**.

Someone arrives believing they own four diversified index funds. They leave
knowing they own 744 companies, that 56.7% of their money is in one sector, and
that a single company is 13.79% of everything they have. Nobody told them. The
fund fact sheets technically disclosed it, on page two, in six-point type.

The design job is to make that unavoidable. Everything else is support.

## The hero: the gap, not the number

The default treatment for this would be a big number with a label under it.
Reject that, because the number alone is not the finding.

**The finding is the difference between what you were shown and what is true.**

    what any single fund showed you          3.48%
    what you actually own                   13.79%

Those two figures set at very different visual weights, close enough together to
read as one statement, is the most characteristic thing in this subject's world.
It is also the one thing no competitor's screen contains. Open with it.

The second figure should be the largest type on the page by a wide margin. The
first should be small, grey, and clearly the thing being corrected.

## Scale: the thing that separates built from assembled

Added 2026-12-28, after an audit found the CSS using **30 distinct spacing
values** (every integer from 1px to 14px, then 16, 18, 20, 22, 24, 28, 32, 36,
40, 48) and **23 distinct font sizes**, 75 declarations of which sat between
12px and 18px. Seven sizes inside six pixels is not a hierarchy: nothing leads,
and everything reads at one weight. That, far more than any missing component,
is what makes an interface look assembled rather than built.

**Spacing: multiples of 4, and nothing else.** 4, 8, 12, 16, 24, 32, 48 for
layout. Values under 4px are allowed only as hairline offsets, such as the
`-1px` that laps a tab over its rule. Never 5, 7, 9, 11, 13, 18, 22.

**Type: nine sizes, no more.** 12, 14, 16, 20, 24, 32, 44, 56, 80. Weight and
colour do the rest of the work. A new size is a decision to argue for, not a
default to reach for.

**Bars get a track.** A proportional bar with no track vanishes at small
values: at 0.10% it is one pixel of colour and reads as dirt on the page. A
fixed-width track makes a short bar legibly short, and gives every bar in a
column the same baseline so they can be compared.

Re-audit with a script, not by eye. Counting the distinct values is a two-line
job and it is the fastest way to find drift.

## Color: the accent means one thing only

> **Superseded by the Visualizer section above, kept for its reasoning.** The
> near-white ground and the single-accent rule below describe the earlier
> light build. The rule that colour must carry meaning still holds; the
> palette does not.

Base palette:

    --ground    #FCFCFB   near-white with a faint cool cast; a filing, not a letter
    --ink       #16161A   near-black with a trace of blue, never pure #000
    --ink-soft  #70707A   secondary text, labels, the "what you were shown" figure
    --rule      #E4E4E8   hairlines and table borders
    --mark      #1F5C4D   deep green, the only saturated color on the page
    --caution   #8A6A1C   muted ochre, gaps and missing files only

**The rule: `--mark` appears only on a difference.** The corrected figure, the
combined weight of an overlapping company, the bar showing true weight. It never
decorates a heading, a button border, or a divider. If color appears, it means
"this is the part you did not know."

Deliberately avoided: cream `#F4F1EA` grounds, terracotta accents, and any
red/green pairing. This shows composition, not profit and loss — trading colors
would import the exact mental model the tool exists to break.

## Type: one family, doing all the work

**IBM Plex Sans** for everything, **IBM Plex Mono** for figures.

One family, set with real range in weight and size, instead of a serif/sans
display pairing. Plex was drawn for technical documentation, which is the right
register: this is a document that reports a measurement, not an editorial.
Plex Mono has a proper tabular set, which matters more here than on most pages
because almost every meaningful element is a number in a column.

Scale, roughly 1.333:

    hero figure     4.2rem   Plex Mono, 500, tight tracking
    page title      2rem     Plex Sans, 600
    section head    1.25rem  Plex Sans, 600
    body            1rem     Plex Sans, 400, line-height 1.55
    table figure    0.875rem Plex Mono, 450, tabular-nums
    secondary       0.875rem Plex Sans, 400, --ink-soft

### Typographic bans

These are the tells. Do not use them.

- **No tracked-out ALL-CAPS eyebrow labels.** Section headings are sentence case
  at normal tracking. If a label is needed, it is a real heading or it is cut.
- **No middle-dot meta strings** (`A · B · C`). Write a short sentence instead.
- **No arrow glyphs appended to links or buttons.**
- **No single accented word** inside a heading.
- **No monospace for small text labels** — mono is reserved for figures, so that
  seeing mono always means "this is a measured quantity."

## Layout

> **Superseded by the Visualizer section above, kept for its reasoning.** The
> build uses panels on a grid across several pages. What still holds: gaps
> render before the figures, and each panel is read top to bottom.

Single column, roughly 900px, left-aligned throughout. No cards, no grid of
tiles, no sidebar. The page is read top to bottom like a finding, because that
is what it is.

**Tabs, added 2026-12-26.** The findings below the hero are grouped into tabs:
what you own, overlap, sectors. This does not make the page a dashboard, and
the rules above still hold inside every panel: single column, left aligned, no
cards, read top to bottom.

Two things are fixed and must not move:

- **The hero and the gaps panel live above the tab strip, never inside a
  panel.** A gap behind a tab nobody opens is the same as no gap at all, and
  the rule is that a reader sees what is missing before the numbers.
- **A tab is navigation, not a difference.** It gets a weight change and a
  rule beneath the selected one. No pill, no filled background, and never
  `--mark`, which means "this is the part you did not know".

An empty panel says so in its own words rather than disappearing: a missing
tab reads as a broken page, an empty one reads as an answer.

```
+--------------------------------------------------+
|  Truefolio                                        |
|  See what you actually own.                      |
|                                                  |
|  [ input: holdings ]                             |
|  [ drop zone: fund files, list beneath ]         |
|  ( Unwrap )                                      |
+--------------------------------------------------+
|                                                  |
|   Your largest holding is Apple.                 |
|                                                  |
|   any single fund showed       3.48%             |
|                                                  |
|   you actually own            13.79%  <- hero    |
|                                                  |
|   through IVV, IWF and IYW at once.              |
+--------------------------------------------------+
|  What this is missing          (if any gaps)     |
+--------------------------------------------------+
|  Where your funds overlap      (table)           |
+--------------------------------------------------+
|  Everything you own            (table)           |
+--------------------------------------------------+
|  Sector exposure               (table)           |
+--------------------------------------------------+
```

Tables carry hairline row rules and no outer container, no shadow, no radius.
A weight bar sits under each figure in `--mark`, 3px, no rounding, scaled to the
largest value in that table.

## Polish, added 2026-12-27

An Apple-style pass, inside the rules above.

- The headline is the sentence "See what you actually own.", 3.5rem on desktop.
  The product name is a small wordmark above it.
- The hero figure is 7rem on desktop, 4.25rem on a phone. This replaces 4.2rem.
- Controls (inputs, buttons, the drop zone) have a 10 to 12px radius on white.
  Tables and findings stay hairline, with no radius, card or shadow.
- Uploading a fund file is folded into one disclosure line. Most funds load
  from SEC filings without it.

## Motion

One moment, on first result only: the hero's corrected figure counts up from the
"shown" figure to the true figure, once, over about 500ms, then never again.
That single movement *is* the argument. Nothing else on the page animates.

Respect `prefers-reduced-motion`: show the final value immediately.

No fade-and-slide-up on sections. No hover transitions on rows.

## Copy

Plain, declarative, never selling. The numbers are alarming enough without help.

- Say "you own", not "your exposure is".
- Never "should", "consider", "recommended", "overweight", "risky".
- Empty state is an instruction, not a mood: "Add your holdings to begin."
- A gap is stated as fact: "Two fund files did not match any holding, so they
  were not used. Nothing in those funds is counted below."
- Errors say what happened and what to do, in the interface's voice, and do not
  apologise.

## Quality floor

Responsive to 360px, tables reflowing rather than scrolling horizontally where
possible. Visible keyboard focus on every control. Contrast at WCAG AA against
`--ground`. Works with JavaScript as the only dependency — no fonts blocking
first paint, system fallback stack declared.

## The one thing

If something has to go, keep the hero gap. A person who sees only
`3.48% → 13.79%` and closes the tab has still received the entire product.

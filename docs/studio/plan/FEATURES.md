# Studio features

Every Studio feature written down so far, in one list, with what is built. Last checked 2026-12-26.

- `[x]` built. `[ ]` not finished.
- **Partly**: some of it works; "Left" says what does not. **Backend only**: works on the server with no screen (counted as Partly). **Later**: put off by the owner. Items that were dropped or blocked were deleted on 2026-12-26; git keeps them.
- This is the only Studio tracker. Tick items here and nowhere else.
- Statuses started from the old checklist and, for `EX` items, from DEV_IDEAS and CHART_RESEARCH. Items whose status looked wrong or conflicted were looked up in the code, and the code won. Build, Backtest, Chart and Optimise have since been used in a browser; ticks on the other pages have not been re-tested.

## Rules

- Seven pages (owner, 2026-12-24): Home, Build with Chart, Backtest, Optimise, Validate, Live, and Library under a line. Data becomes a tab of Library. Report and Shared open from runs and links, not from the sidebar. Portfolio goes once OD-20 is done.
- A page is finished when every item is built or put off with a reason, it passes [CODE_STANDARDS](../standards/CODE_STANDARDS.md), [UI_GUIDE](../standards/UI_GUIDE.md) and [UI_CANON](../standards/UI_CANON.md), and it is checked in a browser at 1440 and 390 px in light and dark.
- `[x]` means it works for the user. Backend without a screen is not done.
- Data limits and owner decisions are in [DECISIONS.md](DECISIONS.md).

## Where it stands

| Area | Done | Partly | Open | Later |
|---|---|---|---|---|
| Home | 10 | 10 | 0 | 0 |
| Build | 216 | 0 | 2 | 2 |
| Chart | 80 | 2 | 3 | 4 |
| Charts and Build, second pass | 54 | 4 | 0 | 0 |
| Advanced development | 54 | 46 | 0 | 56 |
| Backtest | 124 | 1 | 0 | 0 |
| Optimise | 149 | 1 | 0 | 3 |
| Validate | 80 | 0 | 0 | 1 |
| Portfolio | 27 | 0 | 0 | 0 |
| Live | 10 | 8 | 10 | 2 |
| Library | 3 | 14 | 6 | 1 |
| Every page | 9 | 25 | 6 | 2 |
| Engine and data | 12 | 2 | 7 | 3 |
| Review fixes | 17 | 0 | 6 | 0 |
| Checks | 32 | 11 | 14 | 0 |
| Owner decisions | 2 | 0 | 3 | 1 |
| **Total** | 879 | 124 | 57 | 75 |

## Next

**Marked by the owner on 2026-12-25 as what is left of Studio: Chart and Live.** Chart has 3 items open and 2 partly done (CH-, EX- in its section). Live has 10 open and 8 partly done (L-). Live comes after the daily price job, DR-3. The Factors rebuild goes first; its list is [FEATURES_FACTORS.md](../../plans/FEATURES_FACTORS.md). The second pass of Charts and Build (CX-) was built by 2026-12-26; four of its items keep a small rest.

Build, Chart, Backtest, Optimise and Validate work end to end. What is left, in order of what people pay for:

1. Clean daily data: DR-1 and DR-3. Dead companies and index history are what Norgate charges $630 a year for, and Live cannot run without a daily update. Yahoo does not have most dead companies, so this part may need a paid file.
2. Live: order sheet (L-47), health (L-48), live against test (L-10), sealed record (L-50).
3. The Build items marked "What people pay for" (B-164, B-165). Backtest third pass is built.
4. Library screens, Home.
5. Every page: phone, keyboard, themes. Then LEAN checks for fills, costs and statistics.

Waiting on files from the owner: `backend/data/fundamentals/master_fundamentals.parquet` and the US factor files. Factor and sector cards are only checked on made-up data until then.

## Home (`/studio`)

### Find and open

- [ ] H-6 Table view with sortable, toggleable columns (name, status, Sharpe, max DD, last run, equity sparkline) and a stale-run badge; card view stays the default **Partly.** Left: max drawdown column and stale-run badge
- [x] H-7 Status chips Draft, Backtested, Validated, Paper, Live; a click filters; Validated only when a scorecard exists for the current version
- [x] H-8 Search by name, tag, hypothesis, symbol, indicator and code text (typing rsi( finds strategies that use it)
- [ ] H-9 Saved filters, folders, tags and pins **Partly.** Left: folders and tags on the page (backend stores both)
- [x] H-10 Archive; hard delete needs a typed confirmation and a 30-day trash
- [ ] H-15 Saved views, column sets, default sort, density, group by status, tag or folder **Partly.** Left: column sets, density and grouping (layout and sort are saved)
- [ ] H-21 Card fields: sparkline of last run, verdict chip, trial count, last edited **Partly.** Left: verdict grade and last edited on the card
- [ ] H-24 Customise: default view, card fields, grid columns and sort, pinned strategies **Partly.** Left: card fields and grid columns (view, sort and pins are saved)
- [x] H-26 Strategy cards with grade, trial count, paper status and last run; duplicate; JSON import (first version)

### Start and import

- [ ] H-13 Create menu: blank, template, plain-English prompt, Studio bundle, trade CSV, QuantConnect Python (via shim), library strategy **Partly.** Left: plain-English start, trade CSV and library strategy (blank, template, JSON, signals CSV, zip and QuantConnect work)
- [ ] H-16 Empty state: three one-click starters (blank, template, from a Screener screen) **Partly.** Left: start from a Screener screen (blank, template and import work)
- [x] H-20 Import a CSV of signals

### Act on many

- [ ] H-11 Bulk actions on a selection: tag, move, archive, run same range, compare, combine into a portfolio **Partly.** Left: tag, move and archive (re-run, compare, combine and export work)
- [ ] H-12 Hover actions on a row: Run, Duplicate, Open in Chart, Open Live, Share **Partly.** Left: Open in Chart, Open Live, Share (run, edit and duplicate work)
- [x] H-17 Compare 2 to 6 strategies from Home: overlaid equity, metric table, correlation, code diff; opens Portfolio
- [x] H-25 Bulk re-run on new data and export a selection as a zip

### What needs you

- [ ] H-14 Live strip at the top: live and paper strategies with today P&L, alert count, heartbeat and kill-all **Partly.** Left: kill-all; Live status is never set because there are no real fills
- [x] H-18 Needs attention ranked: drift beyond band, data newer than last run, validation expired by a code change, failed run, alert fired
- [x] H-22 Recent runs table with a settings-changed-since marker
- [x] H-23 Data freshness pill ("Daily data to 2026-02-01"), amber after 3 days, red after 10

## Build (`/studio/build`)

### Ways to write a strategy

Simple and Dev share one chart, results, run menu and header (2026-12-24). Removed as duplicates: the small preview chart and card stack in Simple, the Python button in the rule editor (Dev is that button), the Project settings page (its actions are in the More menu), the block density setting and the loose debugger buttons.

- [x] B-102 Four authoring modes on one spec: blocks, formula, Python, plain English; the mode switch never loses work
- [x] B-103 Blocks and formula show generated Python side by side (read only); formula to Python is one way, original kept; hand edits that cannot be represented set a code-only badge
- [x] B-104 Plain English shows the interpreted rules as blocks before any run; ambiguous words highlighted ("oversold" = RSI(14) < 30); restated "what it does" paragraph; original prompt kept in version history
- [x] B-142 Formula editor with live compile (0.26 ms measured) and per-role findings
- [x] B-143 Blocks and formula convert both ways: rows of comparisons and crosses joined by and/or; other shapes stay formula (round-trip test)
- [x] B-144 Python mode: Monaco with ctx completion, hovers, snippets, inline markers from server checks and runtime errors; class Strategy with init, on_bar, on_fill
- [x] B-146 Formula to Python one way: same trades as the formula (tested)
- [x] B-147 Plain English to rule by fixed phrase rules (MAs, crosses, RSI, highs and lows, ROC, weekly trend, volume, stops, targets, time stops); ignored words listed; review, then Use this rule
- [x] B-159 Template start grid (20 templates)
- [x] B-97 Gallery of 12 starters with a one-line description, last backtest on the default universe and "use as start" (trend 50/200, RSI(2), momentum top 10, dual momentum, pairs z-score, vol target, ATR breakout, turn of month, gap fade, sector rotation, ML ranking, risk parity)
- [x] B-98 Python starters: trend, mean reversion, momentum rotation, pairs, vol target, breakout, seasonality, ML score
- [x] B-163 Open a QuantConnect algorithm in the Python editor: calls are swapped for Studio ones and every line that could not be converted is listed before saving
- [x] B-94 Zip import and export of a project

### Blocks and formula

- [x] B-105 Any and All groups, nested to any depth
- [x] B-107 Inline parameter editor with an optimisation range per parameter; plain-language summary line; colour by role; collapse, disable, comment, duplicate, copy as code; undo 50 steps
- [x] B-108 Red marker on incomplete blocks; detector for conditions that are always true or always false on your data
- [x] B-109 Click a condition block: the preview shows the bars where it fired (no full backtest)
- [x] B-111 Formula inline value under each rule: true-rate and last true date
- [x] B-112 Function reference panel for formula mode
- [x] B-114 Causal weekly(x) and monthly(x); hourly has no data
- [x] B-116 Live true-rate on every condition block ("true on 31% of bars, last true 2026-01-28")
- [x] B-115 Composer-style tree blocks: if/else branches, filter by rank, weight by method, group; nest to any depth
- [x] B-134 Saved rule groups reusable as blocks; custom indicators by formula shared with Chart and Screener
- [x] B-158 Drag to reorder block rows
- [x] B-99 Warn above 200 blocks, hard stop at 1,000; warn above 8 optimisable parameters
- [x] B-118 Find rules: grammar search of entries and exits with an out-of-sample split; every candidate counts in the trial ledger; results go to the Home databank grid

### Exits, sizing and allocation

- [x] B-120 Exits library additions: profit-target ladder, exit on opposite signal, end-of-week exit; exits combinable and ordered
- [x] B-124 Indicator exit and scale in as exit-card rows
- [x] B-121 Sizing additions: equal weight, risk parity, max position and gross limits
- [x] B-149 Sizing: shares, cash, % equity, risk per trade, vol target (both engines), Kelly (capped), score weighting (both engines, parity tested)
- [x] B-122 Allocate: if/else on a condition (regime, trend); hold bonds or cash when off
- [x] B-148 Allocate: "Trade only when" market rule (market = SPY close; everything closed on the bar it turns false); rotate = Rank by + max positions; Portfolio switch rule
- [x] B-110 Trading frequency: calendar (daily, weekly, monthly, on bar close) or threshold corridor (X% drift)

### Python API

- [x] B-43 Portfolio mode: on_data(ctx) sees every symbol in the bar; universe set by a class attribute (list, index, or screen id); per-symbol on_bar kept as the simple mode
- [x] B-44 Orders: target_weights, set_weight, order (qty), order_value, limit, stop, stop_limit, liquidate, cancel, cancel_all; all fill through fills.py
- [x] B-45 Brackets: bracket(sym, qty, stop, target, trail) with OCA cancel; partial exits by qty per level; stop fills first when both hit one bar
- [x] B-46 Pyramiding: max_entries class attribute per symbol; scale in added to the Build exits card
- [x] B-47 Read-only portfolio state: ctx.portfolio cash, value, leverage, exposure; ctx.pos(sym) qty, avg price, unrealised, bars held, entry date
- [x] B-48 ctx.history(field, n, sym=None) returns numpy (pandas=True for a DataFrame); negative indexes only
- [x] B-49 ctx.bar(sym) for the current bar and ctx.market for the benchmark
- [x] B-50 ctx.indicator(formula) with .value, .ready, .history(n), .window; LEAN-identical definitions (LEAN_PARITY row 19)
- [x] B-51 ctx.rank(ind, top, bottom, where) and ctx.zscore(ind) across the universe, vectorised
- [x] B-52 rebalance attribute (month_start, week_start, every(n), daily, None); ctx.rebalancing; is_month_start, is_week_start, is_quarter_start, is_year_start
- [x] B-53 warmup class attribute: no orders before bar n; auto warm-up reported ("starts trading on …")
- [x] B-54 Risk attributes: max_drawdown (flatten and stop), max_daily_loss, max_position, max_gross; each breach logged as a risk event
- [x] B-56 ctx.feature_matrix(formulas, lookback) and ctx.fit_every(n); sklearn allowed; fits use past bars only
- [x] B-57 Import allow-list: math, statistics, numpy, pandas, scipy.stats, scipy.optimize, sklearn, and the project files; others refused with the line and a request link
- [x] B-60 on_fill(ctx, fill) gets symbol, side, quantity, price, date and fee
- [x] B-61 Lifecycle hooks: on_end_of_day, on_warmup_done, on_risk_event, on_stop
- [x] B-62 params = {"fast": (10, 5, 50, 5)} declared in code appear in Build params and the Optimise grid; ctx.param kept
- [x] B-63 Per-strategy engine settings as class attributes (fill timing, costs, sizing); code wins over the card and a badge says so
- [x] B-64 Python orders feed the event engine directly, so LEAN parity applies to Python strategies
- [x] B-65 Budget: 500 symbols × 2,500 bars in under 20 s
- [x] B-68 Runtime guard: positive history index raises in backtest, same rule as the editor lint
- [x] B-41 API version header (# studio-api: 1) with an automatic migrator and a quick fix
- [x] B-39 ctx.assert_invariant(cond, msg) puts red markers on the chart and fails the Validate step
- [x] B-145 Python runs in a locked child process (-I, empty env, CPU and file limits, builtins allow-list, AST screen, no positive indexes)

### Editor

- [x] B-17 JetBrains Mono 13 px, 20 px line height, ligatures off, bracket colours, sticky scroll, folding
- [x] B-18 App theme tokens defined as a Monaco theme so the editor sits in the page
- [x] B-19 Editing keys: ⌘/ comment, ⌥↑↓ move line, ⌘D next match, ⌘⇧K delete line, ⇧⌥-drag column select, go to line ⌃G
- [x] B-20 Format Python on save with ruff
- [x] B-21 Format selection (⌘K ⌘F) and organise imports
- [x] B-22 Go to symbol ⌘⇧O, go to line ⌃G, definition F12, references ⇧F12, peek ⌥F12, rename F2 across files
- [x] B-23 Find and replace across all project files: regex, case, whole word, preview before replacing
- [x] B-24 Code actions ⌘.: extract formula string to parameter, convert ctx.rule to indicator object, wrap selection in if ctx.position == 0, add missing on_fill
- [x] B-25 Outline of classes, methods and indicators for the open file
- [x] B-27 Save state indicator (Saved, Saving, Conflict) and local draft recovery from IndexedDB
- [x] B-28 Read-only banner when the editor code differs from the code that produced the visible result
- [x] B-96 Examples in hover docs insert with one click

### What people pay for (prices read 2026-12-24)

- [ ] B-164 Cash that is not invested earns a rate or sits in a chosen fund, and the result says how much of the return came from it (Build Alpha, Composer)
- [ ] B-165 A saved strategy used as a signal, a price series or a benchmark: votes of several, or trade only while its own equity is above its average (Build Alpha ensembles, testfolio Pro). Loops are refused
- [x] B-75 Inlay hints: parameter value next to ctx.param, last value next to ctx.value from the preview, computed type
- [x] B-76 CodeLens above on_bar ("Run on SPY · Run on universe · Debug from 2020-03-01"); above ctx.rule ("true on 34% of bars")
- [x] B-74 Gutter: run markers on lines that placed orders in the last preview (hover shows count and first 5 dates); change markers since last version
- [x] B-152 Undo and redo (⌘Z, ⇧⌘Z)

### Language help and checks

- [x] B-31 Completion inside ctx.value("…") for formula names, ctx.param("…") for parameter names, ctx.symbol == "…" for symbols, ctx.history("…") for fields; snippets with tab stops
- [x] B-32 Completion for the whole API with signature help on "(" (active parameter bold) and a docs example
- [x] B-33 Three diagnostic layers as you type (300 ms): Pyright errors; Studio rules (banned names, look-ahead patterns, imports outside the allow-list); formula parse errors at the exact token
- [x] B-34 Hover: docs, signature, formula meaning, lookback and warm-up bars, latest value after a preview; hover on a parameter shows its range and last best value
- [x] B-35 Look-ahead detector in the editor: close[0], close[1:], history without a negative index, ctx.date against future literals, next_* reads; marked before the run
- [x] B-36 Docs panel: ⌘-click or F1 opens the reference beside the editor; searchable (API, indicators, recipes); offline and versioned
- [x] B-37 Strictness setting (basic or strict) and severity per rule (error, warning, off); defaults: basic, all layers, look-ahead as error
- [x] B-38 Domain diagnostics: unused parameter, warm-up longer than data, order with no stop in live, hard-coded symbol in a parameterised strategy, print in hot loop, mutable default in params
- [x] B-40 Lint flags wall-clock time, network calls and unseeded random, so one code runs in backtest, paper and live
- [x] B-42 Latency budget: completions under 100 ms, diagnostics under 500 ms after typing stops
- [x] B-150 Repaint check: signals on 50 history cuts of the preview name must equal full-history signals; shown under the preview
- [x] B-154 Checks card: compiles, no look-ahead, fires, trades on one name, exits, parameters used; jump links
- [x] B-117 Complexity meter: counts parameters and rules and shows degrees of freedom while building
- [x] B-119 Checks card adds warm-up bars needed, data each rule uses, survivorship exposure

### Files, versions and sharing

- [x] B-93 Any project can be marked a library and imported by others with a pinned version; "v3 available, review diff" badge; updates never change saved strategies silently
- [x] B-126 Version timeline: each version with its metrics (equity sparkline, Sharpe); name and tag versions ("validated", "live"); a live version is locked
- [x] B-127 Restore or branch from any version; restore creates a new version and deletes nothing
- [x] B-128 Experiments as branches: fork a strategy, change a rule, compare two branches on one chart, merge back
- [x] B-129 Blame: each line shows the version that last changed it
- [x] B-130 Local history: autosave snapshots kept 7 days, separate from versions
- [x] B-131 Share a read-only link or a fork link; pinned comment threads on a line
- [x] B-153 Immutable versions with a picker; field-by-field diff against any version
- [x] B-162 Backtest results side by side in the version diff
- [x] B-14 One editing session per strategy: a second tab opens read-only with a take-over button
- [x] B-132 Single editing session per strategy with take-over; the second tab is read-only (no QuantConnect-style desync)
- [x] B-133 Notes (hypothesis, what was tried, decisions) exported with the certificate
- [x] B-155 My limits (walk-away conditions) and notes saved with the version
- [x] B-125 Stated regime claim marked "written after" when added after a drawdown
- [x] B-160 Stated regime claim marked "written after" when added after a backtest

### Running

- [x] B-84 Three run levels: live preview (600 ms debounce, one symbol, 2 years), quick run ⌘↵ (universe, 5 years), full run ⌘⇧↵ (recorded in the ledger)
- [x] B-85 Progress in the status bar ("bar 1,240 / 2,516 · 18 symbols · 3.2 s") with partial equity streamed to Results
- [x] B-86 Cancel with Esc; time budget shown on every run
- [x] B-87 Runtime error: jump to the line, stack trace with user frames only, locals at the failing bar (symbol, date, self attributes)
- [x] B-88 Delta row after each quick run against the last run (return, Sharpe, trades)
- [x] B-89 Preview settings: symbol and window (default SPY, 2 years), auto-preview on or off; quick-run universe (top 50 by volume, 5 years)
- [x] B-90 Status bar: Ln:Col, error and warning counts, saved state, run state, last run time, "trial 14 on this idea"
- [x] B-91 Yellow banner on a result when the editor code differs from the run
- [x] B-83 Results tab: compact Backtest report (KPI strip with All, Long, Short; equity vs benchmark; trade list; trade histogram; Properties block); Open in Backtest without recompute
- [x] B-138 Python keys: F5 debug and Run, ⌘⇧↵ full run (quick run ⌘↵)
- [x] B-139 Python engine settings (fill timing, costs, sizing) shown as a badge when code overrides the card
- [x] B-161 Trial chip opens the ledger drawer
- [x] B-157 Parameter step and sweep size; step count shown against the sweep size

### Debugging and output

- [x] B-69 Bar stepper: pause at a date and symbol, inspect self and ctx, step one bar, step to the next order or fill, run to a date, step back one bar (deterministic re-run)
- [x] B-70 Breakpoints with conditions (ctx.symbol == "AAPL" and ctx.date >= …) and hit counts; data breakpoints (first order; equity down 5% in a day)
- [x] B-71 Variables (self, ctx, locals); arrays and DataFrames in a grid viewer; watch expressions with history; read-only debug console
- [x] B-72 Preview chart follows the paused bar, with position and pending orders drawn
- [x] B-73 Logpoints from the gutter ("log {expr} here") without editing the code
- [x] B-77 Time travel on a finished backtest: pick any bar, see a variable snapshot, arrow keys step back and forward; snapshots only for chosen date ranges
- [x] B-58 print and ctx.log(msg, level) captured per bar (date, symbol), 50,000-line cap with a truncation row
- [x] B-59 ctx.plot(name, value, chart="main" or "own"), ctx.mark(sym, label) on the price chart, ctx.table(name, row) as a sortable table
- [x] B-79 Logs tab: virtual list (level, date, symbol, message, code line); filters for level, symbol, date, text, regex, case, whole word; click row jumps chart and editor; CSV export
- [x] B-80 Structured logs: ctx.log.info("entry", symbol=s, rsi=r) stored as key values, searchable
- [x] B-81 Plots tab: each ctx.plot series overlays the price or sits in its own pane on a shared time axis; toggle each; compare across two runs
- [x] B-82 Problems tab: static and runtime errors, click to jump to the line
- [x] B-151 Preview chart: any symbol, last 2 development years, entries and exits marked, refreshes 300 ms after typing (server 0.37 s)

### Layout and settings

- [x] B-11 Full-height IDE: editor fills the work area; bottom panel resizes 30 to 40%; side rail collapses
- [x] B-12 Three zones: left rail, centre editor, bottom panel, plus the chart and preview; each remembers its size
- [x] B-15 Phone (390 px): one zone at a time with a Code, Run, Results switcher; Build on phone is Formula and Plain English only
- [x] B-16 IDE keys: F5 debug, F9 breakpoint, F10 step bar, F11 step line, ⌘J panel, ⌘B rail, ⌘\ split, ⌘P file, ⌘⇧F search project
- [x] B-66 Default mode for new strategies (simple or portfolio) in Customise
- [x] B-100 Customise: personal templates, parameter ranges per strategy, default sizing and costs per user, editor font and keymap
- [x] B-101 Monaco palette and the app palette merged into one list, grouped Editor, Run, View, Studio
- [x] B-135 Customise: default mode, default exits and sizing profile from Library, blocks palette order, block colours and compact or expanded view
- [ ] B-140 Inline ⌘K edit on a selection, shown as a diff to accept or reject (AI is an owner decision) **Later.** AI comes later (OD-11)
- [x] B-29 Side-by-side Monaco diff of two versions, with each version run result above it
- [x] B-156 Command palette ⌘⇧P: lift a number to a parameter, add parameter, modes, templates, save, run (⌘K stays app search)

### Workspace

- [x] W-1 Panel system: resizable splits, snap, one spring animation, 60 fps drag, layout remembered
- [x] W-2 Panels closed by default; open from View menu, palette and shortcuts
- [x] W-3 Workspace templates: Code only, Code + Chart, Full tester, Chart first, plus user-saved ones
- [x] W-4 Rename, duplicate, delete and switch workspaces; per-strategy default
- [x] W-5 Customise: panel visibility and workspace sizes are saved, including the editor split. Preview opens in the resizable bottom panel, and the Dev activity bar can be hidden. Docking: the chart sits left or right of the editor and the bottom panel under the editor or across the full width, set in the zone editor (⌘⇧\) and saved per layout.
- [x] W-6 Vela chart panel fed with bars, trades, ctx.plot, paused bar; mark B (Vela™ in status bar)
- [x] W-8 Strategy Tester drawer: key stats, equity/drawdown, trades list, settings (Inputs card beside the results)
- [x] W-9 ctx.fill, ctx.hline, ctx.bgcolor and marks drawn on the chart
- [x] W-10 Declared params become an Inputs form; change a value and the chart re-runs
- [x] W-11 Report page `/studio/report/:job`: Summary, Tearsheet, Robustness, Trades, Certificate (reproduce on the server); copy link, print or save as PDF; Open report from Build's Results; without an id it lists recent runs. Compare runs stays in Build's Runs tab
- [x] W-13 Fix: preview too short, broken resize and pan (superseded by W-1)
- [x] W-14 Old Chart page and its preview removed; the shared chart_engine stays because watchlist, trading, landing and security use it

### IDE extras (from DEV_IDEAS)

- [x] EX-1 Research cells in a .py file (`# %%`): run one, above or below, with tables and plots beside the code
- [x] EX-2 Reactive cells: an edit re-runs only the cells that depend on it
- [x] EX-3 SQL cells over the loaded bars and notebook tables
- [x] EX-4 Run a selection of code on a date range
- [x] EX-5 Tests: write `def test_*`, run them from a tree, at the cursor or all; lines covered shown in the gutter
- [x] EX-6 Snapshot test that flags changed results after an edit
- [x] EX-7 Refactor: extract, inline, move, change signature
- [x] EX-8 Named run configurations with their own universe, dates, costs and inputs; run on save
- [x] EX-9 Data breakpoints that stop when a value changes, and breakpoints that wait for another
- [x] EX-10 Console: a Python session bound to the strategy, two at once, kept after a reload
- [x] EX-11 `atlas` commands: run, optimise, validate, robust, compare, data, export, test
- [x] EX-12 Saved tasks, run on demand or on every save
- [x] EX-13 Searchable, pinnable run history with names
- [x] EX-14 Bookmarks, scratch files, TODO list and shelf for parked changes
- [x] EX-15 Search everywhere: files, symbols and commands in one box; back and forward
- [x] EX-16 Ignore one warning with a comment; set severity per rule
- [x] EX-17 Pop the chart or report out to its own window, in sync
- [x] EX-18 Drag panels between the side bar and the bottom; hide all panels with one key; zen mode
- [x] EX-19 Profiles: settings, shortcuts and layouts saved together
- [x] EX-20 Click a trade or a bar to reach the code that made it
- [x] EX-21 Save any indicator, transform, filter or plot as an artefact and reuse it in other strategies
- [x] EX-25 More risk rules: orders per day and a cool-down after losses
- [x] EX-26 List of the next 10 rebalance dates before a run
- [x] EX-27 ML lab ranking model and Research signals as inputs to a rule: ml_score(21) ranks the names by expected return, learned only from past bars; needs 5 names or more
- [ ] EX-29 AI: explain the paused bar, critique a robustness run, next-edit completion, rules file **Later.** AI comes later (OD-11)

### Build: smaller items from the IDE catalogue

- [x] EX-56 Breadcrumbs above the editor: file, class, method
- [x] EX-57 Minimap, rulers, word wrap, ligatures, font size, hints and lenses, each with a switch
- [x] EX-58 Quick fixes from a lightbulb on a problem: unused import, unused variable and more
- [x] EX-59 Problems for the current file or the whole project
- [x] EX-60 Recent files, and recent strategies from the palette
- [x] EX-61 Line values shown in the editor while the debugger is paused
- [x] EX-62 Variable quick look: shape, types, column summary and rows of a table
- [x] EX-63 Go to a date from the palette; the chart and debugger move there
- [x] EX-64 Pin a run and compare it with later runs
- [x] EX-65 Tearsheet for a run: stats, monthly returns, drawdowns, rolling Sharpe, return distribution
- [x] EX-66 Robustness check from Build: Monte Carlo on a finished run
- [x] EX-67 Plots menu: show or hide each series and change its colour
- [x] EX-68 Compare one strategy across several symbols from the Console
- [x] EX-69 Rerun the last run with the same settings
- [x] EX-71 Output: soft wrap, scroll to end, clear, and pin an output to its own tab
- [x] EX-72 Console: each command is a block with status and time; jump between blocks, search and pin history
- [x] EX-73 Console: click `file.py:42`, a date or a link in the output; "did you mean" on typos
- [x] EX-74 Console: copy a block as Markdown or save it
- [x] EX-75 Console: suggestions for commands, flags, tasks and symbols
- [x] EX-76 Named, coloured Console sessions
- [x] EX-77 Open a paper day in the debugger, read-only
- [x] EX-78 Move the panel left or right of the editor, set its width, or maximise it
- [x] EX-79 Notification bell with history
- [x] EX-80 Compact layout; the editor follows light and dark
- [x] EX-81 Name a local history snapshot; diff any two versions
- [x] EX-82 "What it does": a plain three-line description written from the rules

### Build: ideas from the research passes, not built

- [x] EX-83 Order types: trailing stop, market on open, market on close, good-til-cancelled
- [x] EX-84 Order tags that show in the trade list, chart and logs
- [x] EX-85 Partial fill, minimum lot and tick size rules per order
- [x] EX-86 Vector mode: `signals(df)` for fast research
- [x] EX-87 Hook when names enter or leave the universe
- [x] EX-88 Rebalance on the last trading day, or on named weekdays
- [x] EX-89 Split a large strategy into universe, signal, sizing, risk and execution files
- [x] EX-90 Indicators on the strategy's own equity curve
- [x] EX-91 Badge that shows an indicator gives the same result bar by bar and all at once
- [x] EX-92 Show the order of events inside one bar
- [x] EX-93 Preview of what an order would do now: size, cost, margin
- [x] EX-94 Debugger: pause on any exception; step into and out of a function
- [x] EX-96 Diff any two files
- [x] EX-98 Filter templates by style, complexity and mode
- [x] EX-99 More editor choices: font family, cursor, whitespace, line numbers, tab size, themes
- [x] EX-100 Report how much of a run's time and memory limit was used

## Chart (inside Build)

### Symbols and universes

- [x] CH-8 Symbol picker over the run's symbols, sorted by trades or P&L, search, `,` and `.` keys
- [x] CH-9 Per-symbol strip in the footer (trades, P&L, win rate); "All symbols" trade list that switches the chart
- [x] CH-10 Universe list beside the chart: P&L, trades, win rate, max DD, sparkline; click loads the symbol
- [x] CH-11 Debugger pause switches the chart to the paused symbol
- [x] CH-12 Per-symbol stats computed on the server for 4,000-name runs; bars fetched only for the selected symbol
- [x] CH-13 Universe heatmap (symbol × month, return); click opens symbol and date; best and worst 10

### View and layout

- [x] CH-1 Candles and volume on Vela in the Build chart panel
- [x] CH-7 Chart follows light and dark theme live
- [x] CH-14 Multi-chart grid (1 to 16 cells) with a Linked menu for symbol, interval, time, crosshair and drawings; maximise one cell; one replay for all; kept per strategy
- [x] CH-15 Object list (drawings, plots, panes: hide, lock, rename, reorder) and data window (crosshair readout of every series)
- [x] CH-16 Range buttons (1M to All) and go to date
- [x] CH-17 Compare symbols rebased to 100 or percent
- [x] CH-18 Price scale menu: linear, log, percent, indexed to 100
- [x] CH-19 Chart-first mode: big chart on the left, code docked right, tester across the bottom; one click (Layout menu or palette) flips to and from it. Simple mode keeps its own screen
- [x] CH-20 Saved chart templates, drawing style presets, colours, crosshair and scale side, and a key per tool; indicators are lines of the strategy, so a snippet is their template
- [x] CH-21 Type menu for what Vela has: hollow, OHLC bars, Heikin-Ashi, line, area, baseline, step
- [x] CH-22 Renko, three-line break, Kagi, point and figure and range bars, sized by ATR 14
- [ ] CH-45 Speed: 10 years plus 3 indicators first paint under 400 ms; 100k bars pan at 60 fps; replay 20× at 60 fps
- [x] CH-47 chart_engine retired: the pages that used it are gone (2026-12-25)
- [x] CH-48 Spread and ratio charts (A/B, A−B) with a correlation pane
- [x] CH-44 Export chart data as CSV and the chart as PNG

### Drawing and alerts

- [x] CH-6 Drawing tools in 5 groups on the chart toolbar
- [x] CH-23 Drawings saved per strategy and symbol; floating toolbar, per-tool settings, lock, hide, clone; tool defaults and favourites remembered
- [ ] CH-24 Drawings become alerts and block conditions ("price crosses the line") **Later.** waits for the daily update job (DECISIONS)
- [ ] CH-25 Alerts from the chart: right-click a price, indicator cross, drawing touch; uses the alert engine **Later.** waits for the daily update job (DECISIONS)

### Indicators

- [x] CH-2 ctx.plot lines on price or own pane, hline, fill, bgcolor
- [x] CH-26 `class Indicator` plus `self.use(...)` in Strategy: one Python file draws on the chart and feeds the backtest, same numbers
- [x] CH-27 Inputs, Plot and Fill declared in Python generate the settings form and styles
- [x] CH-28 Multi-timeframe access in ctx and Indicator (`request.security` equivalent)
- [x] CH-29 Parameter scrubber / indicator lab: drag an input, the indicator and signals redraw with no backtest
- [x] CH-30 Look-ahead guard: run indicators on truncated history, report differences in Problems
- [x] CH-31 Indicator dialog: Inputs, Style, Visibility; apply to a pane; indicator on indicator; favourites
- [x] CH-32 Chart indicators match the backend formula within 1e-6 on a fixture
- [x] CH-34 Port the pattern scanner and alpha maths as Python indicators; the 20 old strategies as starters

### The strategy on the chart

- [x] CH-3 Trades as entry and exit markers, holding spans coloured by P&L, paused bar shaded
- [x] CH-4 Trade navigator: ← → and [ ], all / win / loss filter, zoom to trade
- [x] CH-36 Orders, stop, target and trailing-stop lines per trade
- [x] CH-37 Click a trade or bar for a "why" card: which rule fired, rule values at that bar
- [x] CH-38 Equity, drawdown and exposure panes on the same time axis as price
- [x] CH-39 Backtest trade click opens Build's chart on that entry
- [x] CH-40 Trade ribbons with MAE, MFE and exit reason
- [x] CH-41 Compare two runs (or two strategies) as two marker layers with an entry diff
- [x] CH-46 Chart, Backtest and Live read the same close for the same symbol and date
- [ ] CH-49 Regime ribbon behind price with P&L per regime; earnings and split markers **Partly.** Left: earnings and split markers wait for event data. The regime ribbon works

### Replay

- [x] CH-5 Replay bound to the debugger: play, scrub, 1×, 2×, 5×, R key
- [x] CH-42 Replay speeds to 50×, step back, jump to date, blind replay (hide future bars)
- [x] CH-43 Strategy-stepped replay: trades, and the limit and stop orders the code places on the paused bar, appear bar by bar with the debugger

### Later

- [ ] CH-50 Cross-sectional pane, point-in-time fundamentals, automated trendlines and patterns as labelled heuristics, screenshot to tearsheet, share link, notes on the run **Partly.** Left: point-in-time fundamentals wait for data. Momentum rank pane, automatic trendlines and double tops, chart picture in the tearsheet and share link work

### Chart extras (from CHART_RESEARCH)

- [x] EX-30 Object list of drawings: hide, lock, rename
- [x] EX-31 Link cells by symbol and interval
- [x] EX-32 Scripts draw their own lines, boxes and labels, and update them (`ctx.line`, `ctx.box`, `ctx.label`)
- [x] EX-33 Several plots in one named pane; resize and reorder panes
- [x] EX-34 Undo and redo for chart changes
- [x] EX-35 Magnet, lock all, hide all and eraser in the toolbar
- [x] EX-36 Elliott, harmonic and head-and-shoulders tools; icons
- [x] EX-38 Search and shortcuts for chart actions
- [x] EX-40 Seasonality by month beside the chart

### Chart: more from the TradingView, TakeProfit and old-chart lists

- [x] EX-101 Line tools: trend, ray, extended, horizontal, vertical, cross, parallel and regression channel
- [x] EX-102 Fibonacci and Gann: retracement, extension, fan, time zones, pitchfork, Gann fan and box
- [x] EX-103 Shapes: box, ellipse, triangle, polyline, freehand, highlighter, arrow
- [x] EX-104 Text and marks: text, note, callout, price label, flag, up and down arrows
- [x] EX-105 Measure: date and price range, long and short position, anchored VWAP, fixed-range volume profile
- [x] EX-106 Watchlist in the symbols drawer
- [x] EX-107 Maximise the chart, or pop it out to a second window
- [x] EX-108 Plot styles from code: line, step, area, histogram, dots, with colour and width
- [x] EX-109 Notes on a bar, with replies and resolve
- [x] EX-110 P&L, trades and win rate per market regime in the chart drawer
- [x] EX-111 Weekly and monthly bars on the chart
- [x] EX-112 Several timeframes on one chart: weekly or monthly candles behind price
- [x] EX-113 Type anywhere to change symbol
- [x] EX-114 Volume candles: candles shaded by relative volume
- [x] EX-115 Fibonacci arcs, spiral and channel; Gann square
- [x] EX-116 Search for a drawing tool; wheel and drag zoom
- [x] EX-117 Named style presets for a drawing
- [x] EX-118 Settings per drawing: levels, text format, exact coordinates, which timeframes show it
- [x] EX-119 Sync a drawing across cells or every chart
- [x] EX-121 Size, order and minimise panes by dragging; heights are remembered
- [ ] EX-122 Reset and line width per plot in the menu
- [x] EX-123 Colour the candles from code (`ctx.barcolor`)
- [x] EX-124 Settings for candle, grid, background, crosshair, margins and scale side
- [x] EX-126 Copy a link to the chart as it looks now
- [x] EX-127 Save a grid layout with the strategy
- [x] EX-128 Chart layout for phones
- [ ] EX-129 More alert types: range, percent change, MA cross, volume spike, candle pattern **Later.** waits for the daily update job (DECISIONS)
- [ ] EX-130 Names held on any date: click for each name's score, rank, every rule's value and whether it passed (Portfolio123 Rebalance X-Ray)
- [x] EX-135 Why a rule was true or false on a bar: every condition shows its value and state on the bar under the crosshair, and a rule can be shaded on the chart
- [ ] EX-136 Place or drag orders on the chart; paper and broker trading from it **Later.** after launch (OD-6)
- [x] EX-140 Volume at price: heatmap that fades with age, bubbles by relative volume, profile at the right edge. Daily volume spread over each bar's range; the buy share is an estimate from where the bar closed
- [x] EX-141 The chart, compare and grid stop at the hold-out, with or without a preview

## Charts and Build, second pass (`/studio/chart` and `/studio/build`)

Asked for on 2026-12-25: every chart feature people know from TradingView and its rivals, at their quality, with Pine Script; then the same for the IDE. Read for it: TradingView's features, help pages for footprint, TPO and volume profiles, its indicator and drawing lists, its 2025 and 2026 chart updates and version 34 notes, the Pine v6 notes; DegenView, PyneIDE and PyneCore, QuantConnect, MetaEditor, TrendSpider; user complaints.

Two facts shaped it. Vela, our chart library, already has a chart workspace, 70 studies and a port for script engines that we did not use. The only finished Pine engine for it is AGPL, which would bind this whole app, so ours is written from the language's public manual.

### Data

- [x] CX-1 Every interval: 1, 2, 3, 5, 10, 15, 30, 45 minutes, 1 to 4 hours, day, week, month, quarter, year, and any typed one
- [x] CX-2 Minutes for any name on request, kept on disk, with hours before and after the session; files the owner already has are read first
- [x] CX-3 Regular and extended sessions, shaded
- [ ] CX-4 Prices as traded or adjusted for splits and dividends. **Partly**: with or without dividends. Left: prices before splits, which our files do not hold.
- [x] CX-5 Shares, funds, world indices, currencies, commodities, coins, Indian shares, our factors, portfolios and volatility readings in one search, by kind
- [x] CX-6 Spreads typed as formulas: `AAPL/MSFT`, `2*GLD-SLV`
- [x] CX-7 New bars while the page is open, with their age shown

### Chart types

- [x] CX-8 Volume footprint: buy and sell, delta, total, ladder; cells or profile; imbalances, stacked imbalances, unfinished auctions, value area, summary under each bar, bar table
- [ ] CX-9 Time price opportunity: letters or blocks, block size, period, value area, point of control, single prints, initial balance, open and close marks, volume profile beside it, split and merge. **Partly**: all of it, with days, weeks, months or years each as one. Left: joining or cutting one single day by a click.
- [x] CX-10 Session volume profile: total, up and down, delta; value area; developing lines; levels extended until crossed
- [x] CX-11 Volume candles, HLC area, high-low, HLC bars
- [x] CX-12 Renko, line break, Kagi, point and figure, range bars with their own settings (box by ATR, amount or percent; reversal)
- [x] CX-13 The usual ones: bars, candles, hollow, Heikin-Ashi, line, markers, step, area, baseline, columns

### Indicators

- [x] CX-14 The indicators window: search, favourites, my scripts, technicals, volume and order flow, patterns, fundamentals, our labs, strategies; several added without closing it
- [x] CX-15 100 or more technical studies, each with inputs, style, visibility, templates, a legend row and a price tag
- [x] CX-16 Volume profiles as studies: visible range, session, periodic, anchored, fixed range
- [x] CX-17 Volume delta and cumulative volume delta from smaller bars
- [x] CX-18 Candlestick patterns, chart patterns, automatic trend lines, key levels, Fibonacci and pitchfork
- [x] CX-19 Technical rating, performance table, seasonality
- [x] CX-20 Company figures as studies: revenue, profit, margins, cash flow, debt, valuation, as known on each day
- [x] CX-21 Our labs on the chart: volatility forecast with its range, market state, factor lines, results days
- [x] CX-22 A study of a study, another symbol or another interval as its source

### Drawing

- [x] CX-23 Every line, channel, pitchfork, Gann, Fibonacci, shape, arrow, text, pattern, Elliott, cycle, forecast and measure tool, by group, with favourites
- [x] CX-24 Styles saved by name, coordinates, visibility by interval, price labels, magnet to prices and studies, stay in drawing mode, lock, hide, copy between charts
- [x] CX-25 Object tree with groups, order and visibility; data window

### The page

- [x] CX-26 1 to 16 charts in any grid, synced by symbol, interval, crosshair, dates, drawings and style
- [x] CX-27 Layouts saved by name, opened, copied, renamed, shared by link
- [x] CX-28 Settings: symbol, status line, scales, canvas, events, alerts; templates
- [x] CX-29 Replay of every chart at once: pick a bar, step, play, speeds, jump to a date or a random one
- [x] CX-30 Watchlists: several, sections, colours, columns, sort, sparkline, import and export, keyboard
- [x] CX-31 Details of the symbol: price, day and year range, volume, returns, seasonals, rating, company figures, next results
- [x] CX-32 Events on the chart: results, dividends, splits, Fed, inflation, jobs
- [x] CX-33 Calendar beside the chart
- [x] CX-34 Alerts on price, a line drawn, a study or a script, with expiry, message, log; seen in the bell and in the browser
- [x] CX-35 Compare on the same or a new scale, spreads, percent, indexed, log, inverted, locked ratio
- [x] CX-36 Time zones, clock, countdown, ranges, go to a date
- [x] CX-37 Table of the chart's numbers, CSV, picture, copy link
- [x] CX-38 Everything from the keyboard and from one search
- [x] CX-39 Phone layout

### Pine Script

- [x] CX-40 Pine v5 and v6 on our own engine: series, history, var and varip, if, for, while, switch, functions, tuples, types, methods, enums, arrays, maps, matrices
- [x] CX-41 `ta`, `math`, `str`, `color`, `input`, `request.security`, `timeframe`, `ticker`, `syminfo`, `barstate`, `session`, `time`
- [x] CX-42 plot, hline, fill with gradients, plotshape, plotchar, plotarrow, plotbar, plotcandle, bgcolor, barcolor, lines, labels, boxes, polylines, tables
- [x] CX-43 Strategies: market, limit, stop, brackets, trailing, OCA, pyramiding, sizes, commission, slippage, close and tick rules
- [x] CX-44 Editor: colours, completion, hover help, signatures, problems as typed, format, versions, templates
- [x] CX-45 Debugger: breakpoints with conditions, step a line or a bar, variables, watches, jump to a bar
- [x] CX-46 Profiler beside the lines; logs with search that jump to the bar
- [x] CX-47 Strategy tester: summary, equity, drawdown, buy and hold, by side, trade list on the chart, monthly returns, settings, export
- [x] CX-48 A library of ready scripts, all in readable Pine
- [x] CX-49 Python indicators on the same chart. Python runs in the same closed box as strategies.
- [x] CX-50 Run a script over a watchlist and list the names where it is true
- [x] CX-51 Checked: against the studies of the library, a second implementation and TradingView's own rules. 77 of 78 formulas and 709 trades equal to PyneCore; TradingView itself was not run beside it.
- [x] CX-52 A Pine strategy sent to Backtest and Validate

### Build

- [ ] CX-53 Workflows: steps (check, tests, preview, run, optimise, validate, report, send), gates between them, on save or on a schedule, with history. **Partly**: check, tests, backtest, optimise and validate, with conditions, by hand, on save or on weekdays, with history (`/studio/projects`). Left: preview, report and send as steps.
- [x] CX-54 Projects: strategies, scripts, layouts and notes together, with a page of their own.
- [ ] CX-55 Pine files in Build beside Python, with the same debugger, runs and versions. **Partly**: Pine is written, debugged, saved in versions and sent to Backtest or Validate in an editor that opens on the Chart page and inside Build. Left: a Pine file among the Python files of one strategy.
- [x] CX-56 The chart of this page inside Build, with trades, stops and rule states on it. Since DV-1 it is one and the same chart.
- [x] CX-57 The indicators window in Build: add to the chart only, or to the strategy as code
- [x] CX-58 Repository import and export of a project as files a git client can hold. As one zip of plain files.

## Advanced development, third pass (research of 2026-12-26)

Asked for on 2026-12-26: everything a full IDE and an agentic development environment (ADE) do that Build does not. Read for it: VS Code (editing, navigation, debugging, testing, source control, merge, branches and worktrees, tasks, terminal, layout, data wrangler, settings sync, agents, release 1.145), PyCharm, Zed, Positron, Claude Code (checkpoints, hooks, skills), Cursor, Antigravity, Warp, Conductor, QuantConnect (IDE, collaboration, MCP server, agents, research pipeline), TradingView (Pine Editor, Pine release notes to December 2026, charting library 34, MCP server), Weights & Biases, MLflow, DVC. Only what Build lacks is listed; what it has is ticked above.

**Only "One chart" is built (2026-12-26). The rest waits for the owner to say go.** AI items are marked Later and run on the user's own key (OD-11).

An ADE is five things: several agents at once with a status for each, a separate copy of the work for each, review of what changed, your own agents and accounts, and a way to reach you when one needs an answer. Build already has the first piece: an MCP server with nine tools, a budget of hold-out looks and a log that says which actor did what.

### One chart

- [x] DV-1 The Chart page and Build use one chart: same menus, studies, chart types, drawings, watchlists, symbol search, colours and settings
- [x] DV-2 Layouts saved in one place open in the other
- [x] DV-3 Each strategy remembers its own layout in Build
- [x] DV-4 The strategy (trades, stops, plots, shading, marks, rule states, paused bar, hold-out) is a layer on that chart
- [x] DV-5 The older chart code in Build is deleted

Decided on 2026-12-26: one chart, opened in two places. The Chart page is for looking at markets; Build shows the same chart with a strategy on it. What came of it: drawings belong to the symbol and are the same on both pages; a layout opened in Build is a copy, so a strategy cannot change it; nothing on Build's chart, a compared name or a script's own data included, passes the hold-out; the Pine editor opens inside Build. Gone with the old chart, each replaced by what the Chart page had: its own templates (layouts), spread window (formulas such as `SPY/QQQ`), weekly candles behind price, automatic trend lines, volume profile, shading by volume and accumulation line (all in Indicators), its watchlist, symbol search and month table (Seasonality). Its volume heatmap and bubbles are now studies on both pages. Links that carried a whole chart in the address (EX-126) are replaced by saved layouts.

### Git

- [ ] DV-6 Connect GitHub through a GitHub App: short-lived keys, only the repositories picked, taken back in one click. **Partly.** Git signs in as it does in the terminal of the computer ATLAS runs on, so no key is asked for or kept. Left: a GitHub App for a hosted ATLAS.
- [ ] DV-7 Put a project in a new or existing private repository, or make a project from one, in a chosen folder and branch. **Partly.** Any repository by its address, and a project from one. Left: making a new repository, and a chosen folder inside one.
- [x] DV-8 Every saved version becomes a commit with its note; the run numbers can go in the message. Each saved version commits by itself, or not, by a switch
- [x] DV-9 Changes panel: files changed, side by side or inline, words marked, take back one change or one file
- [x] DV-10 Choose what goes in a commit: file, block or line; change the last message; undo the last commit. By file and by block
- [ ] DV-11 Pull shows what came in before it is accepted; push and pull state in the status bar; a push on GitHub shows here within seconds. **Partly.** Left: news within seconds needs a web hook; it looks when asked.
- [x] DV-12 Both sides changed: three-way merge with theirs, ours and the result; accept one, other or both per block. Rule trees merge by rule, not by line of JSON. Rule and setting files merge key by key
- [x] DV-13 Branches of Build are git branches, both ways, with the picker, rename, delete and merge
- [x] DV-14 History graph of commits with the Sharpe and grade of each; click one to open it, compare two, bring back one file
- [x] DV-15 Put unfinished work aside and take it up again (the shelf, as a git stash)
- [ ] DV-16 Pull requests: open one from a branch with the before and after of the backtest in it; read comments on the lines; merge. **Partly.** Opens the form of GitHub or GitLab filled in with files and results before and after. Left: comments and merge from here need a key.
- [ ] DV-17 Checks on GitHub: the project's workflow runs on each push and reports pass or fail there. **Later.** Needs a key on GitHub.
- [ ] DV-18 Who changed this line, with the commit and its run, also for changes made outside. **Partly.** Kept and served for each line. Left: shown in the editor beside the version.
- [x] DV-19 Tags for releases: the version that trades is a tag
- [x] DV-20 Any git server by address and key (GitLab, Gitea, Bitbucket)
- [x] DV-21 Keys and passwords found in code stop the push; results and data stay out unless picked
- [x] DV-97 Points to go back to: a snapshot before every risky step (rename, import, merge, apply), kept in hidden git refs so the history stays clean; go back for code only, settings only or both (T3 Code). Before each merge, switch back, take-back and delete; the last 60 are kept
- [ ] DV-98 A copy of the strategy to work in on the side, from any version, with its own runs; compare, take over or throw away. Unused copies are cleared by a rule. **Partly.** Branches of a strategy from any version, compared and merged; each agent has a copy. Left: clearing unused ones.
- [ ] DV-99 Checks and merge line up one after another: each branch is tested against the newest main, not the one it began from. **Later.** After agents work with a real model.

### Files and editing

- [ ] DV-22 Folders in a strategy, with drag, new, rename, copy, and imports that follow a moved file. **Later.** Names are flat in runs, sandbox and Git; a big change for little.
- [ ] DV-23 A Pine file among the Python files: run, debug, versions and trades in the same panels (finishes CX-55). **Later.** Pine has its own editor on the same chart.
- [ ] DV-24 More than one strategy open at once in tabs, across a project, with search and rename over the whole project. **Later.** A rebuild of the editor page.
- [ ] DV-25 Results of a search as an editable page: change many files in one place, then save all. **Later.** Search and replace over a project is there.
- [x] DV-26 Editing several cursors by search, expand and shrink the selection by syntax, sort, join, change case, surround. The editor (Monaco) brings these; all in its command list on F1 or the palette
- [x] DV-27 Vim and Emacs keys; import of a VS Code keymap file. With monaco-vim and monaco-emacs, both MIT
- [ ] DV-28 Go to type and implementation; call tree; map of which rule feeds which order. **Later.** Go to definition and references are there.
- [ ] DV-29 Undo history kept after a reload, with a tree of earlier states. **Later.** Versions and local history bring earlier states back.
- [ ] DV-30 CSV, JSON, Markdown and SQL files in a project, with colours, preview and checks. **Later.** The table viewer reads tables.
- [ ] DV-31 Sticky notes on a line and a list of all notes of a project. **Later.** Comments on a line are there.
- [x] DV-32 Compare any file with the clipboard, another branch or another strategy. The clipboard, another file or another strategy; another commit or branch under Changes and History
- [ ] DV-33 Settings, keys, snippets and layouts follow the account to another computer, with a way back to an earlier state. **Partly.** Settings, layouts and profiles are kept on the server. Left: going back to an earlier state.
- [ ] DV-100 One list of project actions (set up, test, run, clean) in a file of the project, with a button and a key each (T3 Code `t3.json`). **Later.** Workflows do this.
- [x] DV-101 Every command with its keys in one searchable page, conflicts marked; go to any file, strategy, run, script, layout or setting from one box. Every editor command is in the one palette
- [ ] DV-102 Any panel in its own window or side by side with another: code, chart, results, changes, notes. **Later.** The chart opens in its own window.

### Debugger and tests

- [ ] DV-34 Breakpoint in the middle of a line, on a function name, and on an exception of one kind. **Later.** Breakpoints with conditions and exceptions are there.
- [ ] DV-35 Change a variable while paused and go on from there; the run is marked as changed by hand. **Later.** Would make runs that cannot be repeated.
- [ ] DV-36 Jump to where a value was last set (step back to the write). **Later.** Step back is there.
- [ ] DV-37 Two sessions side by side: the same bar in two versions, with what differs marked. **Later.** Runs side by side show where two part.
- [ ] DV-38 First bar where two versions part: found on its own, opened in both. **Partly.** Runs side by side name the first trade only one of the two made and open it on the chart. Left: both versions open at that bar in the debugger.
- [ ] DV-39 Time per line and per function with a flame chart, memory by line, and which lines a faster form would help. **Later.** Time by line and function is there.
- [x] DV-40 Tests with inputs in a table, made-up price paths as fixtures, and rules that must hold on random prices (never more than 100% in, no order after exit). `cases` and six kinds of made-up prices in `studio.testing`; seven rules held against five kinds of made-up markets
- [ ] DV-41 Tests rerun as you type, only those the edit touches; lines covered shown by test. **Partly.** Only the test files that an edit reaches. Left: lines covered by each test.
- [ ] DV-42 Golden runs: numbers a strategy must keep, with a tolerance; a change stops the save until accepted. **Partly.** Kept from the Runs page with a tolerance and checked by a workflow step. Left: stopping the save itself.
- [x] DV-43 Mutation check: small faults are put in the code to see whether the tests notice
- [ ] DV-103 Steps to make a fault happen again, saved from a debug session and played again after the repair. **Later.** After the debugger is used more.

### Data beside the code

- [x] DV-44 Table viewer for any frame, file or result: sort, filter, small chart and missing count per column, millions of rows. 8.1 million rows with a picture of each column in under a second
- [ ] DV-45 Steps done by click in that table (filter, group, join, fill, new column) written out as Python. **Partly.** Filter, group, fill, new column, sort, one row for each. Left: join.
- [x] DV-46 Which data a strategy reads: fields, names, dates, gaps, last change, and what breaks if a field goes. What it reads, in the palette
- [x] DV-47 Own data as a named, versioned table used in code by name, with its date column checked for look-ahead. Data, Yours: each column is a field `own_table_column`, known from the session after its date
- [x] DV-48 Data pinned to a run: any old run gives the same numbers after the data was corrected, or says what moved. Checked by run it again; what moved is named, with the trades it changed

### Runs and research

- [ ] DV-49 Run queue: many at once, order, pause, retry, time and memory per run, email or push when done. **Partly.** Queue with next, pause, cancel, retry, time for each run and a notice when one ends. Left: memory per run, and email (needs a mail key).
- [x] DV-50 One table of every run in a project, with any column of settings and results, saved filters, groups and charts of one against another. On the Runs page
- [x] DV-51 Compare up to ten runs: settings, code, equity, trades, with only what differs shown
- [x] DV-52 Family tree: which run came from which, with the count of tries at each branch
- [x] DV-53 One click makes any run again from its record alone: code, settings, data, library versions, seed. Run it again, or check that it comes out the same; when it does not, what moved since is named
- [x] DV-54 Doctor: after each run a ranked list of faults with the bar, the count and the fix (dangling stop after a target, orders in warm-up, cash refused, flat for months, one trade makes the profit, slow line). The nearest rival names 20 kinds. 28 kinds in all, with the ones a backtest already flagged; each names its day and symbol and opens on the chart
- [x] DV-55 Board of ideas: Idea, Research, Backtest, Validate, Paper, Live; cards move when a workflow passes and say why when they stop. On the Projects page
- [ ] DV-56 Research log: a dated page per project where runs, charts and tables are dropped in and stay linked. **Partly.** Runs. Left: charts and tables.
- [ ] DV-57 Workflow editor as a drawing: steps side by side, if and else, repeat over a list, one workflow inside another, own Python step, wait for approval. **Partly.** Waits for approval, one workflow inside another, kept numbers. Left: drawing it, steps side by side, if and else, repeat, own Python step.
- [ ] DV-58 More ways to start a workflow: new data, a push, an alert, a file, a web address; more steps: preview, report, send (finishes CX-53). **Partly.** New prices, an alert, another workflow. Left: a push, a file, a web address (needs a key); steps preview, report and send.
- [x] DV-59 Workflows kept as a file in the project and reviewed like code. A file each in the project, in its history and its diffs
- [x] DV-104 One "Needs you" page: finished runs, failed checks, waiting approvals, conflicts and alerts, across all projects; settle, put off until a time, or archive (T3 Code, Synara). Settled with E, put off with S; runs waiting for approval come with DV-57
- [ ] DV-105 Tasks of your own with a due date, tied to a strategy, run or line. **Partly.** Tasks with a date, tied to a run. Left: tied to a line of code.
- [x] DV-106 Random search with the same number of tries beside every sweep and every find: what was found has to beat what luck finds. Random strategies with as many trades, days held and sides, as many separate tries; the share of such searches that do as well stands beside the sweep and the rule finder
- [x] DV-107 A result carries its evidence: number of tries behind it, how many years of new data would be needed to be sure, and what was seen of the hold-out. On every backtest and validation
- [x] DV-108 Hold-out that answers only pass or fail, with a fixed number of questions; the numbers open to a person, once, and are marked as seen. Five questions for each strategy, three of them for agents; the numbers are refused to agents
- [x] DV-109 Ideas written down before they are tested, with what would prove them wrong; they need less proof than something found by searching. In Build and beside the result; written before the first test needs a t of 1.65, found by searching 3

### Libraries and extending

- [ ] DV-60 More Python packages from a checked list, per project, with versions pinned and shown. **Later.** Each package widens the closed box.
- [ ] DV-61 Shared code as a package of your own: version, docs from the comments, which strategies use it, what an update changes in their results. **Later.** Files are shared through the Library.
- [ ] DV-62 Own commands, panels, checks and output cards in Python or TypeScript, in a closed box, turned on per project. **Later.** Needs the closed box for screens.
- [ ] DV-63 Own lint rules ("no trade without a stop") that run in the editor and in a workflow. **Partly.** Seven to choose from for each project, looked after by workflows and agents. Left: rules written by yourself.

### Outside the browser

- [x] DV-64 `atlas` on your own computer: get, change, send, run and follow, with the same words as the Console. `tools/atlas.py`, one file with nothing to install
- [ ] DV-65 VS Code and JetBrains: types and docs for `ctx`, run and debug here from there. **Later.** Agents and the command line come first.
- [ ] DV-66 Python package to run a backtest on your own machine with your own data, giving the same numbers. **Later.** Needs the data to travel.
- [ ] DV-67 API keys per use with limits and a log; web hooks out; a page that shows each call. **Later.** Needs keys.
- [ ] DV-68 Install as an app: own window, works on a plane for editing, sends when back online. **Partly.** Installs as an app. Left: work without a connection.
- [ ] DV-110 Keys and passwords read from a password manager or kept locked away; code gets the use of one and never sees it. **Later.** Nothing here holds keys.

### Working with others

- [ ] DV-69 Roles per project: see, comment, change, run live. **Later.** Needs accounts.
- [ ] DV-70 Two people in one file with cursors, follow, and hand over. **Later.** Needs accounts.
- [ ] DV-71 Review: ask for one, comments on lines and on trades, approve; Live can ask for an approval first. **Later.** Needs accounts.
- [ ] DV-111 Link for one guest: sees one run or project live, no account, ends by itself; what they write waits for your yes (T3 Code). **Later.** Read-only links are there.
- [ ] DV-112 Point at a place on any page or chart and leave a comment that opens at that very place (Amp). **Later.** Needs accounts.
- [x] DV-113 Log of who and what changed each thing, with filters and export

### Pine, new at TradingView since the last pass

- [ ] DV-72 `tile.table` and `tile.chart`: a script's own tables and charts in a panel, December 2026. **Later.** Too new in Pine.
- [ ] DV-73 Tables of a script moved to the bottom panel, where text can be copied, September 2026. **Later.** Too new in Pine.
- [x] DV-74 A script run over every name of an index, not only a watchlist, August 2026. The 100, 500 or 1,000 most traded
- [ ] DV-75 `once`, search in arrays of own types and the newer line wrapping checked against the notes. **Later.** Not checked against the notes.
- [ ] DV-76 `request.currency_rate`, `request.economic`, `request.seed`, `ticker.renko` and its kind. **Partly.** Currency rates. Left: economic figures, seeds, and bars of price kinds in `ticker`.
- [ ] DV-77 Time at price and session profile as studies over any chart type, not only as a chart type. **Later.** Profiles are chart types today.
- [ ] DV-78 The code panel floating, at the right, at the bottom or in its own window. **Partly.** At the right or the bottom. Left: a window of its own.

### Agents (on the user's own plan)

Read for this part on 2026-12-26: T3 Code (user and internal docs), Synara, Amp, Orca, Cursor, Claude Code, VS Code agents, QuantConnect agents (their pages on the main features, not every page), the Agent Client Protocol, three feature matrices, posts by people who run many agents, and the abstracts and parts of six papers of 2026 on agents that look for strategies. T3 Code and Synara are under the MIT licence: code can be used if its notice stays; their names and logos cannot.

What people who run many agents say goes wrong: they become the queue for reviews, changes that pass alone and fail together, decisions made in one talk and unknown in the next, "done" that is not done, and cost. Items DV-83, DV-104, DV-127, DV-130, DV-131, DV-134 and DV-118 are there for these.

#### Your own agent and account

- [ ] DV-80 Use the Claude, ChatGPT or other plan you already pay for: an agent on your own computer connects to ATLAS and nothing is billed here. Works first with T3 Code, Claude Code, Codex and Cursor. **Partly.** Claude Code works inside with the sign-in it has on the computer; any other connects by the MCP address. Checked with a stand-in that speaks its format, not yet with the real one.
- [ ] DV-93 What an outside agent can do here over MCP: read and write files, scripts, projects, branches and runs, check Python and Pine code, start a run and be told when it ends, take a chart as a picture. Nine tools exist **Later.**
- [ ] DV-114 Sign-in for outside agents with a level each (read, change code, run, all), an end date, and one click to take it back **Later.**
- [ ] DV-115 Any agent that speaks the Agent Client Protocol runs inside our window, from its public list **Later.**
- [ ] DV-116 Own API key for those without a plan: kept locked, never shown again, never sent to the browser; also a local model or a company gateway **Later.** Left out on purpose: nothing here asks for, reads or keeps a key.
- [ ] DV-117 Change the model or the agent in the middle of a task; the next one gets the task, the decisions and the state of the code. **Partly.** The agent, role and model can be changed at any turn; the next gets the work as it stands. Left: it does not get the talk.
- [ ] DV-118 What each agent used: tokens, estimated cost, plan limits and when they reset; a cap by day, project and task. **Partly.** Tokens and estimated cost by thread, caps on tries and time. Left: plan limits, a cap on money, totals by day.

#### Talking to it

- [ ] DV-81 Threads beside the code: ask, plan or do. Files, lines, runs, trades, bars, a stretch of the chart and other threads are added with `@` or dragged in. **Partly.** Ask, plan or do; files and runs with `@`. Left: beside the code in Build; trades, bars, a stretch of the chart, other threads.
- [x] DV-119 Send while it works: steer now or wait in line; edit, reorder and drop what waits; draft kept for later
- [x] DV-120 Plan first: it asks its questions, writes a plan you can edit and comment on, and starts on your yes. The plan stays with the project. Kept with the thread
- [x] DV-121 A goal that it works towards over many turns until a check passes, with pause, change, a limit on turns, and "stuck" said aloud after three tries
- [ ] DV-122 Side question that does not enter the main thread; go back to an earlier message and take another way; copy a thread from any point. **Partly.** Back to an earlier message and say it anew. Left: side question, copy of a thread.
- [ ] DV-82 Suggestions as you type, an edit of the selected lines, and the next edit offered. With B-140 **Later.**
- [ ] DV-123 Answers can hold live charts, tables, runs and buttons, not only text; a note or report fills in as it is written **Later.**
- [ ] DV-96 Voice, pictures, and a drawn region of a chart as the question; answers read aloud **Later.**
- [ ] DV-124 Explain anything pointed at: a line, a trade, a paused bar, a number of a report (EX-29) **Later.**
- [ ] DV-125 Long threads are shortened by themselves without losing decisions; a recap, search in all threads, pins, export. **Partly.** Search by title, pins, export. Left: shortening, recap, search in the talk.

#### Its work and yours

- [x] DV-83 Changes as a diff to take or refuse by block or line, beside the backtest before and after: return, Sharpe, fall, trades gained and lost, grade. The grade when it was validated
- [ ] DV-126 Comments on a changed line, a trade or a point of the equity curve go back to it in one message. **Partly.** A line. Left: a trade, a point of the curve.
- [x] DV-84 A point to go back to before each turn, for code, settings and the talk itself (DV-97)
- [x] DV-127 It proves its work: check, tests, a run and a picture of the chart are attached before it may say done; the check is done by the app and not by its word. Code, tests and a backtest before and after; it is refused until they pass. Without a picture of the chart
- [ ] DV-128 Four levels of freedom: ask for all, edit freely, safe steps freely, all. Set by project, and by kind of step. **Partly.** Four levels and by kind of step, for each thread. Left: set once for a project.
- [x] DV-88 Walls that no level opens: Live and money, the hold-out, other projects, deleting, the network outside a list. Kept by the server and not by the prompt. It has 16 tools and none of them reaches these
- [x] DV-129 What it does is seen as it goes, folded to one line for each step, with quiet, normal and full views
- [ ] DV-94 Record of each turn: steps, files, runs, tries, cost, and playback. **Partly.** Steps, runs, tries, tokens. Left: playback.

#### Many at once

- [ ] DV-85 Several agents, each on its own copy (DV-98) and branch; a list and a board say working, needs you, ready to look at, done. **Partly.** Each on its own copy, in a list and on a board. Left: a git branch for each.
- [ ] DV-130 Before they start, each task names the files and settings it owns; two that touch the same ones are put one after the other **Later.**
- [ ] DV-131 A decision made in one thread reaches the others that depend on it **Later.**
- [x] DV-86 The same task to several models or agents: results in one table on the same data, keep one, drop the rest. All tries of all of them count. Side by side in the thread
- [ ] DV-132 One agent hands parts to helpers with their own talk and limits, waits without spending, and puts the parts together **Later.**
- [ ] DV-133 A script or drawing of steps with agents, code, questions and approvals in it, that survives a restart. The workflow page (DV-57) with an agent as a step. **Partly.** An agent is a step of a workflow. Left: loops, and going on after a restart.
- [ ] DV-134 One merge line: agents deliver, the app tests each against the newest main and shows only what passed (DV-99) **Later.**
- [ ] DV-91 Agents that start on a time, new data, a finished run, an alert, a card moved on the board, a pull request or a web hook; quiet when nothing changed. **Partly.** Through a workflow: a time, new prices, an alert, a saved version, another workflow. Left: a finished run, the board, pull requests and web hooks.

#### Roles made for trading

- [ ] DV-135 Researcher: reads papers and posts, writes the idea with its source, why it should work, and what would prove it wrong (DV-109). **Partly.** The role is written, not yet tried with a model. Left: reading papers.
- [ ] DV-136 Builder: writes the strategy and its tests from that page. **Partly.** The role is written, not yet tried with a model.
- [ ] DV-87 Doubter: a second agent, of another make if you have one, that only tries to break it: look-ahead, costs, one lucky trade, one lucky year, crowding, a factor in disguise. **Partly.** Works without a model: check, tests, run, faults, grade. Its role for a model is not yet tried.
- [ ] DV-137 Debugger: makes the fault happen first, names causes and rules them out with the debugger, repairs the smallest one, plays it again (DV-103). **Partly.** The role is written, not yet tried with a model. Left: the debugger as a tool.
- [ ] DV-138 Tuner that works from the run doctor (DV-54) and stops when more tries would only fit the past. **Partly.** The role is written, not yet tried with a model.
- [ ] DV-139 Watcher of paper and live runs: says when results leave the expected band, and proposes; it never trades **Later.**
- [ ] DV-140 Translator: Pine, MetaTrader, NinjaTrader, QuantConnect and plain words to a strategy here, trade by trade compared with the original. **Partly.** The role is written, not yet tried with a model. Left: trade by trade against the original.
- [ ] DV-141 Roles of your own: name, task, tools, model, limits, memory. **Partly.** Name and task. Left: tools, model, limits and memory of its own.

#### Honest results (what no other agent tool has)

- [ ] DV-142 Look-ahead cannot be written: an agent only gets fields and calls that carry their date. Counting tries does not catch a leak (Gencay 2026: a leaking signal passed every luck test) **Later.**
- [x] DV-143 It never sees numbers of the hold-out, only pass or fail, a few times (DV-108). Today our tool shows them on each of three looks. Agents told to raise a validation score reached t = 15.7 on pure noise in a minute (Sobti 2026). The numbers are refused by the server, also over MCP
- [x] DV-144 Every run of every agent, model and helper is counted against the idea, also the failed and thrown away ones
- [ ] DV-145 The same number of random tries is run beside it (DV-106). In one study agents did no better than that (Li 2026). **Partly.** Beside each sweep it runs. Left: beside its single runs.
- [ ] DV-146 The model has read the past: each result says how much of the test lies after the training date of the model used, and only that part counts as new. **Partly.** The date you give for its model stands on the result. Left: the share of the test after it.
- [ ] DV-147 Names and dates can be hidden from the agent, so it cannot use what it remembers of a company or a year. **Partly.** In what runs and the strategy say. Left: names written in the files themselves.
- [ ] DV-148 Finds are locked with a date and followed on new days; a page shows how past finds of each model and role held up **Later.**
- [ ] DV-149 Test set of tasks with known answers, false ideas among them, to compare models and roles before trusting them **Later.**

#### What it knows

- [ ] DV-89 Rules, skills and memory by project, in files you can read, change and keep in git; `AGENTS.md` and `CLAUDE.md` are read as they are. **Partly.** Rules by project. Left: skills, and `AGENTS.md` read as it is.
- [x] DV-150 It reads our own docs, the field list and the examples through tools and not from memory; made-up calls are caught before you see them
- [x] DV-151 Memory of what was tried and why it failed, so the same dead idea is not tested again. It reads the log of the project and earlier runs, and writes what it learnt
- [ ] DV-90 Hooks: a check that runs before or after a step and can stop it (no trade without a stop, format, tests) **Later.**
- [ ] DV-92 Other tools and data through MCP, web search and papers, each allowed by name and by project; what comes from outside is treated as text, never as orders **Later.**
- [ ] DV-152 Saved prompts with blanks, as commands and as links; share with the team **Later.**

#### Everywhere

- [ ] DV-95 Phone: read, answer, approve, stop, see the before and after; a notice when one needs you. **Partly.** All of it fits a phone. Left: a notice with the page closed.
- [ ] DV-153 It goes on when the computer is off, in a closed machine of its own with only this project and a limit on time and money **Later.**
- [ ] DV-154 Start and answer from Slack, Discord, Telegram, mail or a GitHub comment **Later.**
- [ ] DV-155 The same from the command line and from code: start, wait, read, answer (`atlas agent`). **Partly.** `atlas agent` starts one, shows its steps and asks you. Left: from code.
- [ ] DV-156 Several people in one thread, with whose key pays and who may approve **Later.**
- [ ] DV-157 AI can be turned off for a person, a project or a company, and then nothing of it shows. **Partly.** One switch for all. Left: by person or project, and taking the page out of the menu.

### Where it ends (2026-12-26)

Nothing of this pass is left to start. What is partly done says what is missing on its line, and the rest is Later with its reason. First when Studio is opened again: try the agents with a real Claude Code, then what needs keys (pull requests, web hooks, mail), then accounts and sharing.

## Backtest (`/studio/backtest`)

### Run record

- [x] K-12 Run record: strategy, version, dates, capital, fill, costs, seed, engine and data version, time and memory, both hashes; Reproduce, and Duplicate and edit
- [x] K-13 Immutable run record: code hash, params, data version, execution model, engine version, seed, timing; a re-run gives the same numbers
- [x] K-38 Properties list: every setting used and the data version

### Overview

- [x] K-43 Hero: net return vs benchmark, drawdown shading, hold-out boundary line
- [x] K-44 Cost ladder 1×, 2×, 4× beside the hero
- [x] K-45 Tabs Overview, Trades, Returns, Risk, When, Names, Paths
- [x] K-14 Stat tiles: pick any 12 of 71 statistics, each with its formula on hover; Every statistic shows them all
- [x] K-15 Add PSR, expectancy, fees total, volume traded and capacity to the stat strip
- [x] K-16 All, Long and Short toggles on every metric
- [x] K-17 Zoom any chart, or pick 1, 3, 5 or 10 years, and every statistic and the trade list recompute for those dates, beside the whole run
- [x] K-18 Benchmark overlay: log or linear, % or $; regime shading; trade markers toggle
- [x] K-50 Start-date card: CAGR by start date with the My limits pass marked
- [x] K-51 Survivorship delta: delisted names kept vs survivors only
- [x] K-33 Warnings card: look-ahead suspicion, fewer than 30 trades, top trade above 20% of profit, parameter at range edge, costs above 50% of gross, survivorship note, data gaps
- [x] K-36 Benchmarks: any symbol, equal weight, cash, a fixed mix such as SPY 60, AGG 40, or another saved strategy; alpha, beta, information ratio and tracking error against each

### Trades

- [x] K-23 Trades: 100,000+ rows; column toggles; filters by result, side, exit, tag, symbol search and zoomed dates; export CSV and Parquet
- [x] K-24 Per-trade drill: chart with entry and exit bars, rule values at entry and exit, MAE and MFE; Debug the signal pauses the code on that bar
- [x] K-25 Trade analytics: P&L by symbol, tag, exit, side, weekday, month, year and days held, following the filters; regime and streaks on their own cards
- [x] K-26 What-if exit overlay (stop or target change), flagged as approximate
- [x] K-39 Tabs: Overview, Trades (with orders), Returns, Risk, Holdings, Costs, Luck, Compare, and Run with the record, code, logs, plots and settings
- [x] K-42 Orders filled, partly filled, refused and cancelled, with the reasons

### Returns and risk

- [x] K-19 Rolling 6, 12 and 36-month windows for return, Sharpe, volatility and beta
- [x] K-20 Return distribution with a normal overlay; best and worst day lists
- [x] K-21 VaR and CVaR at 95 and 99, tail ratio, Ulcer index, beta and correlation to benchmark, leverage, concentration
- [x] K-22 Stress periods that fall inside the run (Q4 2018, Covid, 2022 and any other named crisis the data covers)
- [x] K-34 Run-ups table, mirror of the drawdown table (top 10: start, trough, recovery, length)
- [x] K-35 Capital efficiency: cash idle %, gross and net exposure over time, margin used, buying-power headroom
- [x] K-52 Capacity card: one number, impact curve in Table view
- [x] K-53 Seasonality: month-of-year hit rate

### Costs and fills

- [x] K-27 Costs: commission, slippage, borrow and interest on borrowed cash; the break-even multiple
- [x] K-28 Cost slider 0× to 3×, recomputed from each day's recorded cost
- [x] K-29 Execution presets (US retail, US per share, small caps, crypto) and custom commission, per-share and minimum fees, slippage by bps and by the day's range, borrow, interest, volume cap, leverage, lot and tick size; a strategy can set its own in code

### When and which names

- [x] K-46 Timeline: regime strip under the equity curve
- [x] K-47 Conditions table: market trend, volatility, drawdown known the night before
- [x] K-48 Holdings: P&L treemap by name and names held over time
- [x] K-54 Names: per-name results and top contributors
- [x] K-57 When tab: return and Sharpe per regime, trades per regime beside each bar

### Paths

- [x] K-31 Trade Monte Carlo methods: resample, reshuffle, blocks, miss 10%; 250, 1,000 or 2,500 paths
- [x] K-32 Confidence-level table at 80, 90, 95 and 99 percent for the trade Monte Carlo
- [x] K-49 Rule check: target, daily loss, max drawdown and min days from every monthly start (ring and table)
- [x] K-55 Ruin table: P(drawdown above each threshold)

### What people pay for (prices read 2026-12-24)

- [x] K-58 Money added or taken out on a schedule, with the return on the money really put in and the safe yearly withdrawal (testfolio Pro, $15 a month)
- [x] K-59 After fees and tax: yearly fee, performance fee, short and long-term rates typed by the reader, as one more equity line; an estimate, not advice (Portfolio Visualizer, $30 a month). Replaces OD-18
- [x] K-60 Report with own name, logo, colours, sections and fine print (Portfolio Visualizer, $30 a month)
- [x] K-56 Losing streaks: 95th percentile

### Backtest, second pass (research of 2026-12-24)

Read for this: TradingView's strategy report, QuantConnect, AmiBroker, RealTest, Wealth-Lab 9 with Power Pack, TradeStation, MultiCharts, Portfolio123, vectorbt PRO, NautilusTrader, Jesse, freqtrade, Lumibot, Quant Analyzer, Build Alpha, testfolio, Portfolio Visualizer, GNG, Quantpedia, Composer, the SBAI and allocator checklists, the papers on price impact and spreads, and what traders asked for on Reddit and on six vendor forums in 2025 and 2026.

#### Why it made money

- [x] K-62 What each rule adds: every condition, exit, filter, ranking and size rule taken out one at a time and the account traded again. No tool found sells this; the SBAI checklist asks for it
- [x] K-63 Any value at entry: a formula read on each trade's signal day, trades split into groups by it, and the account if only a range had been taken (Wealth-Lab Power Pack, $49.95; asked for by users of cTrader and Gainium)
- [x] K-64 What separates the winners: about 40 values ranked, with the chance that the best of them is luck
- [x] K-65 Signals it could not take: what they would have made next to the ones taken, and the same signals picked at random (Wealth-Lab, AmiBroker)
- [x] K-66 Which branch of the rule fired: profit for each side of an "or"
- [x] K-67 Profit between any two dates by name and side, so each drawdown says who caused it (GNG, Zipfolio)
- [x] K-68 The book on any day: positions, weights, cash, orders and what each rule read that night (asked for on Reddit as a point-in-time audit)
- [x] K-69 Inside the average trade: gain by day held for winners and losers, and the edge ratio by day (Build Alpha)
- [x] K-70 Map of stops against targets on the trades of the run (Wealth-Lab Perfect Exits)
- [x] K-71 Trade efficiency at entry and exit, and outlier trades (TradeStation, TradingView)

#### Is the money real

- [x] K-72 Slippage that knows the order: half the spread read from the dollars a name trades in a day, plus price impact that grows with the root of the order's share of the day (Portfolio123). The spread is an estimate; daily bars hold no quotes
- [x] K-73 Results by account size, $10K to $1B, traded again with that impact, and the size where the edge halves (QuantConnect gives one number)
- [x] K-74 Every order against the day's volume, and the days it would take to sell
- [x] K-75 Interest on idle cash
- [x] K-76 Whole shares or lots
- [x] K-77 Fills at the next close or the day's average price as well; how many days held both the stop and the target, and the result if the target had come first
- [x] K-78 Constant size next to compounded, so growth from bigger bets is not read as skill (asked for on Reddit; NautilusTrader)
- [x] K-79 Benchmark at the same risk, and the strategy divided by the benchmark
- [x] K-80 More or less of it: leverage with interest, a steady volatility, and switching off in a slump, with the cost of switching (Quant Analyzer equity control)
- [x] K-81 Other ways to size the same signals, nine side by side (Quant Analyzer, Wealth-Lab)

#### How sure

- [x] K-82 A range for every statistic, from redrawn blocks of days
- [x] K-83 Rebalance day: a weekly or monthly strategy run from every other day, and spread over all of them (Newfound)
- [x] K-84 Your own statistic, by formula, as a tile (AmiBroker, RealTest)
- [x] K-85 Another 25 statistics: K-ratio, return over exposure, recovery factor, M squared, CDaR, pain index, Sterling, Burke, Sharpe corrected for days that move together, track record needed, months ahead of the benchmark, losing days in a row, days between trades, profit without outliers and more
- [x] K-96 More reasons to doubt a run: most of the profit from the last quarter of it, days with both stop and target, orders too large for the name, growth that is only compounding

#### When

- [x] K-86 Your own condition: any formula on the market, with the results while it is true and while it is not
- [x] K-87 Calendar effects: weekday, day of the month, turn of the month, before holidays, options week (Quantpedia Pro)
- [x] K-88 Your own periods beside the named crises, each with its lines, and twice as many named ones
- [x] K-89 Every year in one table: return, benchmark, Sharpe, worst fall, trades, win rate, turnover and costs
- [x] K-90 The strategy's months against the market's, with the beta in months up and down

#### Compare and keep

- [x] K-91 Two runs compared: the settings that differ, the statistics, and the trades only one of them has, with the money each made (asked for on TraderWe and planned there)
- [x] K-92 Every run of a strategy with a name, a note and a star
- [x] K-93 The whole run as one Excel file, a sheet for each output
- [x] K-94 A trade list or a line of returns from another tool, read as a run (Quant Analyzer)
- [x] K-95 Every card on the same engine as Validate: named columns, its own settings kept, any chart, own outputs, Python
- [x] K-97 A backtest in half the time: start dates, cost steps and survivors run side by side

### Backtest, third pass (research of 2026-12-25)

Read for this: Rearview (new in 2026, its full documentation), Essentia, Inalytics, SEI Novus, Arcana and SkillMetrics (what funds pay for), Bloomberg BQuant, FactSet Alpha Testing, RealTest, AmiBroker, Build Alpha, QuantAnalyzer, QuantConnect, Portfolio123, Composer, Trade Ideas, FinzData, TextToQuant, Etalon and FactorBench, the request boards of Portfolio123 and Wealth-Lab, allocator checklists (SBAI, Qlumina) and papers of 2026. Sources and prices are in COMPETITORS.md, sixth pass. Items already here were left out. **Top** marks the ten worth most.

#### Which decisions made the money

- [x] K-98 **Top** Skill by decision: what choosing the names, the entry day, the size, adding, trimming and the exit day each added in money, against a neutral choice for each, with how often it was right and the chance it is luck (Essentia, Inalytics; sold to funds by quote)
- [x] K-99 **Top** After the exit: what each trade did 5, 10, 20 and 60 days after it was sold, by exit reason and against the market, so an exit that sells too early or too late shows (Essentia exit timing)
- [x] K-100 The life of an edge: gain over the benchmark through the life of a trade, its peak and its fade, and the account if every trade had ended at the peak found on earlier years only (Essentia found the average position lost 4 points from its peak)
- [x] K-101 Do the big bets earn more: trades by size at entry in five groups, and the same trades at equal weight (Novus)
- [x] K-102 **Top** What is lost on the way: every signal's average gain, then only those that found room, then with our exits, then after costs, as steps down (Rearview Capture)
- [x] K-103 Same entries and exits with the side drawn at random, for strategies that go long and short: what the choice of side adds (Anirudh 2026)
- [x] K-104 Two values at entry at once, as a map of average trade and count (the double sort asked for on Portfolio123)

#### One run is one draw

- [x] K-105 **Top** Every run made 200 times more with equal ranks taken in another order, fills moved inside the day, one entry in ten a day late and costs from half to double. The range shows behind the equity line and beside CAGR, worst fall and Sharpe, on its own (Rearview)
- [x] K-106 Leave a trade out: the run made again without it, where the two part, and which later trades changed because of it (Rearview Forks)
- [x] K-107 **Top** Why it did not buy X: every candidate on a day with its rank and what became of it: bought, no room, no cash, already held, too thin, dropped by a filter (Rearview)

#### Is the change real

- [x] K-108 **Top** A verdict on each change: a run set as the baseline, and every later run of the strategy says in words whether the difference holds, is inside the noise or is probably luck (Rearview)
- [x] K-109 **Top** Before the run: the Sharpe the next try needs to count, given every try already made on this data, beside the Run button (Rearview; Optimise has this for sweeps only)
- [x] K-110 What each kind of rule has done for you: the Sharpe a stop, a trend filter or a ranking added every time it went in or came out, over all your strategies (Rearview Research memory)
- [x] K-111 Every version you tried, run on the days since you tried it, and how often the one you kept beat the ones you dropped. Works on the sealed days now; on new days once the daily update runs (DR-3)
- [x] K-112 Trade a region, not a point: a good area of a sweep run as one strategy, up to 64 settings with equal money and orders netted (Rearview Blends)
- [x] K-113 One condition tested before there is a strategy: what followed every day it held against the same names on other days, with a band, the hit rate and every event; counted as a try (Rearview Claims)

#### Can the prices be trusted

- [x] K-114 **Top** Profit that rests on doubtful prices: trades whose entry, exit or stop touched a suspect print are listed, and the run is made again without them (Validate checks the data, not the money that came from it; Gatto 2026 measures the problem)
- [x] K-115 A warning when a rule compares a price with a fixed amount, such as `close > 5`: adjusted prices are not what traded that day, so the rule sees the future (RealTest keeps as-traded prices for this)
- [x] K-116 After a data update: every kept run made again, with which results moved, by how much and through which trades. Needed for the move to the full market file

#### Against real life

- [x] K-118 **Top** Your broker's fills beside the backtest of the same days: missed trades, late ones, extra ones and price paid, each in money (asked for on the AmiBroker, Portfolio123, Wealth-Lab and QuantConnect boards; Rearview, RealTest). Works from a file. Joined with L-22
- [x] K-119 **Top** Before and after a date: every statistic on both sides of the day you froze the rule or changed it, with the chance the difference is noise (Portfolio123 request, 1,378 views)
- [x] K-120 Your limits through the run: how close gross, one name, one sector and the fall came to each, and every breach with its date and cause (allocator reports)
- [x] K-121 Room by year: the money the strategy could have carried in each year, not one number for all (QuantConnect capacity chart)
- [x] K-122 Costs of being short that depend on the name: dearer borrow for small, thin or jumpy names, and names that could not be borrowed at all, by a rule you set. An estimate, since daily files hold no borrow rates

#### Read and hand over

- [x] K-123 One clock: equity, fall, money invested, market state and a bar for each trade by name on one timeline; a stretch dragged on it is measured everywhere (Rearview, Zipfolio)
- [x] K-124 Notes and marks on the equity line: your own text on a day, version changes and money in or out (Composer; asked for at Wealth-Lab)
- [x] K-125 Simulated, paper and live days never drawn as one line: a visible seam in every chart and report (Qlumina, SBAI)
- [x] K-126 The investor's questionnaire filled in from the run: the SBAI backtest questions answered with our numbers, and blanks where only you can answer
- [x] K-127 Files ready for quantstats and pyfolio: returns, fills and positions (Rearview)

### Export and customise

- [x] K-37 Report export: a paper in the reader's own order, printed or saved as PDF, from templates (Short, Investor, Everything or saved ones)
- [x] K-40 Customise: KPI set and order (shared with Backtest), tab order, default benchmark, report template, number formats, colour-blind palette

### Results extras (from DEV_IDEAS and FEATURES_AND_OUTPUTS)

- [x] EX-43 Long and short equity as two curves with their own stats
- [x] EX-44 Profit waterfall: gross gains, losses, fees, slippage, net
- [x] EX-45 Event study: average path 20 bars either side of entries
- [x] EX-46 Orders list: submitted, filled, partial, rejected and cancelled, each tied to its signal
- [x] EX-47 Carried by: share of profit from the best 1, 5 and 10 trades
- [x] EX-48 Trade shape: MAE and MFE scatter, returns and holding time
- [x] EX-49 Report page per run: summary, tearsheet, robustness, trades, certificate
- [x] EX-51 Turnover, holding count and exposure by symbol over time
- [ ] EX-52 Sector and factor exposure, and return attribution **Partly.** Left: a check against the real factor and sector files, which are not on the build machine (tested with made-up ones)
- [x] EX-53 Your own results page in Python (`results.py`): metrics, tables, lines, bars, scatter, histogram, heatmap, text and your own tabs; five starters, autocomplete, errors in Problems at their line
- [x] EX-54 Your own HTML results page (`report.html` or `report.html()`) in a locked frame: D3 and Plotly built in, Studio's theme, source view, stop, full screen, download; a click can open a trade on the chart
- [x] EX-55 Annotate trades with `on_trade`, and reuse report blocks across strategies by importing a saved library file
- [x] K-61 Launch up to 24 runs together (one per year, name, cost profile or fill, or your own rows) and compare them in one table and on one chart

## Optimise (`/studio/optimise`)

### Setup and search

- [x] O-6 Setup sheet: checkbox per parameter, min, max, step, log scale, link rule between parameters; live count of settings and run time before launch
- [x] O-7 Objective builder: any stat, a formula with weights and penalties (sharpe - 0.01 * trades), or Python; min trades and max drawdown rule settings out; best trade-offs line for any two stats
- [x] O-8 Search methods: grid, random, Sobol, Bayesian, genetic (NSGA-II), successive halving; the same seed gives the same search. CMA-ES left out: it needs a new package and Bayesian and genetic cover it
- [x] O-9 No cap on the number of optimised parameters (checked above 3)
- [x] O-10 Budget: max settings, max seconds, stop after N tries with no better one; time estimate before launch
- [x] O-11 Data split in Optimise: a share of the period is kept unseen, shown beside every setting and never used by the objective
- [x] O-21 Cache: a setting already run for the same code, settings and data is not run again (kept in memory, cleared on restart)
- [x] O-22 Custom objective in Python: objective.py with def objective(result), run in the sandbox; errors name the line
- [x] O-23 Python strategies use all cores (2.1 times faster on 4); rules share indicators on one core, which measured faster than threads
- [x] O-24 Walk-forward in Optimise: the best setting so far is re-chosen at each step and traded on the next stretch; the pieces are joined
- [x] O-25 Custom objective written as a formula over metrics (sharpe - 0.5 × max_dd), available on every page
- [x] O-26 Constraints: min trades, max drawdown; excluded cells counted
- [x] O-32 Log-scale parameters
- [x] O-33 Time budget on a sweep
- [x] O-40 Link rule between two parameters (fast < slow)

### Reading the result

- [x] O-12 Results table: every stat, in-sample and unseen columns, neighbourhood score, robust flag; sort, filter, column picker, CSV
- [x] O-13 Heat map for any two parameters with a chosen stat; smoothing toggle; lone peaks marked, plateau outlined; a cell can be backtested or saved
- [x] O-14 Drag across the map to take a region: its middle setting and spread, then backtest it, save it or search there
- [x] O-15 Parallel coordinates view for more than 3 parameters
- [x] O-16 Scatter of stat A vs stat B coloured by parameter; histogram of outcomes across all trials (what a random pick gives)
- [x] O-18 Any setting in the table can be backtested in full; the run says which values it used and the saved strategy is unchanged
- [x] O-20 Warning when the best parameters sit at a range edge; plateau recommended over peak
- [x] O-27 Stability from the neighbourhood: neighbours' middle score, share of nearby settings within 20%, plateau or spike call
- [x] O-31 3D surface (Plotly), off by default
- [x] O-34 Spread of plateau equity curves, best one bold
- [x] O-35 Parameter map fills in as cells finish (every 5th cell)
- [x] O-36 Best trade-offs line on the scatter, for any two stats
- [x] O-37 Parameter importance bars
- [x] O-38 Settings table sorted by score, with a robust-only view

### Honesty and control

- [x] O-17 Controls: pause, resume, cancel, clone with changed ranges, zoom in on a selection, save sweep as template, pin best
- [x] O-19 The Sharpe that luck alone would reach is shown before the run and beside the answer; counts independent tries, not raw ones
- [x] O-28 Send the plateau centre to Build as a new version (adds to the ledger)
- [x] O-29 Customise: default method, objective, split, max workers, auto-run Validate on the top 5
- [x] O-30 Trial counter feeding deflated Sharpe in Validate, shown on the page
- [x] O-39 Trial cost under the hero: "this sweep added N raw, M effective trials"

### The upgrade (research of 2026-12-24)

Read, or found by search where a site blocked us (MultiCharts, cTrader): StrategyQuant X, Build Alpha, TradeStation Walk-Forward Optimizer, MultiCharts, MetaTrader 5, NinjaTrader 8, AmiBroker, RealTest, Wealth-Lab, Zorro, cTrader, Adaptrade, QuantConnect, Freqtrade, VectorBT PRO, Optuna, Ax, W&B Sweeps, several TradingView optimiser extensions, QuanterLab, and the papers named below. The product or paper an idea came from is in brackets; no bracket means we did not see it in any of these.

- The page keeps its four tabs: Answer, Unseen, Search, Table. Nothing below adds a tab, a second toolbar or a line of explanation. Setup keeps four visible choices (strategy, ranges, goal, budget); the rest sits in one Advanced group.
- Optimise chooses a setting. Validate judges it. A test that only judges belongs in Validate.
- Every extra way to search counts as tries. Nothing here may look at the sealed hold-out.

Build order: 1. Is choosing worth it (O-94 to O-103). 2. More than one past (O-80 to O-93). 3. Re-tuning (O-104 to O-114). 4. Ranges and goals (O-41 to O-79). 5. Reading, speed, history and automation (O-115 to O-162).

### Ranges

- [x] O-41 Ranges filled in from each parameter's meaning and present value, with a sensible number of steps; one click to widen or narrow (StrategyQuant automatic mode)
- [x] O-42 Parameters that are not numbers: on or off, a list of choices, and a typed list such as 10, 20, 50, 100, 200 (TradingView extensions, Zorro)
- [x] O-43 Rules as parameters: switch a block on or off, swap one indicator or exit for another, and search over the versions (VectorBT PRO, StrategyQuant)
- [x] O-44 Run settings as parameters: the day entries are allowed, number of positions, sizing, stop types, entry delay (StrategyQuant, Freqtrade). Bar size is not one: the prices held are daily
- [x] O-45 Parameters that only exist when another is on: the trailing distance is searched only with the trailing stop on (Optuna, VectorBT PRO)
- [x] O-46 Several link rules at once, and a parameter worked out from another (slow = fast × 3), with the count each rule removes (Zorro, RealTest)
- [x] O-47 Long and short share one value or get their own, per parameter (StrategyQuant)
- [x] O-48 Per cent steps, so 10 to 11 and 100 to 110 are the same move; says when steps are so fine that neighbours make the same trades (Zorro)
- [x] O-49 Same dates for every setting: the longest look-back in the search is the warm-up for all, so a slow average is not scored on a shorter period (Zorro warns of this trap)
- [x] O-50 Too few trades for the number of parameters, said before the run: at least 40 trades per parameter and window (Zorro)
- [x] O-51 Ranges copied and pasted as text (5..25:5), and saved sets of ranges per strategy (TradeStation, MetaTrader 5)

### Search

- [x] O-52 Automatic method: grid when it fits the budget, else the best learner for the number and kind of parameters; the choice is stated (Optuna AutoSampler)
- [x] O-53 Coarse to fine: a wide first pass, then finer steps around the best plateau, in one run (VectorBT PRO)
- [x] O-54 In stages: entries, then exits, then size, each stage holding the last one's plateau (StrategyQuant sequential, Zorro)
- [x] O-55 One parameter at a time, picking the middle of its flat part, for strategies too slow to search together (Zorro ascent)
- [x] O-56 Search for the plateau itself: the learner scores a setting by its expected neighbours, so tries go to wide hills and not to spikes
- [x] O-57 Two to four goals searched together (NSGA-II, NSGA-III), giving the best trade-offs line directly instead of one winner (NinjaTrader, Optuna)
- [x] O-58 Best setting for each style: a map of holding time against trades per year, with the best setting in every box, for picking settings that differ (quality-diversity search)
- [x] O-59 Start from what is known: the present setting, saved settings and an earlier sweep are tried first (Optuna)
- [x] O-61 Stop when little is left to gain: the search ends when the expected improvement is smaller than the noise (Optuna terminator)
- [x] O-62 Same answer twice: repeat the search from five random starts and show whether they land on the same hill
- [x] O-63 Advanced controls for each method: population, generations, mutation, first random tries, explore against refine (TradeStation, cTrader)

### Goals and limits

- [x] O-65 More ready goals: SQN, straightness of the equity line, recovery factor, expectancy, pessimistic return ratio, tail loss, time under water, return over exposure (StrategyQuant, Zorro, MetaTrader 5)
- [x] O-66 Against a benchmark: excess return, alpha, information ratio, or beating buy and hold at the same risk
- [x] O-67 Several goals mixed by rank with sliders, so a large number in one cannot drown the others (Adaptrade, VectorBT PRO)
- [x] O-68 Steady goals: the worst year, the middle year, share of profitable months, or the worst of five stretches
- [x] O-69 Low end of the Sharpe instead of the Sharpe: the goal is the lower bound given the length and shape of the record, which rewards evidence over luck (bootstrap robust optimisation, arXiv 2510.12725)
- [x] O-70 Without the lucky ones: the goal is scored with the best trades or best days removed (Zorro)
- [x] O-71 Goal measured after twice the costs (QuantPulse friction test)
- [x] O-72 Recent years count more: a half-life on the score, off by default (Zorro)
- [x] O-73 Close call rule: when scores are within a few per cent, take the lower turnover, tighter stop or simpler setting (Zorro bias)
- [x] O-74 Any number of limits on any statistic, hard or as a penalty: exposure, turnover, losing streak, beta, names held (QuantConnect, NinjaTrader)
- [x] O-75 Limits that must hold in every year or stretch, not only on average
- [x] O-76 Funded-account rules as a goal: chance of reaching the target before the daily or total loss limit (Roboquant, QuantPulse)
- [x] O-77 Good for the portfolio: score a setting by what it adds to the strategies already held, not alone
- [x] O-78 Try a formula or objective.py on the last run before the sweep starts; names complete as you type; saved goals can be named and reused
- [x] O-79 Re-rank a finished sweep by another goal at once, with nothing run again. It adds no tries, since the settings are the same ones already counted

### More than one past

- [x] O-80 Noise search: every setting is scored on the real prices and on 50 slightly altered copies; the map switches between real, middle and worst (Build Alpha's paid headline feature)
- [x] O-81 Other pasts: settings scored on block-bootstrap histories, ranked by a chosen percentile and not the average (arXiv 2510.12725)
- [x] O-82 Purged time folds: a setting's score is its middle score over folds, with a gap between them (VectorBT PRO)
- [x] O-83 Each year on its own: a small map per year, and one map of the worst year for every setting
- [x] O-84 Name by name: how many names a setting works on, one shared setting against one per name, and the cost in overfitting of the second (NinjaTrader basket, TradingView extensions)
- [x] O-85 Unseen names as well as unseen dates: search on half the names, show the other half beside it
- [x] O-86 The same sweep across universes and periods, each line opening its own map (Roboquant, QuantPulse). Prices held are daily, so there is no bar size to vary
- [x] O-87 Rebalance-day luck: each setting averaged over every start day, with the spread shown
- [x] O-88 Best setting at one, two and three times the costs on one strip, showing where the choice moves (QuantPulse)
- [x] O-89 Larger account: whether the plateau is still there at 10 and 100 times the money
- [x] O-90 Missed trades: a tenth of entries dropped at random for every setting; fragile settings fall down the list (RealTest)
- [x] O-91 Market drift taken out during the search, so the search cannot win by always being long (Zorro)
- [x] O-92 Entry one bar late, and a different fill rule, for the best settings (Build Alpha, StrategyQuant higher precision)
- [x] O-93 One robust score per setting built from the tests above, with its parts on hover; the user picks which count

### Is choosing worth it

- [x] O-94 Does tuning help at all: over walk-forward, the tuned setting against the present one, a random one, the middle of all and buy and hold. If tuning loses, the page says so first
- [x] O-95 Five ways to pick, side by side: highest, plateau, middle of all, most often chosen, present; searched and unseen results for each. The rule is fixed before the unseen part is shown
- [x] O-96 Trade the plateau, not a point: several settings held together in equal parts and saved as one strategy, compared with the single best
- [x] O-97 Settings grouped by how alike their returns are, with one pick from each group instead of ten copies of the winner (VectorBT PRO advises this)
- [x] O-98 Honest expectation: the middle result of all settings for every statistic, with the chosen setting marked on the spread (System Parameter Permutation, StrategyQuant)
- [x] O-99 Search profile with pass or fail: share profitable, average above zero, best not far from average, even spread, smooth surface; bars can be edited (StrategyQuant)
- [x] O-100 What to expect live: the winner's Sharpe marked down for tries, length and shape of the record, as a range
- [x] O-101 Chance this sweep is overfit (PBO), worked out from the returns already in memory, on this page with no extra run
- [x] O-102 Same sweep on shuffled prices: the best score chance alone gives with these ranges and this method, and where ours falls (Build Alpha permutation, MCPT)
- [x] O-103 Is the extra parameter worth it: the sweep with each parameter frozen; one that does not earn its place is named, with a button to freeze it

### Re-tuning

- [x] O-104 How often to re-tune: never, yearly, half-yearly, quarterly or monthly against how much past to use, with the best region marked by its centre and not its top cell (StrategyQuant, TradeStation, MultiCharts matrix). Shares its engine with V-17
- [x] O-105 Rolling or growing past, calendar dates, and a gap between search and trade (Wealth-Lab, VectorBT PRO)
- [x] O-106 Windows as a table and a timeline: chosen setting, searched against unseen, and the path of each parameter through time (TradeStation, AmiBroker)
- [x] O-107 Which rule picks inside each window: highest, plateau, middle of the top ten, or the group (Wealth-Lab selectors)
- [x] O-108 The cost of switching settings is charged at every re-tune, as if open positions were closed and opened again (VectorBT PRO, AmiBroker)
- [x] O-109 Judged by the t-statistic of the joined unseen returns. Walk-forward efficiency has left the page: a study with known answers found its usual 0.5 and 0.8 bars do not separate good from bad (Soloviov, wfo.marketmaker.cc)
- [x] O-110 How long a setting lasts: unseen results by months since tuning, and the point where the edge fades
- [x] O-111 Today's setting: the search on the latest window, what it would change, and the date the next re-tune is due (Wealth-Lab, Zorro)
- [ ] O-112 Re-tune on schedule after new data arrives. It writes a proposed version with the difference and never applies it alone. Needs the daily update job (DR-3) **Later.** Needs the daily update job (DR-3)
- [ ] O-113 Out-of-date alarm: a live strategy whose setting has left the plateau on fresh data is marked on Home and Live **Later.** Needs fresh prices from the daily update job (DR-3)
- [x] O-114 A setting for each market state, with the states learnt only from the past inside each window. Kept only if it beats one fixed setting on unseen data; otherwise the page says to stay with one (QuanterLab, Chan's conditional optimisation)

### Reading the result, part two

- [x] O-115 While it runs: leaderboard, best equity line so far, settings per second and time left (TradingView extensions, W&B)
- [x] O-116 Point at any cell, dot or row for its equity line and key numbers, without leaving the page
- [x] O-117 Pick two to four settings to compare: equity lines, statistics, and the trades that differ
- [x] O-118 One selection everywhere: rows picked in the table light up on the map, the scatter and the parallel lines, and the reverse
- [x] O-119 Every pair of parameters as a wall of small maps; click one to open it (Optuna contour)
- [x] O-120 The other parameters on the map: held at a value with a slider, or shown as best, middle or worst over all of them (VectorBT PRO, AmiBroker water level)
- [x] O-121 One parameter's curve with its band, and winning and losing trades under it (Zorro parameter chart)
- [x] O-122 Which parameters act together, and whether raising each helps or hurts (Optuna, W&B)
- [x] O-123 Map of the difference: searched minus unseen, this sweep minus an earlier one, or one statistic against another
- [x] O-124 Play the map through the years and watch whether the hill stays put or wanders
- [x] O-125 Does rank hold: settings in ten groups by searched score, with the unseen average of each group
- [x] O-126 Every setting's equity as one fan, with the present and the chosen setting drawn on it
- [x] O-127 Where the search has looked, and which parts of the ranges are still empty
- [x] O-128 Settings that make the same trades shown as one row, with the count
- [x] O-129 Table: colour by value, pin, star, note, several rows at once, filter by formula, group by any parameter, saved column sets (Wealth-Lab, MetaTrader 5)
- [x] O-130 Settings that failed are listed with the error and the line, and can be run again alone
- [x] O-131 The answer in one plain sentence with its two strongest reasons for and against, written by rules and not by a model
- [x] O-132 One-page report with the map, the choice and the doubts; print, PDF and read-only link

### History

- [x] O-133 Every sweep of a strategy in one list: date, method, ranges, goal, tries, chosen setting; opens at once with nothing run again (MetaTrader 5, NinjaTrader)
- [x] O-134 Compare two sweeps on the same scale, before and after a rule change
- [x] O-135 Add more: a finished sweep can be given more tries or wider ranges and runs only what is new
- [x] O-136 Results already worked out are kept on disk, so they survive a restart (MetaTrader 5 cache, VectorBT PRO)
- [x] O-137 All tries on this idea across time, with the luck bar rising beside the best Sharpe found
- [x] O-138 Exact repeat: a sweep keeps its code, data version and seed, and one click proves it gives the same numbers
- [x] O-139 Out-of-date mark when the code, data or costs have changed since the sweep

### Speed and size

- [ ] O-140 A million settings on one name: numbers only, many settings in one compiled call, spread over all cores. Target 100,000 a minute (VectorBT PRO shows a million) **Partly.** Left: the target. 20,000 settings on one name take 17.5 s on four cores, about 69,000 a minute; a sweep takes up to 100,000 settings
- [x] O-143 Queue: line up sweeps, change their order, run overnight, limit the cores used (completes O-29)
- [x] O-144 What slows it: time in indicators, rules and fills, with the one change that would help most
- [x] O-145 Notice when a sweep ends or fails, with the answer in it
- [ ] O-146 More machines sharing one sweep (MetaTrader 5 cloud, QuantConnect nodes) **Later.** One machine is enough until O-140 is measured, and it would cost money

### Workflow

- [x] O-147 Slider in Build: drag a parameter and the equity line moves with it, from settings worked out ahead
- [x] O-148 Quick sweep from Build and Backtest: one click on a parameter shows its curve in a small panel
- [x] O-149 Chain: sweep, validate the best, then paper trade, stopping at the first failure; saved and reused (StrategyQuant, Build Alpha)
- [x] O-150 Sweep any of the strategies with one setup and get a table of what survived. Shares its runner with V-31
- [x] O-151 Sweep setups saved as templates: quick look, full search, robust search; three come ready made
- [x] O-152 Choosing a setting writes down why: rule used, score, unseen result, tries, date; shown in the version history
- [x] O-153 Keys: move over the map with the arrows, Enter to backtest, S to save, C to compare

### Open to code, agents and other tools

- [x] O-154 Whole sweep from Python: start it, follow it, get the results as a data frame (QuantConnect, Wealth-Lab)
- [x] O-155 Agents can run a sweep under a cap on tries and time, get the honest answer first, and cannot open the hold-out
- [x] O-156 Results out as Excel, Parquet and JSON, with the setup and data version inside
- [x] O-157 Best setting as a ready-to-paste Pine input block for strategies that came from Pine (QuantPulse)
- [x] O-158 Bring in a results file from TradingView, MetaTrader 5, NinjaTrader or Optuna and read it with our maps and luck tests
- [x] O-159 Own search method in Python: ask for a setting, tell the score, run in the sandbox (AmiBroker, Zorro, Wealth-Lab)

### Guard rails

- [x] O-160 The sealed hold-out dates are drawn on the period and the search is refused if it touches them
- [x] O-161 Searching again after seeing the unseen part marks that part as seen, and says so on every later sweep
- [x] O-162 A sweep with no costs, a period with no bear market or a universe of today's survivors is named beside the answer

## Validate (`/studio/validate`)

### Verdict

- [x] V-11 Every test Pass, Close or Fail with its bar, number and one-line finding; bars can be changed and are kept
- [x] V-12 Profiles Quick, Standard and Full; tests can be left out and the choice is kept
- [x] V-44 One verdict with a reason chain
- [x] V-50 Verdict: reason, cap at C on few trades, next test, what would change it (no tuning advice)
- [x] V-33 Verdict is bound to the strategy version; a code change marks it stale and says so
- [x] V-40 Customise: test list per profile, pass thresholds, which tests block the verdict
- [x] V-46 Robustness tiles: pass, fail, skipped, each with reason and threshold
- [x] V-45 One-page PDF and /share/<token> link from the run header
- [x] V-32 Each test has its number, a sentence and a chart or table; simulations and seed can be set, and everything can be taken out

### Walk-forward and splits

- [x] V-13 Walk-forward anchored or rolling, with purge and re-optimise on or off
- [x] V-14 Stitched out-of-sample periods from walk-forward; efficiency; windows table
- [x] V-15 Randomised out-of-sample blocks
- [x] V-16 k-fold by time blocks with purge and embargo
- [x] V-17 Walk-forward matrix as a heat map, with how many of the ways to cut the history pass
- [x] V-39 Out-of-sample on unseen symbols: train on half the universe, test on the other half
- [x] V-49 Walk-forward efficiency, windows table with chosen parameters, drift line
- [x] V-41 A smallest hold-out can be set for every validation, not only per strategy

### Robustness

- [x] V-19 Price-path robustness: noise, vs random, vs shifted starts, vs other names, permutation (MCPT)
- [x] V-20 Noise test shows band width, not only pass or fail
- [x] V-21 Pasts redrawn from blocks of real days, and with volatility that feeds on itself (GARCH)
- [x] V-22 Trade-list Monte Carlo in Validate: reshuffle, resample, random trade skip, randomised exits, variance test; confidence table 80, 90, 95, 99
- [x] V-23 Delayed entry at 1, 2 and 5 bars
- [x] V-24 Cost stress 1× to 3× with the break-even marked
- [x] V-25 Liquidity cap as a share of volume
- [x] V-26 Partial fills, spread widening and missed fills
- [x] V-27 Nearby settings, every setting nudged at random, and each one from 30% below to 30% above
- [x] V-37 Skip X% of trades test; per-trade slippage randomisation (from SQX)
- [x] V-38 Higher-precision check: re-run on a different fill model
- [x] V-47 Vs random: histogram of random strategies with the same trade count, holding time, stop and target; ours marked
- [x] V-48 Shocks: gap down 10%, volatility ×3, everything moves with the market (labelled synthetic)

### Regimes and sanity

- [x] V-28 Regime tests: performance by regime, worst regime, rolling consistency, year-by-year table
- [x] V-29 Pass bars must hold in each regime, not only on average
- [x] V-30 Signals compared with later prices hidden, the best trade removed, and the price data checked

### Luck

- [x] V-18 White's reality check or SPA test
- [x] V-42 Deflated Sharpe on the effective trial count, carried from Optimise
- [x] V-43 Luck tests: luck lottery, deflated Sharpe, PBO with logit histogram, Harvey-Liu haircut, minimum track record, power card, CPCV violin

### Scale and gates

- [x] V-31 The same validation for many strategies, best first; each can be opened
- [x] V-34 The same verdict for a set of strategies: four questions, weights chosen again on every past, how members move together on bad days, and the set without each member
- [x] V-35 Live gate: a deployment can require a minimum grade; override needs a typed reason in the audit log
- [x] V-36 Simulations default 1,000, up to 100,000; fixed or random seed; compute budget

### Edge or market (research round, 2026-12)

- [x] V-51 Skill apart from the market: the return left after holding the same names in the same average size, drawn beside the total. Every luck test reads this line, not the total
- [x] V-52 Chance the skill is zero, with errors that allow for days that move together (Newey-West)
- [x] V-53 Shuffled prices keep names moving together and each day whole (gap, range, volume), and compare skill, not Sharpe
- [x] V-54 The same search on shuffled prices: the best of all settings against the best the same search finds where nothing exists (Masters, Build Alpha)
- [x] V-55 Random entries compared without costs on either side
- [x] V-56 How much hangs on the best days, one year or one name (concentration)
- [x] V-57 Is it fading: skill by year, first half against second, with the chance the drop is luck

### The grade itself

- [x] V-58 Verdict from four questions in order: an edge, more than luck, survives small changes, a test that can be trusted. No edge stops at D whatever else passes
- [x] V-59 The grade tested on the reader's own rule: how often it gives A or B on shuffled prices where no skill can exist (nobody shows this)
- [x] V-60 The page's measured error rates kept as a test: A or B in at most 5% of markets without an edge, and a planted edge found
- [x] V-61 Breaking points: the smallest delay, cost, missed fills, price change and setting change that halves the result
- [x] V-62 The strongest reasons for and against, taken from the tests
- [x] V-63 A written reason why the edge should exist is asked for before the grade can be complete

### More ways to break it

- [x] V-64 Exits moved at random with entries kept (Build Alpha randomised Monte Carlo)
- [x] V-65 Winning less often: the same trades with 5, 10 and 15 points fewer wins, and the win rate at which the profit is gone (Build Alpha variance test)
- [x] V-66 One parameter at a time from 30% below to 30% above, as lines
- [x] V-67 Pasts redrawn from real days, half of them with calm and wild spells in a new order
- [x] V-68 Width beside the pass: near worst, near best and where the real result sits among the altered runs
- [x] V-69 Price data checked for the names traded: opens that lean to one side, stuck prices, holes, jumps, prices outside the day (Meena and Pinsky 2026: overfitting tests rate bad data as robust)

### What to expect

- [x] V-70 Sharpe to expect: tested, without the market, after every try, beside the 73% median loss from test to live found over 215 bank strategies (Suhonen, Lennkh and Perez 2017)
- [x] V-71 Alarm line: the return below which the live strategy no longer matches its test, after 1, 3, 6 and 12 months; Live reads the same line and says when it is crossed
- [x] V-72 Opened hold-out drawn against the range the test expected, with its skill

### Working with it

- [x] V-73 The reader's own bars, tests that decide and tests left out, saved and used everywhere a grade is given
- [x] V-74 Every validation of a strategy in one list, with the grade and what changed between two of them
- [x] V-75 Sign-off with a name and a note, kept with the version
- [x] V-76 Check a trade list from elsewhere: paste or bring in a file and get the tests that need only trades (StrategyProof, TokIO)
- [x] V-77 The same validation for many strategies at once, best first
- [x] V-78 Validate from Python, with every test's number in a data frame
- [x] V-79 Results out as Excel and JSON with the setup inside
- [x] V-80 Is it new: how closely it moves with the strategies already saved
- [ ] V-81 Validation again on its own when new data arrives. Needs the daily update job (DR-3) **Later.** Needs the daily update job (DR-3)

### What people pay for (prices read 2026-12-24)

- [x] V-82 Choose which other markets to test on; kept ones run in every validation, and any market can be read one name at a time (StrategyQuant, Build Alpha)
- [x] V-83 Design a shock: opening jump, drift, size of moves, names moving as one, length, who it hits and when (a date, or 24 dates); kept ones run in every validation
- [x] V-84 Stops moved at random for each trade, targets and time limits for each run, with the whole account traded again; graded (StrategyQuant)
- [x] V-85 Rounds: each with its own dates, tests and bars; only survivors go on, and every rejected one keeps its reason and still counts as a try (StrategyQuant Professional, Build Alpha Sequence Workflows)
- [x] V-86 Money needed: the largest size, and the money for it, that keeps a chosen fall under a chosen chance over 1 to 10 years, with live earning less than the test (AlgoChef, StrategyProof)
- [x] V-87 Funded-account challenge: every rule can be set and kept; chance to pass, days, payouts, money a try after the fee, best size, and how a try from each start date ends. Says that daily bars miss a loss won back before the close (Build Alpha, new in 2026)
- [x] V-88 Chance that one strategy is really better than another on the same days, with the range of the difference (AlgoChef)
- [x] V-89 Python strategies are validated by their own engine in every test, not turned into signals first (most of them failed before)
- [x] V-90 The verdict says when no name in the test ever stopped trading, so past losers are missing
- [x] V-91 Every card at its best look, every test with its own settings, any output drawn any way, and a stronger engine. 98 of 99 points in VALIDATE_FIXES.md; the last one needs the whole market file

## Portfolio

Owner decision OD-20 (2026-11-24): `/studio/portfolio` is removed and the main Portfolio page takes over. Done 2026-12-25: every item below works on `/portfolio`. The main page's tracker is [FEATURES_PORTFOLIO.md](../../plans/FEATURES_PORTFOLIO.md); it names every item below by its old id. It also holds the second research pass: 100 open items, PF-200 on.

### The merge (OD-20)

- [x] OD-20a Save portfolios of stocks or Studio strategies on the main Portfolio page
- [x] OD-20b Backtest a saved portfolio from there
- [x] OD-20c Remove `/studio/portfolio` and its links in the nav, Home and Compare

### Mixing strategies

- [x] P-5 Sleeves carry weight, capital, start date, enable toggle and scaling (vol target, leverage cap); a sleeve can be a portfolio (PF-6, PF-7, PF-151)
- [x] P-6 More allocation methods: minimum variance, max diversification, mean-variance with shrinkage, capped Kelly, momentum of members, drawdown throttle, custom Python function (PF-81, PF-92, PF-94, PF-109). Capped Kelly became the bet size card; momentum and the throttle became switch rules
- [x] P-7 Rebalance on a calendar or a threshold corridor, with a minimum trade size to cut churn
- [x] P-11 Constraints: max weight per member, per symbol and per sector; gross and net limits; leverage; cash reserve; minimum member count; ban list; max correlation between members
- [x] P-24 Meta rule: weight by regime; rotate to the strongest by trailing N months
- [x] P-27 Rotation to the top N by trailing 3-month return
- [x] P-28 Weights re-estimated quarterly on the trailing year (no look-ahead, tested)
- [x] P-19 Rebalance costs counted when weights shift
- [x] P-17 Netting: opposite trades on one symbol across members cancel before execution
- [x] P-25 Customise: default method, rebalance frequency, estimation window, constraints

### Reading the mix

- [x] P-8 Stacked-area weights over time with the effective number of bets
- [x] P-9 Diversification ratio, drawdown overlap, capacity by sleeve, turnover, cost drag, net exposure by symbol across sleeves
- [x] P-10 Correlation over the full period and over a rolling window
- [x] P-12 Sleeve drop-out test: remove each member and show the effect
- [x] P-13 Correlation shock: all members at correlation 0.8
- [x] P-14 Crisis stress: the combined portfolio in each crisis window from 2015
- [x] P-15 Overlap guard: warns when two members hold the same symbol in opposite directions or share more than 70% of signals
- [x] P-16 Walk-forward allocation test: out-of-sample weights shown against full-sample weights
- [x] P-18 Efficient frontier of the members with the chosen mix marked
- [x] P-21 Alpha, beta, tracking error and information ratio against the chosen benchmark
- [x] P-26 Cluster tree of members
- [x] P-23 Portfolio view during a run: exposure by symbol, sector and asset class, cash, margin, beta to benchmark (PF-153)

### Running it

- [x] P-20 Deploy as one book, paper first, with netted orders and per-member P&L attribution

### What people pay for (prices read 2026-12-24)

- [x] P-29 Best mix found among the saved strategies under limits for fall, correlation and number of members, chosen on one part of the past and shown on the rest, with every mix counted as a try (StrategyQuant Ultimate, $4,900, on sale at $2,290; Build Alpha, $1,497) (PF-90)

## Live (`/studio/live`)

Paper only in v3. Market data ends 2026-02-01, so nothing here is truly "today" until the daily update job exists.

### Today

- [x] L-40 Today: signals table (symbol, action, value, distance to trigger, size)
- [x] L-41 Near triggers table
- [x] L-42 Orders sheet: copyable text and CSV
- [x] L-24 Order CSV for manual brokers (orders sheet)
- [ ] L-16 Signals-only mode: each signal (symbol, action, size, reason) to the feed, email, push or webhook; "signal valid until"; "I took it" or "skipped" tracking

### Paper

- [x] L-9 Forward equity with the backtest Monte Carlo band (expectation ± band) and drift
- [ ] L-10 Live against backtest over the same days: missing and extra signals, fill difference, cost difference and the reason for each; a notice past a threshold **Partly.** Left: the notice, the reasons and the cost line (paper against the band and matched trades exist)
- [x] L-17 Paper records the slippage seen against the model
- [x] L-43 Ledger fills with the same fill model and costs as the backtest
- [x] L-45 Freeze per version (backdate labelled); a new version starts a segment
- [ ] L-34 Live run history: each live day as a result page comparable to the backtest **Partly.** Left: each day as a result page (a paper day can be opened in Build's debugger)
- [ ] L-23 Promotion gates: Backtest, Validate, Paper, small live, Live; editable checklist (min trades, min paper days, max divergence); Forward needs a version graded at or above the gate
- [ ] L-35 Change control: deploy a new version with code and parameter diff; apply at the next bar; one-click rollback; audit log

### Health and safety

- [x] L-44 Health: drawdown odds at the backtest Sharpe and at half
- [ ] L-20 Kill switches: pause entries, flatten all, halt strategy, halt account (one confirm); automatic triggers for max daily loss, max drawdown, stale data, broker mismatch, with confirmation levels **Partly.** Left: pause entries, halt account and automatic triggers (Stop and flatten per strategy works)
- [ ] L-22 Reconcile: four-question table (same trades %, fill difference, residue, volatility) and real trades on the chart (skipped and taken signals) **Partly.** Left: four-question table and real trades on the chart (CSV match works)
- [ ] L-19 Dashboard: positions (qty, avg, mark, P&L, % of book), open orders, fills, P&L today, week and total with the backtest band, exposure, margin, heartbeat, last data tick, next scheduled event, log tail, strategy variables **Partly.** Left: positions with mark, heartbeat, log tail and strategy variables

### Alerts

- [x] L-46 Alerts: Apprise channels, test send, digest on run, failures logged
- [ ] L-27 Alert rule builder: drawdown beyond limit, order rejected, data lag, no signal for 3 days, heartbeat lost, drift beyond band, signal, fill **Partly.** Left: rule builder (channels and test send work)
- [ ] L-29 Channels: email, push, Telegram, webhook JSON **Partly.** Left: push and Telegram not tested
- [ ] L-30 Strategy-defined alerts: ctx.alert(text, level, channels)
- [ ] L-31 Daily digest after the data load (email or push): signals, positions, equity, drift **Partly.** Left: sent when a run asks for it, not after the daily load

### What people pay for (prices read 2026-12-24)

- [ ] L-47 Order sheet for the next open: what to buy and sell, shares for the reader's own money, what is held, funds left and the reason for each; copy or CSV (Build Alpha daily report, RealTest, Portfolio123 Portfolio plan at $174 a month)
- [ ] L-48 One health state for each strategy: fine, watch or stop, from return against the alarm line (V-71), fall, win rate, signal rate and rank skill against its own test, with how long until a dead edge would show (Build Alpha, AlgoChef)
- [ ] L-49 What skipping costs: signals taken and skipped, and the difference in money (TraderSync, from $29.95 a month)
- [ ] L-50 A record that cannot be rewritten: each paper day sealed with the one before, bad days included, and a public page anyone can check (AuditZK, $19 a month)

### Brokers, phone, agents, settings

- [ ] L-25 Manual order ticket with pre-trade checks; full order lifecycle with reject reasons **Later.** after launch (OD-6)
- [ ] L-26 Broker adapters (IB, Alpaca, Tradier, Schwab, Tastytrade, crypto): connection status, permissions, balances, reconnect and disconnect events **Later.** after launch (OD-6)
- [ ] L-18 Layout: deployments list left, today dashboard centre, orders and alerts right
- [ ] L-33 Phone first: today actions on one screen; swipe between tabs; tap a signal for QuickLook

## Library

No page exists yet. The backend already stores and versions universes, cost presets, benchmarks, regimes, crises, metrics and profiles, so items marked **Backend only** mostly need a screen.

### Universes, costs and benchmarks

- [ ] Y-5 Universe types: static list, index members (point in time), screen rules, ETF holdings, top N by dollar volume, crypto pairs, option chains, custom Python **Backend only.** static list, top N by dollar volume, screen rule. Index members, ETF holdings and custom Python open
- [ ] Y-6 Universe detail: preview table, count over time, turnover, survivorship status, data coverage, rebalance frequency, min price and ADV filters, ban list; point-in-time badge **Backend only.** members over time, min price. Badge, turnover and ban list open
- [ ] Y-7 Universe versions frozen; a run pins the universe version it used **Backend only.** versions are kept; runs do not pin one yet
- [ ] Y-8 Cost presets: US retail, IBKR fixed and tiered, zero commission with spread, futures CME, crypto spot and perpetual, FX retail, options per contract, custom **Backend only.** five presets. Run form offers US retail, crypto, zero and custom
- [ ] Y-10 Compare a cost profile's impact on a strategy in one click **Backend only.**
- [ ] Y-11 Custom Python cost model; assigned per strategy or asset class; stored in the run record
- [ ] Y-12 Benchmarks: symbols, blends (60/40), own CSV **Backend only.** weighted blends. Own CSV open

### Metrics, indicators, blocks and regimes

- [ ] Y-1 Custom metric cagr / ulcer works as a KPI, a table column, an Optimise objective and a My limit **Partly.** Left: formula engine works in the backend and as the Optimise objective; not a KPI, column or limit
- [ ] Y-13 Blocks and indicators: reusable rule groups, formula indicators and Python functions with an icon and a form, shared with Chart and Screener
- [ ] Y-14 Indicator registry browser: formula, plot, reference, default parameters, optimisation range, warm-up, speed tag; "try on chart"; deprecation notes; 150+ indicators **Partly.** Left: reference, warm-up, speed tag, 150+ (Build's chart has a searchable picker of 20-odd ready indicators plus studio.ta)
- [ ] Y-15 Custom indicator as a Python class, usable in blocks and formulas **Partly.** Left: use inside blocks and formulas (the class works in Python)
- [ ] Y-16 Regimes and crises: custom regimes by formula; extra dated crisis windows from 2015 **Backend only.** custom regimes and crisis windows

### Data and imports

- [ ] Y-17 Per-run data quality report: missing bars, stale prices, zero-volume bars, outliers, survivorship note; failing quality shows as a warning on the result **Partly.** Left: per run (the Data page flags each symbol)
- [ ] Y-18 Data catalog: symbols, first and last date, gaps, adjustment status, source, last update, symbols per year; click to preview **Partly.** Left: adjustment status, source, symbols per year and preview (Data page lists coverage, dates and gaps)
- [ ] Y-19 Custom data: upload CSV or Parquet (500 MB per dataset), column mapping wizard, versioned, used as ctx.data("name")
- [ ] Y-22 CSV bars and trades: column mapping, timezone, adjustments, per-row errors, saved import profiles
- [x] Y-24 TradingView trade export CSV (built as V-76)
- [x] Y-25 Trade list from elsewhere run through Validate (built as V-76)
- [ ] Y-26 Broker statements to compare live with expected

### Agents, sharing and templates

- [ ] Y-28 AI experiment agent: variants run as branches under a budget **Later.** AI comes later (OD-11)
- [x] Y-29 Sharing by link, with fork
- [ ] Y-31 Template gallery: at least 30 vetted templates, each with expected stats on a fixed period and known weaknesses **Partly.** Left: weaknesses and fixed-period stats (about 30 starters exist)
- [ ] Y-32 Search across the Library with tags, owner, version and usage count ("used by 7 strategies")
- [ ] Y-35 Profiles: default universe, costs, benchmark, sizing, validation and report order; export and import JSON **Partly.** Left: a screen (works on the server)

## Every page

### Compare, share and export

- [ ] X-9 Reproduce button on every result: re-runs on the server and matches the stored hash **Partly.** Left: on every page (Validate and Report have it)
- [ ] X-11 Compare any two runs, versions or strategies (up to 8 in Portfolio): settings changed, winner per row, overlaid curves, code diff, execution model diff **Partly.** Left: any two runs across pages (Home strategies, branches and Build runs compare)
- [ ] X-21 Share link: read-only; expiry and revoke; hides code if chosen; never private preferences **Partly.** Left: expiry, hide code, and a revoke button (revoke exists in the backend)
- [ ] X-22 Export: CSV of every table, trades CSV, equity CSV, PNG and SVG of charts, one-page PDF, full report PDF, spec as JSON and as Python **Partly.** Left: SVG and spec as Python from every page

### Keys, palette and settings

- [ ] X-12 Command palette ⌘K over every page, strategy, template, setting and action; rebindable; pin favourites **Partly.** Left: one palette over every page (⌘K app search and Build's ⌘⇧P are separate)
- [ ] X-13 Keys: ⌘↵ run, ⌘S save, [ ] tabs, C compare, R replay, T trades, G chart, F freeze, / search, Esc closes drawers **Partly.** Left: C, T, G and F keys
- [x] X-14 Remappable keys: search, record chord, conflict warnings, export and import JSON
- [ ] X-15 Cheat-sheet overlay (?) with context shortcuts; every toolbar tooltip shows its shortcut **Partly.** Left: the ? overlay (searchable list in Settings)
- [ ] X-16 Settings: search, JSON, kept per user; each setting shows its default, a reset and a mark when changed **Partly.** Left: the reset and mark on each setting
- [ ] X-17 Themes: light, dark, high contrast and a colour-blind safe set; separate chart theme **Partly.** Left: high contrast and the colour-blind set
- [x] X-18 Dockable layouts with presets Write, Test, Debug, Review; zones collapse and resize; zen mode ⌘K Z; default by width (Test above 1280 px, else Write)
- [ ] X-38 Reset to default on every control; "Customised" marker on changed inputs

### Runs and notices

- [ ] X-26 Notification centre: run complete, validation done, optimisation finished, live alerts, comments; channel per type **Partly.** Left: jobs and live alerts from every page (Build has a bell)
- [ ] X-27 Queue of running and waiting jobs with cancel, time left and time spent **Partly.** Left: the queue on every page (Optimise has one)
- [ ] X-28 Streaming results with cancel that keeps partial results, marked partial; runs continue when the tab closes; notification when done **Partly.** Left: keeping partial results; notice when done
- [ ] X-29 Why a run was stopped (timeout, memory, handler too long) with a fix tip
- [ ] X-35 Strategy picker in every run header; switching keeps the page **Partly.** Left: it sits in the settings panel, not the run header
- [ ] X-36 Shared pieces: limits pill, freshness pill, My limits strip, trial chip, verdict chip, stale marker **Partly.** Left: verdict chip and stale marker everywhere
- [ ] X-41 One alert engine for Chart, Live and Library: email, push, Telegram, webhook JSON with a template ({{symbol}} {{action}} {{qty}}); a failed webhook shows its status and next try; quiet hours **Partly.** Left: template, retry and quiet hours
- [x] X-25 Comments anchored to lines and to chart bars, with threads that resolve
- [ ] X-24 Audit log of what was changed, run and frozen, with filters and export **Partly.** Left: the page (the log exists)

### Phone, access and onboarding

- [ ] X-19 Phone layout for every page: bottom nav, settings sheet, card rows; reading only, no editing
- [ ] X-32 Keyboard-only flows; screen-reader labels; a table alternative to every chart; colour-blind palettes; reduced motion (replay shows a still frame)
- [ ] X-33 Onboarding: a sample strategy per mode and a 5-minute guided path Build, Backtest, Validate, Paper; tips shown once

### Agents and engine

- [ ] X-10 One engine and execution model for backtest, paper and live; paper vs backtest divergence report **Partly.** Left: divergence report
- [ ] X-39 Agent API and MCP over the whole path: list_templates, compile, backtest, optimise, validate, get_verdict, get_ledger, get_signals, get_data_audit, open_holdout, freeze_paper; typed spec and verdict in every answer. Every rival now ships this (Build Alpha, WealthLab 9, VectorBT PRO, TradingView, Tactfolio) **Partly.** Left: get_signals and freeze_paper
- [ ] X-40 Guard rails: the effective trial count applies to agents; no endpoint sorts strategies by backtest return; freeze and certify need a human click **Partly.** Left: human click on freeze and certify not checked
- [ ] X-42 AI assistant: inline edit, explain an error, write a test strategy, critic citing lines and numbers; diff approval; logged to the actor log **Later.** AI comes later (OD-11)
- [ ] X-44 Engine targets: 10 years of daily data on one symbol under 1 s; parallel optimisation over all cores; cache keyed by data version and indicator parameters **Partly.** Left: cache kept across restarts
- [ ] X-30 Budgets as Playwright checks under frontend/e2e/perf: compile under 100 ms, preview under 300 ms, one symbol 10 years under 1 s, 500 names under 5 s, 1,000 cells under 10 s, 10k-row trade list median ≤ 16.7 ms, chart first paint under 400 ms, click to paint under 70 ms, Validate quick under 10 s **Partly.** Left: Playwright budgets; only compile and the sweep are measured
- [ ] X-31 Editor ready under 1.0 s; keystroke to diagnostics under 300 ms; quick run (50 symbols, 5 years) under 8 s; full run (500 symbols, 10 years, portfolio) under 30 s; debugger step under 100 ms; 50k log rows at 60 fps
- [ ] X-57 Studio route /studio/[[...slug]] and nav (Home · Build · Test · Portfolio · Live · Chart · Library) **Partly.** Left: Library in the nav; not checked in a browser
- [x] X-58 Old Studio code removed (commit e778120); chart_engine kept
- [x] X-7 Old route /trade removed 2026-12-25

### Rules we hold ourselves to

- [ ] X-45 Avoid: results that cannot be reproduced, silent truncation, hidden fill and cost assumptions, quotas that stop a run **Partly.** Left: truncation rows, and fill and cost labels on every output
- [x] X-48 Avoid: intrabar guesswork; the stated worst case applies (stop fills first)
- [x] X-49 Avoid: optimisers capped at 3 parameters, and runs that cannot be compared
- [x] X-50 Avoid: debuggers that need a breakpoint to start
- [x] X-51 Avoid: two browser tabs editing one strategy
- [ ] X-52 Avoid: AI edits applied without lint, validation and diff approval **Later.** applies once AI is built
- [ ] X-53 Avoid: desktop-locked settings and results; results must be portable **Partly.** Left: one bundle with results in it (strategies export as zip)
- [ ] X-54 Avoid: block builders that hide lookback and rebalance assumptions **Partly.** Left: lookback and rebalance shown on each block

## Engine and data

### Engine

- [x] ENG-1 One canonical services/shared/metrics.py; ML Sharpe, drawdown and equity import it
- [ ] ENG-2 Vector engine (numba): 500 names, 10 years under the 5 s budget (measured warm: load and signals 0.44 s, engine 0.009 s, 500 names × 3,319 bars) **Partly.** Left: cold run not measured
- [x] ENG-3 Event engine: trade-for-trade match with the vector engine (5 parameter sets, longs and shorts, 1e-9)
- [x] ENG-4 Shared fill model: next open default, same close (optimistic label), gap through stop fills at open, worse-first same-bar rule
- [x] FND-1 studio_v3 package: registry, manifest, jobs API /api/studio-v3/... on the shared JobStore
- [x] FND-2 /limits and /bars endpoints (one price source for every page)
- [x] FND-3 Strategy spec (pydantic) and compile from formula (shared signal_lang lifted to services/shared/formula/); look-ahead refused with line and token
- [ ] FND-4 Costs: commission, slippage, borrow, volume cap, delisting haircut **Partly.** Left: dividends on shorts (no dividend data)
- [x] FND-5 Sizing incl. risk per trade; exits incl. time stop, breakeven and scale out
- [x] FND-6 Trial ledger with raw and effective counts
- [x] FND-7 Zero- or too-few-trade runs refused with a reason
- [x] FND-8 Hold-out boundary (last 20%) excluded from every Backtest series
- [x] FND-9 Agent API (REST and MCP) for compile, backtest, get_ledger, get_data_audit; actor log

### Data refresh

- [ ] DR-1 Rebuild daily parquet from Yahoo period max: one total-return adjustment for OHLC, plus RawClose, Dividends, Splits; delisted names keep old rows; stage, validate, back up, swap (downloader done; full run open)
- [x] DR-2 Hourly parquet dropped 2026-11-16 (Studio is daily only; Yahoo keeps 730 days of hourly bars)
- [ ] DR-3 Daily update job (end-of-day append, same adjustment), logged; freshness date exposed (needed before Live is used for real). Live runs after it, and Today and Forward do not compute while data ends before today
- [ ] DR-4 Data audit: symbols per year, bars per symbol, gaps, adjusted status, delisted share, fundamentals lag
- [ ] DR-5 India and non-equity coverage measured; result written into PLAN §5.3 **Later.** US stocks first; India waits for a clean US set
- [ ] DR-6 Every Yahoo ticker: equities in 59 regions, ETFs, FX, crypto, futures, indices; split store `backend/data/market/asset=*/country=*/data.parquet` (float32, zstd) **Later.** 59 regions of free data without dead companies would make every test look better than it is; clean US data comes first (DR-1)
- [ ] DR-7 Point Studio's data.py and the Screener loader at the split store, with a start-date floor for full-universe runs **Later.** follows DR-6

### Match against QuantConnect LEAN

- [ ] LP-1 Step 1 Harness: fixtures, to_lean.py, one buy-and-hold algorithm, lean backtest in Docker, golden JSON, parity.py; done when SPY buy-and-hold matches to the cent
- [ ] LP-2 Step 2 Fills and timing (LEAN rows 1-6, 12-14): signal, stop, target, gap and delisting templates on both engines
- [ ] LP-3 Step 3 Costs (rows 7-9): constant, volume-share and market-impact slippage; IB fees; integer shares and cash buffer
- [ ] LP-5 Step 5 Statistics (row 15) and benchmark: the full LEAN statistics block

## Fixes from the 2026-11-23 review

- [x] RV-1 Chart: check candle up/down colours match the theme tokens
- [x] RV-2 Chart: trade markers on the price pane
- [x] RV-3 Chart: OHLC legend for the hovered bar
- [x] RV-4 Chart: drawing rail hides disabled tools and can collapse
- [x] RV-5 Chart: volume bars coloured by up/down
- [x] RV-6 Chart: axis tick labels and crosshair label no longer overlap axis labels (Vela internal)
- [x] RV-7 Results: sticky tabs (Overview, Trades, Orders)
- [x] RV-8 Results: Tearsheet and Robustness reachable from Results, not only the report page
- [x] RV-9 Results open in the right pane beside the code instead of replacing it
- [x] RV-10 One run vocabulary and one Run menu: Preview, Quick run, Full run
- [x] RV-11 DataTable: the money rule formats any numeric `value` column with 2 decimals; restrict it so Run settings (e.g. slippage 0.0005) is not shown as 0.00
- [x] RV-15 DEV_IDEAS `results.py` risks: plain-text rendering, size caps, CSV formula injection, determinism, partial failure
- [ ] RV-17 Test: RunMetrics contract (backend fields = frontend type)
- [ ] RV-18 Test: QuantStats golden numbers
- [ ] RV-19 Test: visual regression at three window widths plus a clipped-control check
- [ ] RV-20 Accessibility pass on Build and Results
- [ ] RV-21 Empty-data guards on every Results card
- [ ] RV-22 Versioned `viewKey` per strategy so saved layouts survive changes
- [x] RV-23 The landing page crashed on a fresh clone because its symbol list was never committed
- [x] RV-24 The "Inputs used" check called an input unused when it was declared in an indicator class
- [x] RV-25 The first run after a code change waited about 15 s for the engine to compile; it now compiles in the background at start-up
- [x] RV-26 Two sweeps with different ranges, formula or unseen share had the same run hash
- [x] RV-27 A Bayesian or genetic sweep counted a repeated setting as a new try

## Checks that prove it works

Tests and screenshots, not features. An open box means the check is not recorded, not that the feature is missing.

### Acceptance checks

- [x] P-1 Equal-weight combination of two fixtures equals the hand-computed series
- [x] P-2 Meta rule "SPY above 200d" switches on the next open with no look-ahead
- [x] P-3 Combined strategy sent to Validate returns a verdict (grade on Portfolio, not a Validate run)
- [x] P-4 Screenshots at 1440 and 1024 (`docs/studio/screens/portfolio-*.png`)
- [ ] H-1 Paints 50 saved strategies in under 400 ms (Playwright)
- [x] H-2 Needs attention lists a strategy whose paper step is older than 3 trading days
- [x] H-3 Duplicate makes version 1 with an empty trial ledger
- [x] H-4 Studio JSON import recompiles and shows compile findings before saving
- [x] B-1 Same rule as blocks, formula and Python gives identical trades
- [x] B-2 Look-ahead (close[+1], centred window) refused with the line and token named
- [x] B-3 Weekly SMA on a Wednesday uses the last closed week
- [x] B-4 Compile under 100 ms server side for a 20-row strategy
- [x] B-5 Preview refreshes within 300 ms after typing stops
- [x] B-6 Reload restores the unsaved draft exactly
- [x] B-7 Ten near-identical sweep cells add ten raw and fewer than four effective trials
- [x] B-8 Time stop, breakeven and scale-out each have a fixture with exact expected trades
- [x] B-9 "What it does" paragraph for the SMA cross fixture equals a stored string
- [ ] K-1 Hero numbers equal metrics.py outputs within 1e-9 on the SMA-cross fixture **Partly.** Left: hero equality test
- [ ] K-2 Same run twice gives identical trades and equity (hash equal)
- [x] K-3 Fills at next open by default; a gap through a stop fills at the open
- [ ] K-4 With zero costs every output shows a "costs off" pill
- [ ] K-5 Start-date card reproduces a hand-computed result for 3 start dates **Partly.** Left: the hand-computed test
- [ ] K-6 Survivorship delta changes the equity line on a fixture with one delisted name **Partly.** Left: the fixture test
- [x] K-7 Zero-entry run refused with a reason, not an empty report
- [ ] K-8 Trade list of 10,000 rows scrolls with median frame ≤ 16.7 ms
- [ ] K-9 500 names, 10 years, under 5 s cold **Partly.** Left: cold run
- [x] K-10 Hold-out dates do not appear in any Backtest series
- [x] O-1 Planted spike strategy reports "spike only"; planted plateau reports a plateau
- [x] O-2 1,000-cell sweep on one symbol under 10 s
- [x] O-3 Sweep adds trials equal to cells run; effective count smaller for neighbours
- [x] O-4 Cancel stops compute within 2 s and keeps finished cells (0.9 s measured on a Python strategy)
- [x] O-5 Screenshots of Map, Surface and Top sets
- [x] V-1 Planted overfit strategy gets D or F with luck named; robust trend fixture gets A, B or C
- [ ] V-2 Verdict computed on the server; a posted modified result changes nothing (API test) **Partly.** Left: API test
- [x] V-3 Re-running Certificate on the same version reproduces the hash
- [x] V-4 Opening the hold-out writes a look with actor, time and version; UI count equals the log
- [x] V-5 Agent token cannot open the hold-out a fourth time without human approval (API test)
- [ ] V-6 Power card: planted Sharpe 0.5 detection rate within 5 points of a direct simulation **Partly.** Left: the simulation check
- [x] V-7 Editing weights recomputes the grade without a job
- [x] V-8 Strategy with 12 trades is skipped on walk-forward and the grade cap is shown
- [ ] V-10 Quick profile finishes under 10 s on a single-symbol 10-year daily strategy
- [ ] L-1 With data stale beyond 10 days the daily step refuses and writes nothing **Partly.** Left: refusal; today it runs anyway (OD-8)
- [ ] L-2 After a simulated new bar, fills at next open with the same costs as the backtest (vector engine test)
- [ ] L-3 Freezing stores spec, data version and seed; no Forward curve drawn before the freeze date **Partly.** Left: the test
- [ ] L-4 Drift alert fires on a planted series and appears in the feed and in the digest **Partly.** Left: planted-series test and scheduled digest
- [x] L-5 Reconcile on an imported CSV matches hand-built counts on a 10-trade fixture
- [x] L-6 A newer version starts a new segment; the old record stays under the old version
- [ ] L-7 Channel check visible; failed webhook shows status and next try **Partly.** Left: the next try
- [ ] Y-2 Data audit counts equal a direct parquet query on the fixture
- [ ] Y-3 Exported profile imports on another account and reproduces the same Backtest
- [ ] X-1 Every page has a Playwright screenshot at 1440 and 1024, dark and light; Live also at 390
- [ ] X-2 Every page has empty, loading, error and skipped state tests
- [ ] X-3 The same strategy through the UI and the agent API gives the same hash
- [ ] X-4 A shared link opens read-only, shows the hash, and Reproduce matches
- [ ] X-5 Changing a Library cost profile marks dependent runs stale
- [ ] X-6 No page sends a computed result to the server for certification (API test)
- [ ] X-8 rg finds no import of removed Studio modules **Partly.** Left: the search was never recorded

## Owner decisions still open

- [ ] OD-3 arch licence file missing on GitHub: check before relying on it beyond the existing install
- [x] OD-5 /trade removed (owner, 2026-12-25)
- [x] OD-8 Live when data is stale: it refuses to run and says why (decided 2026-12-24; the code still has to follow, DR-3 and L-1)
- [ ] OD-13 Docker sandbox for Python: deferred (owner: keep for later); the locked child process stays **Later.** The locked child process stays
- [ ] OD-16 Multi-currency portfolio needs FX data; decide whether to measure FX coverage
- [ ] OD-17 Dividends on shorts stay off until phase 9 (DECISIONS)

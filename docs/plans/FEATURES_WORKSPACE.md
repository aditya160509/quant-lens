# Workspace plan

The Chart page becomes a workspace: charts, lists, the screener, code and reports side by side, linked by colour. The finish comes first, because every widget inherits it.

Written 2026-12-26 from charting.com (TakeProfit until December 2026): its docs on workspaces, widgets, charts, drawing, indicators, lists, the screener, AI and backtests, its changelog, roadmap, prices and terms, six screenshots, the docs of dockview and Vela, and our own code. Their live app was not opened, so what is said about its motion comes from the screenshots and the docs.

- `[x]` works and was seen working in a browser, dark, light and at 390 px. `[ ]` is not finished. **Later** and **Dropped** say why.
- This is the only tracker for the workspace. Studio's own list stays in `docs/studio/plan/FEATURES.md`.
- **Top** marks what matters most.

## 1. Decisions

| Question | Decision | Why |
|---|---|---|
| New page or the Chart page? | The Chart page, `/studio/chart` | We just joined two charts into one. A second page would split them again |
| What does it open with? | One chart, nothing else | People who want only a chart must not pay for the rest |
| What is a widget? | One thing in one frame. A chart widget holds one chart | Two ways to split a screen (a grid inside a chart, and widgets) is one too many |
| Docking | `dockview-react` 8, the free MIT package | Drag, split, tabs, pop-out windows, saving and touch are done and tested. The work left is ours: frame, links, content |
| Drawing tools | One floating dock, or the left rail, never both | They show both by default, and it is the most crowded part of their screen |
| Build | Keeps its simple view and gains "Open in workspace" | Build is for one strategy. The workspace is for many things at once |
| Their code and artwork | Nothing copied | Their terms forbid it. The ideas are common to every trading terminal |

`dockview-enterprise` is paid and stays out: undo of layout changes, docking by keyboard, alignment guides and the drop compass. We write the first two ourselves (F-21, W-13).

## 2. What makes theirs feel finished

| They do | We do today | We will |
|---|---|---|
| Every widget has the same header, in the same order | Chart, panels, code and windows each have their own | One `Frame` (section 3) |
| Tools float near the hand and show their keys | A fixed column of 13 plain icons | Dock, wheel and search, with keys |
| A selected drawing brings its own small bar | Same, from Vela, in its own style | Restyle to match the frame |
| You see where a widget will land before letting go | Not there | Drop preview |
| A minimised widget waits as a chip with its name | Not there | Same |
| Tabs show a small picture of their layout | Not there | Same, drawn from the saved layout |
| Only the digits that changed flash | Whole values change at once | Same |
| Menus grow from what opened them | Some do, some appear at once | All of them |

**Too much, left out:** two drawing toolbars at once, Buy and Sell pills on the price, cashback badges, AI and Replay and Heatmap buttons in one header, a hammer button for bug reports, a hidden cursor.

**Where ours is flat today** (Chart page, 1600 px): the Studio menu takes 240 px beside a chart; the tool rail, the right rail and two bars frame it on all four sides; text buttons, icon buttons and menus in the top bar do not share a height or a rhythm; 53 buttons are on screen before anything is asked for.

## 3. The finish standard

This holds for every widget. `UI_GUIDE.md` and `UI_CANON.md` stay in force; this makes them exact where the two pull apart. A widget that misses one line is not done.

### Frame

- Header 36 px, 8 px at the sides. Left to right: handle, link colour, title, then the widget's own controls, then minimise, maximise, more. The last three show on hover or focus, and always on touch.
- Controls in a header are 28 px tall, 6 px radius, 13 px text, 16 px icons at 1.5 stroke. No text button beside an icon button of another height.
- Frame radius 10 px, 6 px between frames, no border: the step from `--bg` to `--island` separates them. The active frame gets a 1 px `--line-3` edge.
- When the header gets narrow, controls fold into More from the right, one by one. Nothing wraps, nothing is cut.
- Double-click on the header maximises and puts back.

### Text and colour

- 13 px for controls and rows, 12 px for axes and meta, 11 px only for keys and ticks. Weights 450 and 600. Geist, with tabular digits.
- Four text steps, each with one job: `--text` for values, `--text-2` for names, `--text-3` for labels, `--text-4` for units and off.
- Up and down colours are for prices and results only. Accent is for the selected thing only. Link colours appear only on the link dot and the drop preview.
- Text contrast is at least 4.5 to 1 in both themes, measured.

### Motion

One set, in `workspace.css`, replacing the loose values (0.12s, 0.15s, 0.16s, 0.18s, 0.2s, 0.25s, 0.28s and four curves are in use today).

| Token | Value | Used for |
|---|---|---|
| `--t-fast` | 120 ms | Hover, press, colour |
| `--t-pop` | 160 ms | Menus, dock groups, tooltips |
| `--t-move` | 220 ms | Frames taking a new place, drawers |
| `--ease-out` | `cubic-bezier(0.23, 1, 0.32, 1)` | Things that arrive or leave |
| `--ease-move` | `cubic-bezier(0.77, 0, 0.175, 1)` | Things that move on screen |

- Menus grow from their trigger, from 0.97 and clear. They leave in 100 ms.
- A press scales to 0.97. Nothing bounces.
- What a key opens appears at once.
- Frames move with `transform` only. A chart inside is resized once, at the end, never on every frame.
- The first tooltip waits 400 ms, its neighbours do not wait.
- `prefers-reduced-motion` turns movement off and leaves colour.
- No blur behind the dock: it sits on a moving WebGL chart. It may be tried once, and stays only if panning holds 60 frames a second.

### Behaviour

- Every action works by mouse, key and touch, and every key is shown beside its action.
- Everything can be undone: closing a widget, moving it, deleting a drawing. No "are you sure" where Undo will do.
- Loading keeps the widget's shape. Empty shows the one action that fills it. An error says what failed and offers to try again, inside that widget only.
- Nothing moves while it is being read.

### How it is checked

Each step is photographed at 1600, 1280 and 390 px in both themes, beside the screenshots of theirs and the pictures of the design rules repository, and compared line by line with this section. Then the numbers: contrast, heights, frames a second while panning and dragging.

## 4. The screen

- **Top bar (one row, 44 px):** ATLAS, workspace tabs, `+`, then search, Add widget, theme. The Studio menu folds away on this page and comes back with ⌘B.
- **Workspace:** frames. The only thing on screen at the start is one chart.
- **Dock:** floats above the time axis, in the middle of the active chart. Cursor, five favourite tools, all tools, magnet, then hide and lock behind More. It can be dragged to the left edge, where it becomes the rail. It fades while a drawing is being placed.
- **Bottom:** the chips of minimised widgets, only when there are any.
- **Right rail:** gone. The list, details, alerts and calendar are widgets now. Objects and the data window stay inside the chart.

### Widgets

| Widget | Made from | Links |
|---|---|---|
| Chart | `charts/Chart.tsx`, one Vela chart | Gives and takes |
| Watchlist | `charts/Watchlist.tsx` | Gives |
| Screener | Screener's own API, filters and treemap, in a small shell | Gives |
| Company | `charts/Numbers.tsx` and Details in `Panels.tsx` | Takes |
| Alerts | `charts/Panels.tsx`, `AlertBox.tsx` | Takes |
| Calendar | `charts/Panels.tsx` | Takes |
| Code | `charts/code/Dock.tsx` | Runs on the linked chart |
| Report | `charts/code/Results.tsx`; a Studio run opens its own report | Takes the day of a trade back to the chart |
| Notes | Kept kind `note`, which exists | Takes |
| Any lab card | `research/OutputCard.tsx` with its lab's config | Takes, where the card is about one name |

### Links

Four colours and none. A click on a name sends it to every widget of that colour.

| Shared | At first |
|---|---|
| Symbol | On |
| Crosshair | On |
| Interval | Off |
| Dates on screen | Off |
| Indicators | Off |
| Drawings | On for the same symbol, as now |

A widget with no colour still follows the active chart if it can only take (Company, Alerts, Calendar). That is what the right rail does today, so nobody has to learn links to keep what they have.

### Starting layouts

Chart only · Chart and list · Screen and chart · Three intervals · Four charts · Code, chart and report · Company (chart, numbers, calendar, notes). The reader's own come first.

## 5. The code

The chart code was written for one workspace on the page: `useDesk`, `desk()` and `chart()` appear on 79 lines in 19 files. Two chart widgets would open each other's windows and write over each other's symbol. This is the real work, and it comes before docking.

| File | Change |
|---|---|
| `charts/desk.ts` | One store for each chart, made by the widget and given through a React context, plus `active()` for what is outside React |
| `charts/boot.ts` | Buttons are registered once for all charts. Each `run` finds its desk from `ctx.host`, not from the one global |
| `charts/Chart.tsx`, `Panels.tsx`, `Indicators.tsx`, `Symbols.tsx`, `Layouts.tsx`, `AlertBox.tsx`, `Numbers.tsx`, `Replay.tsx`, `code/*` | Read the desk from the context |
| `charts/alerts.ts` | One watcher for the page, not one for each chart |
| `studio/build/DevChart.tsx` | Gives its own desk. Nothing else changes in Build, and its grid of charts stays |
| `charts/space/` (new) | `Space.tsx` docking and tabs, `Frame.tsx`, `widgets.ts` the list of widgets, `links.ts`, `Hub.tsx`, `starts.ts` |
| `backend/app/services/charts/keep.py` | One more kind, `space`. Same table, no change of schema |

**What Vela already gives:** `layout: false` for one chart, `setExternalCrosshair` and `setExternalDrag` to follow another chart, `viewport:changed` and `setVisibleRange` for dates, `setTool`, `favorites`, `setToolShortcuts` and `toolTemplates` for the dock, `data-closing` for exits. No fork is needed. Its mark stays visible on every chart, as its licence asks.

**Measured here, 2026-12-26:** each chart opens one WebGL drawing surface and takes about 90 to 105 ms to make, on a machine without a graphics card. Eight at once lost none. Browsers allow about 16, so:

- At most 12 charts are live. Charts in hidden tabs are put to sleep after 30 seconds: state kept, surface given back.
- Charts of the same name and interval share one request and one timer for the bar still forming.
- Script engines are shared, not one for each chart.

**Old layouts:** a kept layout with several charts opens as that many chart widgets in the same places. Kept layouts, lists, scripts and drawings are read as they are and never rewritten until the reader saves.

### Speed

Measured before the first change and after every step, and logged in `SPEED.md`.

| What | Limit |
|---|---|
| Chart page, one chart, first candles | No slower than today |
| JavaScript added before a second widget is opened | Under 60 kB compressed |
| Switching to a tab used in the last 30 seconds | 100 ms |
| A click in a list until the linked chart answers, prices already read | 100 ms |
| Dragging a splitter, panning beside three other charts | 60 frames a second on a normal laptop |
| Opening four charts | First candles in the active one first, the others after |

## 6. Steps

Each step ships to `main` on its own and leaves the page better than it was.

### Step 1: finish
- [ ] F-1 **Top** Measure today: first candles, script size, frames while panning, contrast, photographs. Kept beside every later result
- [ ] F-2 **Top** Motion tokens, and every loose timing on the Chart page moved to them
- [ ] F-3 **Top** `Frame`: header, handle, title, fold into More, active edge, loading, empty and error. The chart wears it first
- [ ] F-4 **Top** Studio menu folds away on Chart (`useLayout.borrow` does this already) and ⌘B brings it back
- [ ] F-5 **Top** Top bar of the chart: one height, one icon size, symbol pill with logo, change beside it, interval, type, indicators, compare, undo. Replay, layouts, picture and full screen go into More
- [ ] F-6 **Top** The dock: cursor, favourites, groups that fan out with a name and a key, stars, magnet. Drag it to the left edge for the rail
- [ ] F-7 Search for a tool by name, with the switches for magnet, keep drawing, lock and hide on top (the search exists; this joins it to the dock)
- [ ] F-8 The wheel: right-click with Alt, favourites in the middle, groups around it
- [ ] F-9 The bar of a selected drawing and its settings in the look of the frame
- [ ] F-10 A key for every tool, changeable in one window with search, which says when a key is taken
- [ ] F-11 Status line as quiet pills: name and logo, open or closed, prices of the bar under the cursor. The open or closed pill tells the time to the next change and the exchange's own hours
- [ ] F-12 Price tag with the time left in the bar, on open markets only
- [ ] F-13 Digits that changed flash and fade, in lists and on the price tag. One switch turns it off
- [ ] F-14 Every menu and window grows from its trigger and leaves in 100 ms (`data-closing`)
- [ ] F-15 Drawings: select with a box, move by a bar or a tick with the arrows, copy with ⌘ and drag, snap to 45°. Check each in Vela first; most exist
- [ ] F-16 Cursor: cross, dot, arrow, eraser
- [ ] F-17 Settings of a chart: apply to all charts, keep as a template, decimals, font size of the axes, a line at each new day
- [ ] F-18 Phone: symbol and interval at the bottom, one widget on screen, tabs between widgets, long press for a price
- [ ] F-19 Light theme gets the same pass, not a copy of the dark one
- [ ] F-20 Contrast, focus rings, names for screen readers, reduced motion
- [ ] F-21 Undo for closing, moving and deleting, in one stack for each workspace

### Step 2: many charts on one page
- [ ] C-1 **Top** One desk for each chart, by context. The page and Build work exactly as before
- [ ] C-2 **Top** Two charts on one test page: windows, code, alerts, replay and saving each reach the right one
- [ ] C-3 One alert watcher and one timer for the forming bar for the page
- [ ] C-4 Sleep and wake, with the limit of 12
- [ ] C-5 Closing a chart gives back its surface, workers and timers. Opened and closed 50 times, memory returns to where it was

### Step 3: the workspace
- [ ] W-1 **Top** Docking in the look of the frame: split, stack as tabs, resize, drop preview, maximise
- [ ] W-2 **Top** Add widget: a drawer with search and small live-looking previews. Drag it in, or `+` with a preview of its place
- [ ] W-3 **Top** Links: colours, what each shares, crosshair, dates, drawings
- [ ] W-4 **Top** Widgets: chart, watchlist, company, alerts, calendar, code, report
- [ ] W-5 **Top** Workspace tabs: rename, duplicate, reorder, close with Undo, a small picture on hover
- [ ] W-6 **Top** Saved as it changes, here and on the server. The address carries the workspace, so a link and Back work
- [ ] W-7 Starting layouts, and "keep this as a start"
- [ ] W-8 Old layouts open as chart widgets in the same places
- [ ] W-9 Minimise to a chip, by button, key or dragging down. It comes back beside its old neighbours
- [ ] W-10 A widget in its own window, in step with the rest
- [ ] W-11 Notes for each name, with a picture of the chart
- [ ] W-12 One replay clock for the charts of one colour. A slower chart shows its bar only when it closes
- [ ] W-13 Keys: next widget, move it left, right, up or down, maximise, minimise, close, bring back, next workspace
- [ ] W-14 Picture of the whole workspace. Share a workspace by link through the share pages we have
- [ ] W-15 ⌘K knows every widget, layout and link

### Step 4: the screener as a widget
- [ ] S-1 **Top** Small shell: name of the screen, filters as pills with a histogram each, count of names, list or table or treemap
- [ ] S-2 **Top** Arrows move through the names and the linked chart follows
- [ ] S-3 Grid of small charts of the results, drawn from one request, not one live chart for each
- [ ] S-4 Column sets: ours, the reader's own, one column added from a header
- [ ] S-5 Select rows with Shift, ⌘ and ⌘A, then to a list, a test, a portfolio
- [ ] S-6 Filter by any script of the chart, using the scan in `code/bench.ts`, on the server for the whole list
- [ ] S-7 A screen turned into a list that follows it
- [ ] S-8 "Open the full Screener" with the same screen
- [ ] S-9 Watchlist: sections with their average move, flags, order by hand, paste or file with a review of each match, heatmap
- [ ] S-10 Open items of `SCREENER_CHECKLIST.md` that this makes easier are done here: metric by name, percentile in a column, time machine

### Step 5: Build, and the indicator window
- [ ] B-1 **Top** "Open in workspace" from Build, a run, a trade, a screen, a portfolio name
- [ ] B-2 **Top** Code, chart and report linked: a line changed redraws the chart, a trade clicked moves it
- [ ] B-3 Indicator window: on this chart, recent, sets of indicators added together, small preview, what it does, how it is worked out, keys along the bottom
- [ ] B-4 Settings of an indicator kept by name, one of them used for every new copy (`indicatorPresets` in Vela)
- [ ] B-5 Drafts: levels, trend lines, patterns and gaps found by our own rules, drawn faint, each with its state (waiting, in play, held, broken, old). A click keeps one as a drawing. Drafts say nothing about buying
- [ ] B-6 How often such a pattern worked on this name in the past, with the count and the average of any other day beside it. Nobody we read shows this
- [ ] B-7 A stretch of the chart marked with the mouse: change, range, volume against usual, what the market did, events inside it

### Step 6: any card of any lab
- [ ] L-1 "Add to workspace" on every card of Portfolio, Factors, Volatility, ML and Research
- [ ] L-2 A card about one name follows the link; others keep their inputs
- [ ] L-3 The Screener checklist's "send to the workspace" is closed by this

## 7. Compared, so we do not build what we have

| | Theirs | Ours | So |
|---|---|---|---|
| Indicators | 97 with a description, more in the marketplace | About 99 scripts, Vela's own studies, and the reader's in Pine or Python | The number is enough. Work on finding, sets and settings |
| Chart types | 17 with TPO and footprint | Candles to Kagi and point and figure, volume maps | Enough |
| Order flow | Real trades and order books, mostly crypto | Daily volume spread over the bar, an estimate and named so | Dropped until we have trades to read |
| Screener | About 5,000 US names, 100 and more fields, technical filters still planned | Formulas, ranking, histograms, treemap, tests, proof | Ours goes deeper, theirs is quicker to use. Step 4 |
| Tests | One name, 5,000 bars free and 20,000 paid. Trying many settings is still planned | Portfolios, sweeps, hold-out, validation | Ahead. Bring it into view with the report widget |
| Alerts | In their cloud, 200 free | While the page is open | Waits for the daily price job |
| AI | Chat, code, drafts on the chart, MCP | Parked with Studio | Drafts need no AI. The rest stays parked |
| Price | Free, or $14.92 a month by the year | | |

## 8. Left out

- **Dropped:** trading from the chart, order book and trade tape widgets, bots, cashback, marketplace, public feed, tick and second bars. Each needs a broker, trades we do not have, or a business we are not in.
- **Later:** alerts that run with the page closed, on drawings and on a whole list (daily price job); AI chat about the chart (parked with Studio); themes made by the reader.

## 9. What could go wrong

| Risk | What we do |
|---|---|
| The desk change breaks Build | Step 2 ships alone, with every scratch check of the chart and Build run before and after |
| Too many live charts | Limit, sleep, shared requests (section 5) |
| It becomes as busy as theirs | One chart at the start, one drawing dock, controls on hover, 53 buttons on screen today and fewer after step 1 |
| Links confuse | What only takes follows the active chart without any link |
| dockview's look shows through | Its tabs and headers are replaced by `Frame`; only its splitting and dropping is used |
| Vela changes under us | Pinned version, and only its documented calls are used |

## 10. After this

Research, with the same frame, so its cards arrive in the workspace already finished. It gets its own list.

## Sources

charting.com: [workspaces](https://charting.com/docs/guide/getting-started/Workspaces), [widgets and links](https://charting.com/docs/guide/getting-started/Widget-Hub), [drawing](https://charting.com/docs/guide/platform/chart-widget/Drawing-tools), [keys](https://charting.com/docs/guide/platform/chart-widget/Drawing-Tools-Keyboard-Shortcuts), [chart settings](https://charting.com/docs/guide/platform/chart-widget/Chart-settings), [indicators](https://charting.com/docs/guide/platform/indicators/indicators-overview), [lists](https://charting.com/docs/guide/platform/watchlist-widget/Creating-and-managing-watchlist), [screener](https://charting.com/docs/guide/platform/stock-screener/Stock-screener-overview), [drafts](https://charting.com/docs/guide/platform/ai-assistant/Ask-AI-on-chart), [tests](https://charting.com/docs/guide/platform/backtesting-widget/strategy-backtesting), [phone](https://charting.com/docs/guide/getting-started/Mobile), [prices](https://charting.com/pricing), [roadmap](https://charting.com/roadmap), [terms](https://charting.com/terms-and-conditions). dockview: [what is free](https://dockview.dev/docs/overview/licence), [windows](https://dockview.dev/docs/core/groups/popoutGroups), [rendering](https://dockview.dev/docs/core/panels/rendering). Vela 0.11.7: `docs/user/workspace.md`, `drawing-tools.md`, `api-reference.md`. Motion: [Emil Kowalski's standards](https://github.com/emilkowalski/skills/blob/main/skills/review-animations/STANDARDS.md).

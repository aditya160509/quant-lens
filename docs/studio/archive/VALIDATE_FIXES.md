# Validate: what is still wrong

Found on 2026-12-24 by looking at all six tabs with a real run (SMA cross, ten names, quick profile) and reading the code behind them. Every feature in [FEATURES.md](../plan/FEATURES.md) works. This list is about how good it looks, how much can be set, and how strong the engine is.

Tick here. When all are done, tick V-91 in FEATURES.md and move this file to the archive.

## The bar

- Every card looks as finished as the best cards on Backtest and Optimise, at 1440 and 390 px, light and dark.
- Every number a test uses can be changed by the reader, with a good value to start from and one click back to it.
- Every output can be redrawn as any chart its data allows, at least as freely as on ML.
- A change on a card runs that test alone, not the whole validation.
- No card is slower, vaguer or emptier than the one beside it.

## 1. Settings

Before this, only Scenarios and Compare had controls on the card. Edge has one switch, and so does Stress. History's certificate, Statistical power, Walk-forward matrix, Cross-validation paths and Overfitting have none of their own. The values below are fixed in the code.

### All cards

- [x] VF-1 Settings on every card, in one small menu at its top right, in the same place each time. The answer updates without running the validation again
- [x] VF-2 Choose which statistic the tests read: skill, Sharpe, return, worst fall, or a formula
- [x] VF-3 Choose the number of runs per test, with the time it will take. Today it comes only from Quick, Standard or Full
- [x] VF-4 Save a set of settings under a name and use it for the next validation. Today only the bars, shocks, markets, challenge rules and rounds are kept
- [x] VF-5 A mark on each value that was changed, and a reset for the card
- [x] VF-6 Hiding, moving, resizing and copying a card work from its menu. Drag to move and resize as well, and keep named layouts
- [x] VF-7 Tables inside designed cards: pick the columns, sort by any of them. Today that works only after View is set to Table
- [x] VF-8 On each designed line chart: linear or log scale, show or hide lines, choose dates, add a benchmark. Today log and dates need View first, and there is no log axis

### Each test

| Id | Done | Card | What should be set | Fixed before |
|---|---|---|---|---|
| VF-9 | [x] | Shuffled prices | Whole days, blocks of days, or signs; runs | Whole days |
| VF-10 | [x] | Random entries | Match holding time, number of trades, market state or side; runs | Holding time and trades |
| VF-11 | [x] | Walk-forward | Windows, length, gap, rolling or from the start, what is chosen by | Only in the run form, not on the card |
| VF-12 | [x] | Walk-forward matrix | Rows, columns and the pass mark | 3 to 8 windows, 1 to 5 times the length, 50% |
| VF-13 | [x] | Random out-of-sample | Share held back, number of blocks, gap | 30%, 20 blocks, 5 days |
| VF-14 | [x] | Luck test | Which tries count, and the method of correction | All tries |
| VF-15 | [x] | Cross-validation paths | Groups, test groups and gap | 6, 2 and 5 days |
| VF-16 | [x] | Overfitting | Number of parts | 8 |
| VF-17 | [x] | Concentration and decay | How many days, years or names to take out; where to cut the past | Best 5 and 10 days, one year, one name, two halves |
| VF-18 | [x] | Statistical power | Any true Sharpe, error rate and number of years | Four Sharpes, 5% |
| VF-19 | [x] | Altered price history | Size of the change, length of blocks, calm or wild | A quarter of daily volatility, 60 days |
| VF-20 | [x] | Parameter sensitivity | Reach and steps; two settings together as a map | 30% either way in steps of 10%, one at a time, first six settings |
| VF-21 | [x] | Costs and fills | Any cost, delay, share missed and share of volume | Fixed lists up to 8 times, 10 bars and 50% |
| VF-22 | [x] | Trade simulation | How far exits, stops and targets move; share skipped; fewer wins | 30%, 10%, and 5, 10 and 15 points |
| VF-23 | [x] | Market regimes | Own regimes: trend length, volatility cut, or a rule | 200-day trend and median volatility |
| VF-24 | [x] | Data quality | The limit for each check | Fixed |
| VF-25 | [x] | Breaking points | The share that counts as broken, and which changes to push | Half |
| VF-26 | [x] | Expected live performance | Horizons, how sure, and the usual loss from test to live | 1, 3, 6 and 12 months, nine in ten, 73% |
| VF-27 | [x] | Grade accuracy | Number of markets, and with a planted edge as well as none | 20, no edge |
| VF-28 | [x] | Strategy comparison | Statistic, dates and how sure | Sharpe, whole period, 5% shared over the rivals |
| VF-29 | [x] | Combined portfolio | The limits on Portfolio: most weight, rebalance rule, leverage | Method and typed weights only |

## 2. Any output, any way (the custom output engine)

ML, Research and Screener share one engine (`frontend/src/modules/research/outputs/explore.tsx`, `OutputCard.tsx`). From View on a card, any output becomes any of 12 charts its columns allow: line, area, step, columns, diverging bars, scatter, histogram, heatmap, ranked list, treemap, pivot or table. The reader picks the columns, colour, size, grouping (mean, median, sum, count), small multiples, transform (cumulative, rebased, z-score, rank, log), dates, order, how many, a marked level, and chart beside table. Another run can be laid over it. Every choice is kept for the card, and can be made the default for that kind of output.

ML goes further in three ways: each output says what its columns mean, so the right chart is picked by itself (`MlAuto`); cards have second designed views (for example By sector or Treemap); and selecting points on a scatter opens them.

### Bring Validate up to it

- [x] VF-80 15 cards besides the Verdict are wired to the list of tests, so View shows that list and not their own data: Expected live performance, Grade accuracy, Statistical power, Position size and capital, Custom shock, Funded-account challenge, Other markets, Strategy comparison, Elimination rounds, Combined portfolio, Validate other strategies, Hold-out, Certificate, Validation history and Import a trade list. Give each its own rows
- [x] VF-81 Scenarios and Compare work out their answers on the page, so the engine never sees them. Hand the live answer to it, so every slider result can be charted, copied, exported and pinned
- [x] VF-82 Say what each column means for every Validate output (time, group, value, range, unit), as ML does, so View starts on the right chart with the right format
- [x] VF-83 Second designed views on every card that has more than one way to be read. Validate has none. For example: Shuffled prices as a histogram, a running p value or a table; Walk-forward as lines, bars per window or a timeline; Parameter sensitivity as bars, lines or a map
- [x] VF-84 Cards with several parts (Trade simulation, Costs and fills, Combined portfolio) let the reader choose which part View works on. Today only the first can be reached
- [x] VF-85 View and the menu are hidden until the card is pointed at. Always show them, and make them reachable on a phone
- [x] VF-86 Every choice survives a new run, another strategy and another device. Today it is kept in the browser only

### Go beyond it, for every lab

- [x] VF-87 More charts: box, violin, dots, dumbbell, forest with ranges, waterfall, stacked area, radar, calendar and paths with a range. Most are already drawn in `frontend/src/charts` and cannot be picked
- [x] VF-88 Several outputs on one chart: any columns from any card, joined by date or name, with a second axis only when asked for
- [x] VF-89 Own columns by formula, for example `skill / fall` or a 20-run average, usable in any chart
- [x] VF-90 Filter by any column before drawing, and select on one card to light up the same dates, names or runs on all of them
- [x] VF-91 Full styling: title, axis names, limits, log or linear axis, number format, colour for each line, labels at points, notes on dates, height
- [x] VF-92 Build an output from nothing: pick data, chart and columns, give it a name, and place it on any tab
- [x] VF-93 An output in Python: a cell that reads the run's tables and returns a table or a chart, kept as a card. Uses Build's cells and their limits
- [x] VF-94 Own tabs and boards, with cards from Backtest, Optimise and Validate side by side
- [x] VF-95 Save a chart as a template, use it on any run, and share it as a file or link
- [x] VF-96 Overlay up to eight runs instead of one, and any strategies, not only runs of the same page
- [x] VF-97 Ready for print: size, font and light theme for SVG, PNG and PDF, and one report of chosen cards in chosen order
- [x] VF-98 Agents can do all of this through the API: list the outputs, make a chart, place it, export it
- [x] VF-99 Stays smooth: a change drawn in under 100 ms with 10,000 rows

## 3. How it looks

### All tabs

- [x] VF-30 Empty space: Luck test, Random entries, Statistical power, Breaking points, Grade accuracy and Market regimes stretch to match a taller neighbour. Pair cards of like height, or fill the space with something worth reading
- [x] VF-31 Values at the ends of lines sit on top of each other (Strategy comparison, Cross-validation paths) and on the axis numbers (Skill and market, Walk-forward, Combined portfolio)
- [x] VF-32 "Linked zoom" floats beside the legend, or on a line of its own, like a stray label. Move it into the chart menu
- [x] VF-33 Histograms carry a row of statistics above and a sentence below on every card. Keep the marker and its value; put the rest on hover. The row also uses middle dots, which are banned
- [x] VF-34 Colour means different things: blue is yours in one chart and what beats you in the next, red is worse in one and as extreme in another. One meaning each
- [x] VF-35 One bar-chart style and one histogram style. Random entries and Luck test are drawn unlike Shuffled prices, though all three ask where the real result sits
- [x] VF-36 Long findings in red read as errors. Colour the mark, keep the sentence plain

### Verdict

- [x] VF-37 The reason breaks inside "(p 0.20)". Keep it to one short line and put the p value beside the test
- [x] VF-38 The reason is said again word for word in the first test under it
- [x] VF-39 Findings are full sentences that take time to read. Aim for a few words and a number
- [x] VF-40 Grade accuracy is an empty card with a button. Show the measured error rate straight away
- [x] VF-41 "After every try 0.00" needs its meaning on hover

### Edge

- [x] VF-42 Luck test: every bar is blue, so nothing shows where the strategy stands. Mark it
- [x] VF-43 Random entries: no line at the real trade, and no numbers under the bars
- [x] VF-44 Random out-of-sample: two columns are both called "Held back"
- [x] VF-45 Concentration and decay: percentages and money in one column
- [x] VF-46 Cross-validation paths: every line is the same grey. Show the middle one and the range
- [x] VF-47 Overfitting speaks in logits. Say how often the winner fell into the lower half

### Stress

- [x] VF-48 Altered price history: the two lines lie on each other and the band cannot be seen. Draw the difference, or the spread of results
- [x] VF-49 Costs and fills: two flat lines tell nothing. Show the cost at which the skill is gone, against the cost today
- [x] VF-50 Trade simulation: two unlabelled tables, and rows like "Nothing left at 15%" that need explaining
- [x] VF-51 Shocks and other markets: shocks, later starts, halves and markets are four questions in one table. Split them, with a picture for each shock

### Scenarios

- [x] VF-52 Position size and capital: one chart and one table is thin. Add the range of paths at the chosen size
- [x] VF-53 Custom shock: draw the shock on prices as well as on the account, and let it be drawn by hand
- [x] VF-54 Funded-account challenge: show the paths that passed and failed against the target and the loss line

### Compare

- [x] VF-55 Strategy comparison: one line at 30 times flattens the rest. Log scale by default
- [x] VF-56 Elimination rounds: the reason is cut off, and the same words repeat on every row. Say the number that failed and its bar
- [x] VF-57 Elimination rounds: rules are typed as text. Offer a picker for statistic, sign and value, and keep typing for those who want it
- [x] VF-58 Names that are too casual: First look, Is it skill, New days, Rough handling, Held together, "Grade them together"

### History

- [x] VF-59 "Random unseen parts" is the old name; test names must match their cards everywhere (verdict, history, bars, exports)
- [x] VF-60 Several validations on one day look the same. Add the time, profile and period
- [x] VF-61 A line of grade and skill over versions
- [x] VF-62 Pick any two validations and see what changed. Today each is compared only with the one before

## 4. The engine

- [x] VF-63 Run one test alone. Today any change to a test means running the whole validation
- [x] VF-64 Python strategies take about 40 seconds on Quick. Each pass starts a new process (about 0.3 s). Keep one ready and send it many passes
- [x] VF-65 Python, missed entries: the trades are taken out of the finished account, so the freed money is not used again. Trade it again instead
- [x] VF-66 Python, late entries: the strategy is shown older prices, which is close to a late order and not the same
- [x] VF-67 Too few repeats: missed entries use 5 runs on Quick, so 10% missed came out better than none (117% kept). Repeat until the answer is steady, and show its range
- [x] VF-68 "Keeps 97%" of a skill near zero says little, so weak strategies pass Stress (9 of 11 for a D). Compare with the noise in the skill, or do not score it
- [x] VF-69 Quick uses 19 shuffled markets for the search test, so the best p it can give is 0.05, exactly the pass mark. Use enough for a real answer
- [x] VF-70 Names that never died: the verdict only mentions it, and momentum on ten survivors got an A. It should lower the grade
- [x] VF-71 The grade was measured on ten names and three rules. Measure it on more names, short strategies, Python and strategy sets, and show the error rate for each
- [x] VF-72 Strategy sets use the same bars as one strategy, and their error rate has not been measured
- [x] VF-73 The bar for strategies that move together (0.50) was chosen, not measured
- [x] VF-74 Tests that ask the same thing each get a vote. Weigh them by how much new they add
- [x] VF-75 Speed: Quick on 100 names went from 21.9 to 9.2 seconds on this machine, with every p value equal. The shuffled pasts were made on one core; now each core makes its own and shares indicators inside it
- [x] VF-76 Daily bars cannot show a loss won back before the close, or whether the stop or the target came first. Use the day's high and low to give the worst case
- [x] VF-77 Rounds stop at 60 candidates. Lift it once one test can run alone
- [ ] VF-78 Not yet run on the full market data; only on the 127 names on the build machine. Now V-92 in FEATURES.md, waiting on the market file
- [x] VF-79 The new alarm line on Live, seen on screen on a frozen strategy; the Paper, Channels and Reconcile cards now show before there is anything in them

## Order

1. VF-63, then VF-1 to VF-5: settings on every card need a test that can run alone.
2. VF-80 to VF-86: every card on the custom output engine.
3. The engine faults that change answers: VF-65 to VF-74.
4. The look of every tab, one at a time: Edge, Stress, Verdict, Compare, Scenarios, History.
5. The settings of each test (VF-9 to VF-29), done with its card.
6. Speed: VF-64 and VF-75.
7. Beyond the engine: VF-87 to VF-99. Built once in the shared engine, so every lab gets it.

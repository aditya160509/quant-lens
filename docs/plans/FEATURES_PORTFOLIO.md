# Portfolio features

Every Portfolio feature worth having, in one list, with what is built. The research behind it, with sources and prices, is in [PORTFOLIO_RESEARCH.md](PORTFOLIO_RESEARCH.md). Last checked 2026-12-25.

- `[x]` works for the reader and was seen working in a browser. `[ ]` is not finished, with its reason:
- **Partly**: some of it works; "Left" says what does not. **Blocked**: waits on data. **Later** and **Dropped**: decided, with the reason. A backend without a screen is not done.
- This is the only Portfolio tracker. Tick items here and nowhere else.
- **Top** marks what matters most: ten in the first pass, 24 in the second.
- Old ids are in brackets: `P-` and `OD-` from Studio's list, `A1` to `G6`, `P1` to `P23` and ideas `i1` to `i8` from the [November review](../reviews/product/PORTFOLIO_V2_PRODUCT_REVIEW.md).

## Rules

- Seven pages: Overview, Performance, Risk, Stress, Construct, Backtest and plan, Rebalance. One saved portfolio is the thread: make or import it once, and every page is about it.
- A page is finished when every item is built or put off with a reason, it passes [UI_GUIDE](../studio/standards/UI_GUIDE.md), [UI_CANON](../studio/standards/UI_CANON.md) and [CODE_STANDARDS](../studio/standards/CODE_STANDARDS.md), and it was used in a browser at 1440 and 390 px, light and dark.
- Every number is checked against something independent: a closed form, a case worked by hand, or skfolio.
- Weights at a date use only data before it, tested by cutting the data.
- Equal weight is the benchmark for every method, out of sample and after costs. When equal weight wins, the page says so.
- Every method and setting tried counts as a try.
- Tax and planning figures are estimates with the reader's own rates, and say so.

## Pages

| Page | Question | Chart that answers it | Beside it | Can be set |
|---|---|---|---|---|
| Overview | How is my portfolio, and what should I do? | Value against the same money in the benchmark | Value, day, gain, yearly return, risk, worst fall; actions; holdings | Holdings, targets, limits |
| Performance | What did I earn, and what made it? | Portfolio against benchmark | Money-weighted, time-weighted, skill against market; by holding; by trade | Period, benchmark, grouping |
| Risk | What can I lose, and which holding causes it? | Share of money beside share of risk | Volatility, daily loss limits and how often they broke, beta, bets | What-if trade, method, confidence |
| Stress | What happens in a crisis? | Each past crisis on today's holdings | Worst holdings, own shock, what it takes to lose X | Shocks, loss, correlation |
| Construct | What should I hold? | Every method on unseen years after costs, against equal weight | Weights, frontier, chance that the winner is luck | Method, limits, views, blend |
| Backtest | How would this mix have done, and does the rule matter? | Growth against benchmark and equal weight | Rebalance rules, start dates, costs, tax, money in and out | Rule, costs, tax rates, cash flows |
| Rebalance | What do I trade? | Now, target and after, for each holding | Orders in whole shares, cost, tax, risk before and after | Band, money in or out, lots, rates |

## Where it stands

| Area | Done | Partly | Open | Blocked, later or dropped |
|---|---|---|---|---|
| Portfolios and import | 15 | 0 | 0 | 3 |
| Overview | 7 | 0 | 0 | 1 |
| Performance | 11 | 1 | 0 | 0 |
| Risk | 11 | 2 | 0 | 1 |
| Stress | 8 | 0 | 0 | 0 |
| Construct | 15 | 0 | 0 | 0 |
| Backtest | 11 | 0 | 0 | 0 |
| Plan (inside Backtest) | 6 | 0 | 0 | 0 |
| Rebalance | 10 | 0 | 0 | 1 |
| Strategies in a portfolio (carried from Studio) | 10 | 1 | 0 | 0 |
| Every page | 9 | 0 | 0 | 0 |
| Engines | 9 | 0 | 0 | 1 |
| Second pass | 95 | 5 | 0 | 7 |
| Dropped or later | 0 | 0 | 0 | 7 |
| **Total** | 217 | 9 | 0 | 21 |

## Next

The second pass (PF-200 on) is built. Nine of its items are partly done; each says what is left. The largest:

1. What your sizes did against the sizes your views asked for (PF-216). Every change of a view is now kept, so this can be judged once there are some months of them.
2. The line held and the line tried together on every chart (PF-296). The Try page draws both; other pages show the trial alone.
3. Weights by market value for an index of your own (PF-239), which need the owner's full files.

The first pass is built. What is left of it needs the owner's full data:

1. Open Performance, Against the benchmark, and Risk, What causes it, with the factor files in place (PF-40, PF-55). Then the same with the macro file (PF-56), and Risk, Strategies, by sector (PF-153).
2. Look at speed and at names that stopped trading on the full market file. The sample here has 127 names and every one still trades, so results on it look better than they should. Backtest says so on the page.
3. The later items (PF-17, PF-27, PF-63, PF-195), if they are ever wanted.

## Decided while building

- **The past does not price the future.** Plan and bet size assume a Sharpe ratio of 0.4 above cash, not the 17% a year these holdings made. The reader can choose the past or an own figure.
- **Everything is compared at the same risk.** A method that earns more only by being bolder is not called better. Luck is tested the same way, and the false-alarm rate is a test.
- **Trades added to a portfolio typed in by hand keep what it held**, as shares already there when the record opens.
- **One account of a portfolio is a view**, not a copy: it is changed in the whole portfolio.
- **An own method in Python runs in Studio's sandbox**, not in a second one. It is tried on unseen years beside the others and counts as a try.
- **Not carried from Studio:** capped Kelly, momentum of members and the drawdown throttle as weighting methods. The first is the bet size card, the other two are rules under Backtest, Switching. Names are banned in the strategy's own universe.
- **`/studio/portfolio` opens `/portfolio`.** OD-20 asked for no redirect; a link kept by a reader should not end on an error page, so there is a plain one. Old runs and saved books open as portfolios.

## Portfolios and import

- [x] PF-1 **Top** Save any number of portfolios by name; every page follows the chosen one (OD-20a, B1; Portfolio Visualizer keeps 50 for $30 a month)
- [x] PF-2 **Top** Import holdings by paste, CSV or Excel: tickers with shares, value or weight; columns recognised by name; a preview says what was not understood before anything is saved (C6, i7; testfolio Pro $12.50)
- [x] PF-3 Import a broker's transaction history: buys, sells, dividends, deposits, fees; the same file twice adds nothing (P1, P22, G6; Sharesight, Portseido $8)
- [x] PF-4 Edit holdings in a table: shares or weight, cost, target, group; add, remove, undo (B2)
- [x] PF-5 Cash and short positions count in every number
- [x] PF-6 A Studio strategy as a holding beside shares, with its own weight (OD-20a, P-5, P16; RealTest $389)
- [x] PF-7 A saved portfolio as a holding of another one (P-5)
- [x] PF-8 Ready-made portfolios to start from: 60/40, three funds, all weather, permanent, equal sectors (testfolio, PortfoliosLab)
- [x] PF-9 Duplicate, rename, delete with undo
- [x] PF-10 Symbol search that puts an exact and a leading match first (B5)
- [x] PF-11 Take a portfolio out as a file and bring it back; the same file works for other tools and agents
- [x] PF-12 Own groups for holdings (asset class, account, theme) used in breakdowns, limits and attribution (Sharesight custom groups; stands in for sectors where the sector file is missing)
- [x] PF-13 Several accounts in one portfolio, seen together or one by one (Kubera $250 a year)
- [x] PF-14 Own return series as a holding (Portfolio Visualizer $30, testfolio $12.50)
- [x] PF-15 Names with short history: how much of each result rests on a stand-in, and which one (Macroplane says this on each replay)
- [ ] PF-16 Holdings in other currencies **Blocked.** No exchange rates (P-22)
- [ ] PF-17 House, private fund, bond at par: things with no price **Later.** Net-worth tracking is another product; cash covers the common case
- [ ] PF-18 Link to a broker account **Dropped.** Decided: no broker connections (P22)

## Overview

- [x] PF-20 **Top** The first screen answers "how is it, and what should I do" without a click: value, day, gain, yearly return, worst fall and the actions that matter (D1)
- [x] PF-21 Actions in order of what they are worth: outside its band, one holding with most of the risk, two holdings that are one bet, a limit broken, cash idle; each opens the place where it is fixed
- [x] PF-22 What changed since the last trading day and since your last visit: value, weights, risk, limits (Vanadis splits "your edits" from "the market")
- [x] PF-23 Holdings table: price, day, value, weight, target, drift, gain, share of risk, a year of price
- [x] PF-24 The date of the prices stands beside every live number (B4)
- [x] PF-25 Own limits: largest holding, group, volatility, daily loss, worst fall, beta; a broken one is shown first (Macroplane $19.99)
- [x] PF-26 Where the money is, by holding and group (P2)
- [ ] PF-27 Email when a limit breaks or it is time to rebalance **Later.** Needs the daily price update to run by itself (P21; testfolio Pro)

## Performance

- [x] PF-30 **Top** Return three ways, each named by the question it answers: gain in money, yearly return on your own deposits (money-weighted), return of the holdings alone (time-weighted) (r/investing, Ghostfolio; Capitally $7)
- [x] PF-31 **Top** The same deposits on the same days in the benchmark, and the difference in money
- [x] PF-32 Returns by period against the benchmark: 1 month to all, each year, each month (P10)
- [x] PF-33 What each holding added over any period, summing to the total (Sharesight Standard $18)
- [x] PF-34 Against the benchmark by group: allocation, selection and interaction, linked over time so they add up (D5, P13; Koyfin $299)
- [x] PF-35 Skill or market: how much of the return was the market, and what a benchmark with the same risk made, tracking error and information ratio (P-21; Exent $59)
- [x] PF-36 What your own trades added: the portfolio against itself had nothing been traded (Capitally)
- [x] PF-37 Price, dividends, fees and tax apart (Ghostfolio issues)
- [x] PF-38 Worst falls: when, how deep, how long, which holdings caused each (F03)
- [x] PF-39 Rolling return, risk and beta over a window you choose
- [ ] PF-40 Return explained by factors, Fama-French and momentum, with the part left over (D5, P6) **Partly.** Built, and checked against statsmodels and a made-up file in the published format. Left: a look on the real factor files, which are not on the build machine. The card stays hidden without them
- [x] PF-41 Realised and unrealised gain by lot

## Risk

- [x] PF-50 **Top** Share of the money beside share of the risk for each holding; a hedge shows below zero (Vanadis, MEDGE)
- [x] PF-51 **Top** What-if: change, add or remove holdings and see volatility, loss, beta and stress before and after, before trading (TradeShock, Macroplane)
- [x] PF-52 Volatility ahead, with the method chosen by the reader, and how right that forecast has been (P10, C5; bias statistic, Axioma)
- [x] PF-53 **Top** Daily loss at a chosen confidence, three ways, each scored day by day against what happened: how often broken, whether in clusters, how bad beyond (P10; Kupiec, Christoffersen, Acerbi and Székely)
- [x] PF-54 What it moves with: market, small companies, bonds, credit, gold and more, measured with funds (E4 in part; Vanadis, Macroplane)
- [ ] PF-55 Factor exposure, Fama-French (P6) **Partly.** What it moves with can be measured with the factors (card settings, Measured with). Left: a look on the real factor files
- [ ] PF-56 Exposure to volatility, rates and credit spreads (E4, F05) **Partly.** Built the same way, from daily changes of the volatility index, the ten-year rate and the high-yield spread. Checked with a made-up file. Left: a look on the real macro file
- [x] PF-57 How many separate bets it holds, by weight and by risk (P-8, P-9)
- [x] PF-58 Correlation of the holdings, sorted so related ones sit together, with the tree (P-10, P-26, P15, F08)
- [x] PF-59 Correlation on the market's worst days against all days, and the diversification that disappears (P-13 in part; Page and Panariello)
- [x] PF-60 Holdings that are close to one bet (P-15 in part; ETF overlap tools)
- [x] PF-61 Days to sell each holding at a share of its volume, and the cost of hurrying (P14, E5, F07)
- [x] PF-62 Chance of a fall of a given size within a given time
- [ ] PF-63 Risk by market state **Later.** The hidden-state model refits for minutes and nobody asked for it (F06, G1)

## Stress

- [x] PF-70 **Top** Past crises on today's holdings, day by day, with the part that is estimated (E1, P11, P-14)
- [x] PF-71 Own scenario: move the market, a holding or a group, with the rest following as they usually do or standing still (E2; TradeShock)
- [x] PF-72 What it takes to lose a given amount: the most likely set of moves, and how unusual they are (E2, P12)
- [x] PF-73 Correlations jump to a chosen level (P-13)
- [x] PF-74 The worst day, week, month, quarter and year this mix would have had
- [x] PF-75 Which holding does the damage in each crisis
- [x] PF-76 Keep own scenarios by name and run them all together
- [x] PF-77 A hedge: which fund cuts the loss most, sized on one part of the past and shown on the rest (Macroplane)

## Construct

- [x] PF-80 **Top** Every method on years it has not seen, after costs, against equal weight, with the chance that the best one is luck (C1, D4, i6, P-16; nobody shows this)
- [x] PF-81 Methods: equal weight, inverse volatility, minimum variance, equal risk, hierarchical, maximum diversification, maximum Sharpe, mean-variance, minimum expected shortfall, own risk shares (P7, P-6)
- [x] PF-82 Limits: least and most for each holding and group, turnover, borrowing, shorts, cash kept, holdings banned (P-11)
- [x] PF-83 Which limits bind, and what each costs (C3)
- [x] PF-84 Own views, mixed with what the market implies (Black-Litterman) (P7)
- [x] PF-85 Frontier with the portfolio, each holding and each method on it, and how wide the uncertainty is (C2, P9, P-18)
- [x] PF-86 Pull any method towards equal weight, with the amount shown (Tu and Zhou)
- [x] PF-87 How each covariance estimate did on unseen data (C5)
- [x] PF-88 How much the weights jump from one estimate to the next (F01)
- [x] PF-89 Take the weights as targets with one click, and go to the orders
- [x] PF-90 **Top** Best mix from a larger list, holdings or strategies, under limits for fall, correlation and number, chosen on one part of the past and shown on the rest, every mix counted (P-29; StrategyQuant Ultimate $4,900)
- [x] PF-91 What to add: which candidate would improve this portfolio most (Build Alpha "portfolio lift" $1,497)
- [x] PF-92 How much to bet: growth against the share of full Kelly, with costs (C4, F10)
- [x] PF-93 Aim at a volatility, with the rest in cash (P-5 in part)
- [x] PF-94 Own method in Python (P-6)

## Backtest

- [x] PF-100 **Top** Any saved portfolio backtested against its benchmark and equal weight, with drift, costs and any rebalance rule (OD-20b, P4, D2, P-7, P-19)
- [x] PF-101 Every rebalance rule side by side: never, monthly to yearly, bands of any width, bands that trade back only to the edge (testfolio Pro; Vanguard)
- [x] PF-102 The luck of the rebalance day: every possible day, and the spread (Hoffstein)
- [x] PF-103 Every start and end year as a map (Portfolio Charts)
- [x] PF-104 At other costs, and the cost at which the edge is gone
- [x] PF-105 After tax, with your own rates and lots (Studio K-59; testfolio Pro)
- [x] PF-106 Money paid in and taken out along the way
- [x] PF-107 Verdict: is it better than equal weight and than its benchmark, or luck; years of record needed (D1, D4, F02)
- [x] PF-108 Weights chosen again from the past only, on a schedule, with the weights over time (P-8, P-16, P-28, D3)
- [x] PF-109 Switch rules: hold the strongest, change method on a market rule, throttle on a fall (P-2, P-24, P-27, P8)
- [x] PF-110 Months, falls and rolling figures (D2)

## Plan (inside Backtest)

- [x] PF-120 Will it last: money in or out for years ahead, the chance it runs out and how big the gap is, side by side (P5, E3; Kitces, PortfolioPilot)
- [x] PF-121 The most you can take out at a chance you accept
- [x] PF-122 Guardrails: cut or raise what you take out when the plan drifts, and what that does to it
- [x] PF-123 Risk that falls as the date comes near (glide path)
- [x] PF-124 What to pay in to reach a goal
- [x] PF-125 Own return expectations in place of the past (Portfolio Visualizer $30)

## Rebalance

- [x] PF-130 **Top** Orders that reach the targets: whole shares, smallest trade, cash left over (testfolio, Passiv $99 a year)
- [x] PF-131 New money in without selling, and money out with the least drift (RangefinderInvest)
- [x] PF-132 Trade only what is outside its band, back to the target or to the edge (P-7)
- [x] PF-133 Tax lots: highest cost, oldest, or least tax first, with the gain, the days held and an estimate at your rates
- [x] PF-134 Losses that could be taken now, with the 30-day rule flagged
- [x] PF-135 What the trades cost against the drift they remove, so "do nothing" can win
- [x] PF-136 Risk before and after the orders
- [x] PF-137 Orders as a file or copied text
- [x] PF-138 Mark orders as done, so the holdings follow
- [x] PF-139 Orders large against the day's volume are flagged (F07, F11)
- [ ] PF-140 Send orders to a broker **Dropped.** Decided: no real orders

## Strategies in a portfolio (carried from Studio)

- [x] PF-150 Combine saved strategies, alone or with shares, by any method on the Construct page (P-1, P-6, P-25, G2)
- [x] PF-151 A strategy's start date, on or off, and its own volatility target (P-5)
- [x] PF-152 Opposite trades on one name cancel before costs, and what that saves (P-17)
- [ ] PF-153 The names held across strategies on the last day: gross, net, cash, borrowing, by sector (P-9, P-11, P-23) **Partly.** Left: by sector is built, but the sector file is not on the build machine, so it was only seen saying that no sector is known
- [x] PF-154 Size each strategy can carry (P-9)
- [x] PF-155 Without each member (P-12)
- [x] PF-156 Warnings: two strategies that are one, or that trade against each other (P-15)
- [x] PF-157 Send the set to Validate (P-3)
- [x] PF-158 Run the set on paper from today, with one netted order list and profit by member (P-20)
- [x] PF-159 Old Studio books and shared links keep opening
- [x] PF-160 `/studio/portfolio` and its links removed (OD-20c)

## Every page

- [x] PF-170 Every output redrawn, exported and copied, with what each column means (B3, F5, i1, i8)
- [x] PF-171 Every number an engine uses can be changed, starts at a good value and goes back with one click (i4, F3)
- [x] PF-172 A link that reopens the same page with the same portfolio and settings (F1, i2)
- [x] PF-173 Two portfolios or two runs side by side (F2, i3)
- [x] PF-174 The limits of the data stand with the result, once (B4, A5, i5)
- [x] PF-175 One-page and full PDF (F4, P20)
- [x] PF-176 Phone, light and dark (P-4)
- [x] PF-177 Tries counted for each portfolio, and used in every verdict (D4, i6)
- [x] PF-178 The page's own routes documented for agents, with the same names

## Engines

- [x] PF-180 Long-only weights in Studio's portfolio are the unconstrained ones with negatives cut off, which is not the best long-only answer; use this module's solver (OD-20, merge map 17)
- [x] PF-181 Attribution splits a group held on one side only into false selection and interaction
- [x] PF-182 One stress test fails on a machine without factor files; past crises should use the holdings' own prices first
- [x] PF-183 Stress verdict thresholds are set in code (A1)
- [x] PF-184 The ruin probability is removed (A2)
- [ ] PF-185 Amihud's measure uses close to close, as its definition says (A3) **Dropped.** The measure went with its engine; days to sell (PF-61) uses the dollars traded a day
- [x] PF-186 Dead helpers removed (A4)
- [x] PF-187 Hierarchical risk parity takes the tree's linkage as a setting, Ward by default (merge map decision 5)
- [x] PF-188 Solving fast enough to move a slider: compiled long-only solver, equal to the general one
- [x] PF-189 Engines with no page removed: systemic risk, signal decay, execution schedule (F09, F11, F12, G3, G4, G5)

## Second pass (researched 2026-12-25)

What the paid tools sell, what shipped in 2026 and what people ask for that the list above does not have. Sources and prices are in [PORTFOLIO_RESEARCH.md](PORTFOLIO_RESEARCH.md), section 13. An item that adds to an older one says what is there now.

### Yours to shape

- [x] PF-200 **Top** Own pages: any cards from any page, placed and sized by hand, named, started from a template; one period, portfolio and benchmark for the page, or its own for a card (Portfolio Performance has 48 widgets free; Koyfin; portfolio-lab.net. Reuse Studio's card layouts)
- [x] PF-201 **Top** Own measures: a formula over any figure, then used as a headline, a column, a limit and an aim for Construct (Stock Rover Premium Plus; Koyfin custom formulas, all in Premium $79 a month; testfolio My Metrics, Pro. Reuse Optimise's formula engine)
- [x] PF-202 **Top** Slice everything: one filter (holding, account, group, tag, age of the lot) that every card on the page follows, grouped by up to two things (Capitally $7 to $27 a month)
- [ ] PF-203 Saved views: filter, period, benchmark, columns and grouping under a name in the menu, opened with a key (Capitally bookmarks) **Partly** Left: the period and the columns in a kept view (filter, benchmark and the key work)
- [x] PF-204 Up to ten benchmarks at once: symbols, blends, own portfolios, inflation, cash plus a spread (Capitally, paid plans)
- [x] PF-205 Any return with something taken off it: inflation, cash or a benchmark, with every deposit deflated on its own day (Capitally, Discount by)
- [x] PF-206 Any period: two dates, named periods of your own, or a stretch dragged on any chart that the whole page follows (Studio's Backtest has the drag; portfolio-lab.net has return between two dates)
- [x] PF-207 **Top** Try it in a copy: every change to a portfolio made in a scratch copy with a list of the changes and all figures before and after, then kept or thrown away (Capitally project copies; Novus and FactSet PM Hub)
- [x] PF-208 Undo and redo for everything, and the portfolio as it stood on any day (Capitally)
- [ ] PF-209 Portfolio actions and a calculator in the search box, and a key for each main action (Capitally v2.74) **Partly** Left: the calculator in the search box
- [x] PF-210 Own presets for costs, tax, limits and methods, and defaults for each new portfolio (Venn Portfolio Policy; ArthaPilot)
- [x] PF-211 Tables that work like a sheet: search with wildcards and minus, colours by size, small charts in cells, totals that follow the filter (Capitally v2.72; Koyfin)
- [x] PF-212 Marks on the value line: trades, rebalances with their orders, deposits and your own notes (EuroFolio; Portfolio Performance)
- [x] PF-213 Show how any number was made: its formula, its inputs and the days it used, from a click (ArthaPilot publishes its methods; not seen on the number itself in the tools read)
- [x] PF-214 Hide money: every sum as a share, on screen and in what is shared (Capitally)

### Ideas and sizes

- [x] PF-215 **Top** Your own view of each holding: price if right, if wrong and in between, with a chance for each; the return it adds up to, the size it deserves under your limits, and the holdings whose size does not match (Alpha Theory, sold to funds by quote)
- [ ] PF-216 **Top** What your sizes did: as held, against the size your own views asked for and against equal sizes, with the chance it is luck (Alpha Theory says its suggested sizes beat the held ones by 3.9% a year over 14 years; its own figure, not checked) **Partly** Left: the sizes your own views asked for, which needs views kept through time (equal sizes and luck work)
- [x] PF-217 Views that went stale: the age of each, and how much of the money rests on old ones (Alpha Theory: targets under 90 days old went with better results)
- [x] PF-218 The reason for each holding, what would prove it wrong as a rule that is checked, and a day to look again (asked for on r/ValueInvesting and r/investing in 2026)
- [x] PF-219 A record of decisions: what you decided and why, the portfolio on that day, and what followed (ArthaPilot Household Review)
- [x] PF-220 Your own rules of conduct, and how often you broke them and what that cost (Ghostfolio issue 6601)
- [x] PF-221 **Top** Skill in your real trades: names, days bought and sold, sizes, sold too early, each in money with the chance it is luck (SEI Novus, Essentia, FactSet Cabot. Reuse Backtest's K-98 to K-101)

### Construct

- [x] PF-222 **Top** Aim at any of ten risks: volatility, downside swings, average swing, worst days, worst day, worst fall, average fall, ulcer, deepest falls and distance from the benchmark; the least of it, the most return for it, or the most return within limits (skfolio has 15, Riskfolio-Lib 28; testfolio Pro sells worst fall, Calmar and ulcer)
- [x] PF-223 **Top** Limits on the result: earn at least, swing at most, fall at most, stay this close to a benchmark, and the best mix that meets them all (ArthaPilot v2.14; MantaRisk Risk Target; asked for on r/LETFs)
- [x] PF-224 **Top** Limits as in life: number of holdings, smallest holding, smallest trade, this or that but not both, whole shares (Axioma, Barra Optimizer)
- [x] PF-225 **Top** Limits that may bend: when nothing fits, the limits that clash and by how much; bend them all as little as possible, those on the result first or those on holdings first (Axioma constraint hierarchy, Barra soft bounds)
- [x] PF-226 Why this weight: each holding's weight split between the aim and every limit that moved it (Axioma constraint attribution. PF-83 shows only what a limit costs)
- [x] PF-227 Limits on risk itself: market beta between two values, a group's share of the risk, no exposure to a chosen driver (Venn, Axioma, Riskfolio-Lib)
- [x] PF-228 Built against a benchmark: least distance from it, most return for that distance, limits on over and underweights (Bloomberg PORT, Barra)
- [x] PF-229 Long and short: neutral in money or in beta, each side with its own limits and borrowing cost (Barra, Axioma. Shorts and the longs plus shorts limit exist)
- [x] PF-230 Trading costs and tax inside the choice, so a small gain is not bought with a large sale (Axioma, cvxportfolio)
- [x] PF-231 Several steps ahead: the path of trades when a view fades and trading costs money (cvxportfolio, free. Try after the item above; keep only if it wins on unseen years)
- [x] PF-232 Views of any kind: on return, swings, correlation or order (A above B), with your trust in each (skfolio and fortitudo.tech, entropy pooling. PF-84 takes views on return)
- [x] PF-233 Your own assumptions saved as sets, as ranges and not points, and a mix that holds up across all of them (Venn forecasts; testfolio Monte Carlo optimiser)
- [x] PF-234 Three more methods: nested clusters, hierarchical equal risk, Schur (PortfoliosLab Max, $75 a month for two of them. No evidence that they beat equal weight; the unseen years test says so on the page)
- [x] PF-235 A blend of methods with your own shares, tested as one method (skfolio stacking)
- [x] PF-236 Slide along the frontier and watch the weights, risk and past move (testfolio Interactive Frontier; EuroFolio transition map)
- [x] PF-237 **Top** Nearly as good: a hundred quite different mixes within a hair of the best, to choose from by taste (testfolio Allocation Explorer shows nearby weights; no tool read shows this)
- [x] PF-238 Copy the behaviour of a fund, an index or a portfolio with a few names of your choice, with the distance on unseen days (portfolio-lab.net index replication; testfolio Match Factors, Pro)
- [ ] PF-239 Your own index: a list, a rule for the weights, tilts, names and groups left out, a cap, a day to refresh (Frec 0.09% a year from $5,000; Vise; Parametric. By market value needs the owner's full files) **Partly** Left: weights by market value, which need the full files (a list, a rule, a score for tilts, names left out, a cap and a day to refresh work in Construct and Backtest)
- [x] PF-240 Weights from a score of your own: rank, cut, cap, neutral by group (Portfolio123; Studio strategies already give scores)
- [x] PF-241 A fixed core and a part run by a method (Portfolio Visualizer Core-Satellite)

### Backtest

- [x] PF-242 **Top** Weights by your own rules without code: conditions on a price, a fall, swings or a month, then move all or part into cash, a name or another portfolio, drawn as you edit (testfolio Tactical; portfolio-lab.net. PF-109 has three fixed rules. Reuse Build's rule editor)
- [x] PF-243 Weights or on and off signals from your own file, by date, with the day they were known (portfolio-lab.net)
- [x] PF-244 **Top** Real borrowing: a multiple or a fixed loan, its own rate, the level of a margin call and the day it would have come; the multiple that would have been best and how badly it can go (portfolio-lab.net; testfolio Optimal Leverage; ArthaPilot)
- [x] PF-245 Every change of weights in a list: before, after, turnover, cost and what it earned until the next one (portfolio-lab.net)
- [x] PF-246 Many streams of money: start, end, sum or share, growing with prices (testfolio. PF-106 has one)
- [x] PF-247 Where new money goes and where withdrawals come from: towards the targets, one name, or an order you set (testfolio Pro)
- [x] PF-248 All at once or spread out, over every start day and any spread, and buying only on falls with a longest wait (testfolio Pro+ $25 a month)
- [x] PF-249 The chance that one portfolio beats another over 1 to 20 years (ArthaPilot)
- [x] PF-250 **Top** Against random portfolios: a thousand drawn from the same names under the same limits, and where yours falls (skfolio has random mixes; no tool read shows the comparison)
- [x] PF-251 Each holding's year ranked in colour, year by year (testfolio Returns Quilt)
- [x] PF-252 Each holding's figures beside the whole, over the same days (testfolio Asset Stats, Pro)
- [x] PF-253 How long you had to wait: worst, middle and best for each length of holding, and the length that never lost (portfolio-lab.net Entry timing. PF-103 has the map of years)
- [x] PF-254 Any line changed before use: borrowed, with a fee, capped, delayed, or joined to a stand-in you choose, with how well the stand-in fits (testfolio ticker modifiers)
- [x] PF-255 A portfolio as a symbol in Build, Chart and every benchmark box (testfolio Pro)
- [x] PF-256 Up to ten portfolios in one ranked table, with the after-tax winner named first (testfolio My Leaderboard, Pro; ArthaPilot. PF-173 has two)

### Risk and stress

- [x] PF-257 **Top** Your own drivers: any symbols, or one less another, as the things that move the portfolio, and how much of the risk is left over (testfolio custom factors; Venn; Clearwater Factor Risk Lens)
- [x] PF-258 The hedge that takes the unwanted drivers to zero with a few funds, tested on unseen days (multi-manager funds do this daily. PF-77 finds one fund)
- [x] PF-259 Hidden drivers found in the prices themselves, and the share of the risk in each (testfolio, ArthaPilot and Portfolio Visualizer, principal components)
- [x] PF-260 **Top** Risk rules tried on the past: cut by half after one fall, stop after another, come back when; what they saved and cost (reported for multi-manager funds, 5% and 7.5%, second-hand. PF-109 has one throttle)
- [x] PF-261 Risk through time: swings, beta, bets and shares of risk, for the portfolio as it was or for today's holdings (Capitally Historical allocation)
- [x] PF-262 Each measure on its own scale beside the benchmark, with your own marks for good and bad (Capitally Risk Report. Its single score is left out: one number hides the cause)
- [x] PF-263 How much can be sold in 1, 5 and 20 days, as volume dries up (Bloomberg PORT, Risk Shell. PF-61 has the days for each holding)
- [x] PF-264 Two holdings together through time, with the normal range and the days they broke it (OutputLens, testfolio)
- [x] PF-265 A loss explained: between two dates, by holding and by driver, adding up to it (Bloomberg PORT, FactSet)
- [x] PF-266 **Top** Scenario builder: moves for the market, drivers, groups or names, with swings, correlation, length and way back; the whole range of results and not one figure (Komaris Pro $19.99 a month; Orion $275 a month)
- [x] PF-267 Scenarios with a chance for each, what they add up to, and the mix that does best over them (Reflexivity; entropy pooling)
- [x] PF-268 Any stretch of the past replayed on today's holdings: dragged on a chart, or every fall of an index past a size (Orion and Risk Shell sell libraries of 50 to 100. PF-70 has a fixed list)
- [x] PF-269 One crisis after another, in an order you set (no tool read has this)

### Rebalance and tax

- [x] PF-270 **Top** Four ways to the target side by side: today, over months, with new money only, within a yearly limit on gains; tax, distance and risk of each (ArthaPilot Pro; Orion Custom Indexing; Quorus)
- [x] PF-271 **Top** One holding grown too large: brought down within a limit on gains, with the rest built round it meanwhile (Vise, Frec, Parametric)
- [x] PF-272 One set of targets across accounts, orders for each account, taxable sales last, and names an account cannot hold (Passiv, ArthaPilot, Orion; a constant request at Bogleheads)
- [x] PF-273 Which holding belongs in which account, at your own rates for each (ArthaPilot Pro)
- [x] PF-274 Plan a sale: which lots, the tax as each is added, and other choices beside it (AllInvestView; ArthaPilot Sale Tax Planner)
- [x] PF-275 Own list of replacements for losses taken, and a calendar of when each may be bought back (ArthaPilot; Capitally)
- [x] PF-276 Holdings marked never sell, only sell, do not buy or leave alone (Venn lock; Axioma)
- [x] PF-277 Your limits checked on the orders before they go out, broken and nearly broken first (MantaRisk 7.5; Bloomberg PORT)
- [x] PF-278 Large orders cut over days by the volume you accept (Axioma, FactSet. Uses PF-61)

### Performance and records

- [x] PF-279 Against yourself, frozen at the start, at the end or today (Capitally. PF-36 has the start)
- [x] PF-280 Attribution your way: two levels of groups, the formula and the way periods are joined (FactSet; portfolio-lab.net offers three ways to join)
- [x] PF-281 Lead over the benchmark by year, rolling, by market phase and by holding (portfolio-lab.net)
- [x] PF-282 **Top** Import anything: drop a file anywhere, columns guessed from their values, taught once and remembered for each account (Capitally v2.60; Ghostfolio issue 6003)
- [x] PF-283 Lots that keep their cost and date through moves, splits, mergers and spin-offs (Capitally v2.56)
- [x] PF-284 One list of what is wrong in the record: gaps, doubles, cash below zero, prices that do not match, each with its fix (Portfolio Performance; Ghostfolio issues)
- [x] PF-285 Income received by month and holding, on what you paid, from your own file (Snowball $79.99 to $249.99 a year; Sharesight)

### Plan

- [x] PF-286 Phases with their own portfolio: saving, waiting, spending (testfolio Life Cycle)
- [x] PF-287 **Top** Rules for spending side by side on the same futures: fixed, share of wealth, rails, ceiling and floor; how much of the wish was paid and how often it was cut (ArthaPilot Pro; testfolio; portfolio-lab.net. PF-122 has rails)
- [x] PF-288 Every real past start beside the drawn futures, with the hardest years named (testfolio; portfolio-lab.net)
- [x] PF-289 Several goals with dates and an order of importance (Portfolio Visualizer Financial Goals; ProjectionLab $129 a year)

### Watching and sharing

- [x] PF-290 **Top** All portfolios on one page, the ones that need you first and why (MantaRisk 7.5)
- [x] PF-291 Own things to watch: drift, limits, a loss worth taking, days to buy back, old prices, a view gone stale, shown when you open the app (ArthaPilot Monitors, six kinds)
- [x] PF-292 The report made your way: cards, order, words, logo, colours, saved as a template (Portfolio Visualizer Basic $30 a month; Venn Report Lab. Reuse Backtest's report)
- [x] PF-293 A link or a small card to embed that shows shares and not sums (ArthaPilot; Portanalytic Pro)
- [x] PF-294 A sheet with working formulas, and one page of plain text for an assistant of your choice (Capitally Export for AI)

### Feel

- [x] PF-295 **Top** Weights set by dragging a bar, the others giving way in proportion or locked, every figure following under the hand (not seen in the tools read)
- [ ] PF-296 Before and after drawn on every chart while a change is being tried (FactSet and Bloomberg do it in tables) **Partly** Left: both lines on charts outside the Try page, where every page now shows the trial but not the two together
- [x] PF-297 The last answer shown at once and replaced in place when the new one arrives (Capitally v3.0)
- [x] PF-298 On a phone each row is a card with its main figure, the rest on a tap (portfolio-lab.net)

### Blocked, later or dropped, and one that can be built

- [x] PF-299 Look inside funds from your own list: type or import what a fund holds, and see each company added up across all funds (Capitally v3.0 and ArthaPilot do it from fund filings. The part from filings stays blocked with PF-194)
- [ ] PF-300 Dividend calendar, income ahead and how safe a dividend is **Blocked.** The price file has no dividends (DR-1) (Simply Safe Dividends $468 a year; DivTracker $30)
- [ ] PF-301 Overlap with what large funds hold **Blocked.** No fund filings (SEI Novus)
- [ ] PF-302 Email when something watched happens, and a weekly letter **Later.** With PF-27, once prices update by themselves (portfolio-lab.net Pro)
- [ ] PF-303 Protection with options: puts, collars, covered calls **Dropped.** Decided: no options (portfolio-lab.net, MAISNER)
- [ ] PF-304 One risk score out of 100 **Dropped.** It hides the cause; each measure is shown on its own scale (Capitally, Nitrogen)
- [ ] PF-305 Social security, Roth conversions and tax returns by country **Dropped.** Planning software for one country at a time (PF-193) (ArthaPilot, ProjectionLab, Boldin)
- [ ] PF-306 Public leaderboards and shared libraries of portfolios **Dropped.** Decided: no public gallery (PF-196) (testfolio, PortfoliosLab)

## Dropped or later

- [ ] PF-190 Peer books and contagion between funds **Dropped.** Needs other funds' holdings (P19)
- [ ] PF-191 Signal decay **Dropped.** Research has it (P17)
- [ ] PF-192 Execution schedule over days **Dropped.** Without spreads and order flow it is only its own assumptions; PF-139 covers the warning (P18)
- [ ] PF-193 Tax returns by country **Dropped.** An estimate at your own rates is enough (Studio K-59)
- [ ] PF-194 Overlap inside funds **Blocked.** No fund holdings data (P3)
- [ ] PF-195 White-label reports and teams **Later.** An adviser product (P23)
- [ ] PF-196 AI chat, public gallery, signals for sale **Dropped.** Decided

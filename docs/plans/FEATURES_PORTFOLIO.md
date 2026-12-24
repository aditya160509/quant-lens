# Portfolio features

Every Portfolio feature worth having, in one list, with what is built. The research behind it, with sources and prices, is in [PORTFOLIO_RESEARCH.md](PORTFOLIO_RESEARCH.md). Last checked 2026-12-25.

- `[x]` works for the reader and was seen working in a browser. `[ ]` is not finished, with its reason:
- **Partly**: some of it works; "Left" says what does not. **Blocked**: waits on data. **Later** and **Dropped**: decided, with the reason. A backend without a screen is not done.
- This is the only Portfolio tracker. Tick items here and nowhere else.
- **Top** marks the ten that matter most.
- Old ids are in brackets: `P-` and `OD-` from Studio's list, `A1` to `G6`, `P1` to `P23` and ideas `i1` to `i8` from the [November review](../reviews/product/PORTFOLIO_V2_PRODUCT_REVIEW.md).

## Rules

- Seven pages: Overview, Performance, Risk, Stress, Construct, Backtest, Rebalance. One saved portfolio is the thread: make or import it once, and every page is about it.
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
| Portfolios and import | 0 | 0 | 15 | 3 |
| Overview | 0 | 0 | 7 | 1 |
| Performance | 0 | 0 | 11 | 1 |
| Risk | 0 | 0 | 11 | 3 |
| Stress | 0 | 0 | 8 | 0 |
| Construct | 0 | 0 | 15 | 0 |
| Backtest | 0 | 0 | 11 | 0 |
| Plan (inside Backtest) | 0 | 0 | 6 | 0 |
| Rebalance | 0 | 0 | 10 | 1 |
| Strategies in a portfolio (carried from Studio) | 0 | 0 | 11 | 0 |
| Every page | 0 | 0 | 9 | 0 |
| Engines | 0 | 0 | 10 | 0 |
| Dropped or later | 0 | 0 | 0 | 7 |
| **Total** | 0 | 0 | 124 | 16 |

## Next

1. Engines: wrong or hollow numbers (PF-180 to PF-189).
2. Module, saved portfolios and import (PF-1, PF-2, PF-4), then Overview (PF-20).
3. The rest of the top ten, page by page: Performance (PF-30, PF-31), Risk (PF-50, PF-51, PF-53), Stress (PF-70), Construct (PF-80, PF-90), Backtest (PF-100), Rebalance (PF-130).
4. Studio strategies in a portfolio, and the removal of Studio's page (PF-150 to PF-160).
5. The rest, in the order of the pages.

## Portfolios and import

- [ ] PF-1 **Top** Save any number of portfolios by name; every page follows the chosen one (OD-20a, B1; Portfolio Visualizer keeps 50 for $30 a month)
- [ ] PF-2 **Top** Import holdings by paste, CSV or Excel: tickers with shares, value or weight; columns recognised by name; a preview says what was not understood before anything is saved (C6, i7; testfolio Pro $12.50)
- [ ] PF-3 Import a broker's transaction history: buys, sells, dividends, deposits, fees; the same file twice adds nothing (P1, P22, G6; Sharesight, Portseido $8)
- [ ] PF-4 Edit holdings in a table: shares or weight, cost, target, group; add, remove, undo (B2)
- [ ] PF-5 Cash and short positions count in every number
- [ ] PF-6 A Studio strategy as a holding beside shares, with its own weight (OD-20a, P-5, P16; RealTest $389)
- [ ] PF-7 A saved portfolio as a holding of another one (P-5)
- [ ] PF-8 Ready-made portfolios to start from: 60/40, three funds, all weather, permanent, equal sectors (testfolio, PortfoliosLab)
- [ ] PF-9 Duplicate, rename, delete with undo
- [ ] PF-10 Symbol search that puts an exact and a leading match first (B5)
- [ ] PF-11 Take a portfolio out as a file and bring it back; the same file works for other tools and agents
- [ ] PF-12 Own groups for holdings (asset class, account, theme) used in breakdowns, limits and attribution (Sharesight custom groups; stands in for sectors where the sector file is missing)
- [ ] PF-13 Several accounts in one portfolio, seen together or one by one (Kubera $250 a year)
- [ ] PF-14 Own return series as a holding (Portfolio Visualizer $30, testfolio $12.50)
- [ ] PF-15 Names with short history: how much of each result rests on a stand-in, and which one (Macroplane says this on each replay)
- [ ] PF-16 Holdings in other currencies **Blocked.** No exchange rates (P-22)
- [ ] PF-17 House, private fund, bond at par: things with no price **Later.** Net-worth tracking is another product; cash covers the common case
- [ ] PF-18 Link to a broker account **Dropped.** Decided: no broker connections (P22)

## Overview

- [ ] PF-20 **Top** The first screen answers "how is it, and what should I do" without a click: value, day, gain, yearly return, worst fall and the actions that matter (D1)
- [ ] PF-21 Actions in order of what they are worth: outside its band, one holding with most of the risk, two holdings that are one bet, a limit broken, cash idle; each opens the place where it is fixed
- [ ] PF-22 What changed since the last trading day and since your last visit: value, weights, risk, limits (Vanadis splits "your edits" from "the market")
- [ ] PF-23 Holdings table: price, day, value, weight, target, drift, gain, share of risk, a year of price
- [ ] PF-24 The date of the prices stands beside every live number (B4)
- [ ] PF-25 Own limits: largest holding, group, volatility, daily loss, worst fall, beta; a broken one is shown first (Macroplane $19.99)
- [ ] PF-26 Where the money is, by holding and group (P2)
- [ ] PF-27 Email when a limit breaks or it is time to rebalance **Later.** Needs the daily price update to run by itself (P21; testfolio Pro)

## Performance

- [ ] PF-30 **Top** Return three ways, each named by the question it answers: gain in money, yearly return on your own deposits (money-weighted), return of the holdings alone (time-weighted) (r/investing, Ghostfolio; Capitally $7)
- [ ] PF-31 **Top** The same deposits on the same days in the benchmark, and the difference in money
- [ ] PF-32 Returns by period against the benchmark: 1 month to all, each year, each month (P10)
- [ ] PF-33 What each holding added over any period, summing to the total (Sharesight Standard $18)
- [ ] PF-34 Against the benchmark by group: allocation, selection and interaction, linked over time so they add up (D5, P13; Koyfin $299)
- [ ] PF-35 Skill or market: how much of the return was the market, and what a benchmark with the same risk made, tracking error and information ratio (P-21; Exent $59)
- [ ] PF-36 What your own trades added: the portfolio against itself had nothing been traded (Capitally)
- [ ] PF-37 Price, dividends, fees and tax apart (Ghostfolio issues)
- [ ] PF-38 Worst falls: when, how deep, how long, which holdings caused each (F03)
- [ ] PF-39 Rolling return, risk and beta over a window you choose
- [ ] PF-40 Return explained by factors, Fama-French and momentum, with the part left over (D5, P6) **Blocked.** The factor files are not on the build machine
- [ ] PF-41 Realised and unrealised gain by lot

## Risk

- [ ] PF-50 **Top** Share of the money beside share of the risk for each holding; a hedge shows below zero (Vanadis, MEDGE)
- [ ] PF-51 **Top** What-if: change, add or remove holdings and see volatility, loss, beta and stress before and after, before trading (TradeShock, Macroplane)
- [ ] PF-52 Volatility ahead, with the method chosen by the reader, and how right that forecast has been (P10, C5; bias statistic, Axioma)
- [ ] PF-53 **Top** Daily loss at a chosen confidence, three ways, each scored day by day against what happened: how often broken, whether in clusters, how bad beyond (P10; Kupiec, Christoffersen, Acerbi and Székely)
- [ ] PF-54 What it moves with: market, small companies, bonds, credit, gold and more, measured with funds (E4 in part; Vanadis, Macroplane)
- [ ] PF-55 Factor exposure, Fama-French (P6) **Blocked.** The factor files are not on the build machine
- [ ] PF-56 Exposure to volatility, rates and credit spreads (E4, F05) **Blocked.** The macro file is not on the build machine
- [ ] PF-57 How many separate bets it holds, by weight and by risk (P-8, P-9)
- [ ] PF-58 Correlation of the holdings, sorted so related ones sit together, with the tree (P-10, P-26, P15, F08)
- [ ] PF-59 Correlation on the market's worst days against all days, and the diversification that disappears (P-13 in part; Page and Panariello)
- [ ] PF-60 Holdings that are close to one bet (P-15 in part; ETF overlap tools)
- [ ] PF-61 Days to sell each holding at a share of its volume, and the cost of hurrying (P14, E5, F07)
- [ ] PF-62 Chance of a fall of a given size within a given time
- [ ] PF-63 Risk by market state **Later.** The hidden-state model refits for minutes and nobody asked for it (F06, G1)

## Stress

- [ ] PF-70 **Top** Past crises on today's holdings, day by day, with the part that is estimated (E1, P11, P-14)
- [ ] PF-71 Own scenario: move the market, a holding or a group, with the rest following as they usually do or standing still (E2; TradeShock)
- [ ] PF-72 What it takes to lose a given amount: the most likely set of moves, and how unusual they are (E2, P12)
- [ ] PF-73 Correlations jump to a chosen level (P-13)
- [ ] PF-74 The worst day, week, month, quarter and year this mix would have had
- [ ] PF-75 Which holding does the damage in each crisis
- [ ] PF-76 Keep own scenarios by name and run them all together
- [ ] PF-77 A hedge: which fund cuts the loss most, sized on one part of the past and shown on the rest (Macroplane)

## Construct

- [ ] PF-80 **Top** Every method on years it has not seen, after costs, against equal weight, with the chance that the best one is luck (C1, D4, i6, P-16; nobody shows this)
- [ ] PF-81 Methods: equal weight, inverse volatility, minimum variance, equal risk, hierarchical, maximum diversification, maximum Sharpe, mean-variance, minimum expected shortfall, own risk shares (P7, P-6)
- [ ] PF-82 Limits: least and most for each holding and group, turnover, borrowing, shorts, cash kept, holdings banned (P-11)
- [ ] PF-83 Which limits bind, and what each costs (C3)
- [ ] PF-84 Own views, mixed with what the market implies (Black-Litterman) (P7)
- [ ] PF-85 Frontier with the portfolio, each holding and each method on it, and how wide the uncertainty is (C2, P9, P-18)
- [ ] PF-86 Pull any method towards equal weight, with the amount shown (Tu and Zhou)
- [ ] PF-87 How each covariance estimate did on unseen data (C5)
- [ ] PF-88 How much the weights jump from one estimate to the next (F01)
- [ ] PF-89 Take the weights as targets with one click, and go to the orders
- [ ] PF-90 **Top** Best mix from a larger list, holdings or strategies, under limits for fall, correlation and number, chosen on one part of the past and shown on the rest, every mix counted (P-29; StrategyQuant Ultimate $4,900)
- [ ] PF-91 What to add: which candidate would improve this portfolio most (Build Alpha "portfolio lift" $1,497)
- [ ] PF-92 How much to bet: growth against the share of full Kelly, with costs (C4, F10)
- [ ] PF-93 Aim at a volatility, with the rest in cash (P-5 in part)
- [ ] PF-94 Own method in Python (P-6)

## Backtest

- [ ] PF-100 **Top** Any saved portfolio backtested against its benchmark and equal weight, with drift, costs and any rebalance rule (OD-20b, P4, D2, P-7, P-19)
- [ ] PF-101 Every rebalance rule side by side: never, monthly to yearly, bands of any width, bands that trade back only to the edge (testfolio Pro; Vanguard)
- [ ] PF-102 The luck of the rebalance day: every possible day, and the spread (Hoffstein)
- [ ] PF-103 Every start and end year as a map (Portfolio Charts)
- [ ] PF-104 At other costs, and the cost at which the edge is gone
- [ ] PF-105 After tax, with your own rates and lots (Studio K-59; testfolio Pro)
- [ ] PF-106 Money paid in and taken out along the way
- [ ] PF-107 Verdict: is it better than equal weight and than its benchmark, or luck; years of record needed (D1, D4, F02)
- [ ] PF-108 Weights chosen again from the past only, on a schedule, with the weights over time (P-8, P-16, P-28, D3)
- [ ] PF-109 Switch rules: hold the strongest, change method on a market rule, throttle on a fall (P-2, P-24, P-27, P8)
- [ ] PF-110 Months, falls and rolling figures (D2)

## Plan (inside Backtest)

- [ ] PF-120 Will it last: money in or out for years ahead, the chance it runs out and how big the gap is, side by side (P5, E3; Kitces, PortfolioPilot)
- [ ] PF-121 The most you can take out at a chance you accept
- [ ] PF-122 Guardrails: cut or raise what you take out when the plan drifts, and what that does to it
- [ ] PF-123 Risk that falls as the date comes near (glide path)
- [ ] PF-124 What to pay in to reach a goal
- [ ] PF-125 Own return expectations in place of the past (Portfolio Visualizer $30)

## Rebalance

- [ ] PF-130 **Top** Orders that reach the targets: whole shares, smallest trade, cash left over (testfolio, Passiv $99 a year)
- [ ] PF-131 New money in without selling, and money out with the least drift (RangefinderInvest)
- [ ] PF-132 Trade only what is outside its band, back to the target or to the edge (P-7)
- [ ] PF-133 Tax lots: highest cost, oldest, or least tax first, with the gain, the days held and an estimate at your rates
- [ ] PF-134 Losses that could be taken now, with the 30-day rule flagged
- [ ] PF-135 What the trades cost against the drift they remove, so "do nothing" can win
- [ ] PF-136 Risk before and after the orders
- [ ] PF-137 Orders as a file or copied text
- [ ] PF-138 Mark orders as done, so the holdings follow
- [ ] PF-139 Orders large against the day's volume are flagged (F07, F11)
- [ ] PF-140 Send orders to a broker **Dropped.** Decided: no real orders

## Strategies in a portfolio (carried from Studio)

- [ ] PF-150 Combine saved strategies, alone or with shares, by any method on the Construct page (P-1, P-6, P-25, G2)
- [ ] PF-151 A strategy's start date, on or off, and its own volatility target (P-5)
- [ ] PF-152 Opposite trades on one name cancel before costs, and what that saves (P-17)
- [ ] PF-153 The names held across strategies on the last day: gross, net, cash, borrowing, by sector (P-9, P-11, P-23)
- [ ] PF-154 Size each strategy can carry (P-9)
- [ ] PF-155 Without each member (P-12)
- [ ] PF-156 Warnings: two strategies that are one, or that trade against each other (P-15)
- [ ] PF-157 Send the set to Validate (P-3)
- [ ] PF-158 Run the set on paper from today, with one netted order list and profit by member (P-20)
- [ ] PF-159 Old Studio books and shared links keep opening
- [ ] PF-160 `/studio/portfolio` and its links removed (OD-20c)

## Every page

- [ ] PF-170 Every output redrawn, exported and copied, with what each column means (B3, F5, i1, i8)
- [ ] PF-171 Every number an engine uses can be changed, starts at a good value and goes back with one click (i4, F3)
- [ ] PF-172 A link that reopens the same page with the same portfolio and settings (F1, i2)
- [ ] PF-173 Two portfolios or two runs side by side (F2, i3)
- [ ] PF-174 The limits of the data stand with the result, once (B4, A5, i5)
- [ ] PF-175 One-page and full PDF (F4, P20)
- [ ] PF-176 Phone, light and dark (P-4)
- [ ] PF-177 Tries counted for each portfolio, and used in every verdict (D4, i6)
- [ ] PF-178 The page's own routes documented for agents, with the same names

## Engines

- [ ] PF-180 Long-only weights in Studio's portfolio are the unconstrained ones with negatives cut off, which is not the best long-only answer; use this module's solver (OD-20, merge map 17)
- [ ] PF-181 Attribution splits a group held on one side only into false selection and interaction
- [ ] PF-182 One stress test fails on a machine without factor files; past crises should use the holdings' own prices first
- [ ] PF-183 Stress verdict thresholds are set in code (A1)
- [ ] PF-184 The ruin probability is removed (A2)
- [ ] PF-185 Amihud's measure uses close to close, as its definition says (A3)
- [ ] PF-186 Dead helpers removed (A4)
- [ ] PF-187 Hierarchical risk parity takes the tree's linkage as a setting, Ward by default (merge map decision 5)
- [ ] PF-188 Solving fast enough to move a slider: compiled long-only solver, equal to the general one
- [ ] PF-189 Engines with no page removed: systemic risk, signal decay, execution schedule (F09, F11, F12, G3, G4, G5)

## Dropped or later

- [ ] PF-190 Peer books and contagion between funds **Dropped.** Needs other funds' holdings (P19)
- [ ] PF-191 Signal decay **Dropped.** Research has it (P17)
- [ ] PF-192 Execution schedule over days **Dropped.** Without spreads and order flow it is only its own assumptions; PF-139 covers the warning (P18)
- [ ] PF-193 Tax returns by country **Dropped.** An estimate at your own rates is enough (Studio K-59)
- [ ] PF-194 Overlap inside funds **Blocked.** No fund holdings data (P3)
- [ ] PF-195 White-label reports and teams **Later.** An adviser product (P23)
- [ ] PF-196 AI chat, public gallery, signals for sale **Dropped.** Decided

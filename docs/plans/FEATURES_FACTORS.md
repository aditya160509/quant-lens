# Factor features

Everything the Factors lab should do, hidden factors (PCA) included, with the research behind it. One file. Written 2026-12-25 from 58 searches and about 65 pages read with TinyFish and Exa. Building began the same day: Overview, Library, Factor, Test, Exposure, Risk model, Combine and Hidden factors are live at `/factors`.

- `[x]` works for the reader and was seen working in a browser. `[ ]` is not finished. **Partly**, **Blocked**, **Later** and **Dropped** say why.
- This is the only Factors tracker. It replaces the November checklist (now in `archive/`), whose open items are all carried over; old ids are in brackets: `H1` to `H41` from the PCA review, `F01` to `F14` from the Factors review.
- **Top** marks what matters most.
- What an item needs: `[built]` an engine exists in `factors_v2` or `pca_v2` and wants a screen and its fixes. `[prices]` our prices are enough. `[fund]` needs the statements file. `[files]` needs the factor files. `[free]` needs a free download. No mark: needs nothing new.

## What the research says, in twelve lines

1. **People run blind because the real thing is priced for institutions.** Barra and Axioma publish no price. A thread in June 2026 asks for exactly this: exposures, covariance and own risk for every US name at $50 to $100 a month. This is our opening.
2. **How a factor is built changes its return as much as luck does.** Nobody we read shows the range. We show it on every factor.
3. **Most published factors are nearly worthless after costs and publication:** 0.68% a month in the paper, 0.04% after costs since 2005. Every factor page leads with today's figure.
4. **The files themselves change.** The French value factor from 1926 to 2005 earned $25 or $40 depending on the year of download. We keep and print the date.
5. **The usual test for hidden factors finds too many.** 8 against 2 on two years of our own prices, 30 against 3 in a published study.
6. **Few hidden factors cost a lot.** Five in place of all lose 0.45 to 1.10 of Sharpe. Named factors, one per figure, do as well as any of the clever ones.
7. **Holdings beat regressions** for saying what a portfolio is exposed to. Regressions give a different answer for each factor file. Show both and lead with holdings.
8. **Timing factors carries the burden of proof.** Its profits are often a fixed tilt, more risk or fitting. It has to beat a mix that never changes, at the same risk, after costs.
9. **People want names, not numbers.** "Loads on value" helps; "loads on component 4" does not. Every hidden factor gets a plain name and its strongest members.
10. **Factors are used together, and tools test them alone.** Portfolio123's users ask for a test of what a factor adds to the ones they have.
11. **The buyers' real question is what to do about it:** which bet did I not mean, what removes it, what does that cost. Omega Point and Arcana are sold on that.
12. **No product we read shows whether its own risk forecast was right.** We put it on the page.

## Pages

| Page | Question | Chart that answers it | Beside it |
|---|---|---|---|
| Overview | What is working, and is it unusual? | Factors ranked over the span, against their own history | Quilt, leaders, cheapness, correlations, what it did to my portfolio |
| Library, and a page for each factor | What is this factor, and does it still work? | Growth before and after publication, gross and after costs | Range of builds, holdings today, groups, fading, what it adds |
| Test | Is my factor real? | Return by group, with the tries counted | Copy check, random factors, halves, adds to what I have |
| Exposure | What am I betting on, and did it pay? | Exposure against the benchmark, by factor | Return split, risk split, bets not meant, what takes them off |
| Risk model | How much could it move, and is that right? | Forecast against what happened | Shocks, crises, own model, budget |
| Hidden factors | What moves these that nobody named? | Strength against the fair noise line | What each one is, stretched names, what changed |
| Combine | Which mix, and should it change? | The mix against one that never changes | Timing rules, regimes, room for money, orders |

Crowding is a card on Overview, Library and Exposure, not a page.

## Who does what, so nothing is built twice

| Job | Owner | Factors does |
|---|---|---|
| Deep tests of one signal (causal, robustness, decay) | Research | Builds the factor and sends it |
| Ranking names, screens | Screener | Offers each factor as a column and a filter |
| Regimes | `services/shared/regimes.py` | Reads them |
| Optimiser, whole-share orders, hedges, plan | Portfolio | Sends the wanted exposure; reuses PF-238, PF-257, PF-258, PF-259 |
| Strategy backtest | Studio | Sends rules; each factor is a symbol there |
| Learned models | ML | Sends factors as inputs |
| Count of tries | Research | Adds to it |

## Where it stands

| Area | Items | Top | Done | Partly | Dropped, blocked or later |
|---|---|---|---|---|---|
| Fix first | 32 | 4 | 8 | 0 | 24 |
| Data | 19 | 3 | 17 | 0 | 2 |
| Overview | 15 | 3 | 14 | 0 | 1 |
| Library | 22 | 6 | 22 | 0 | 0 |
| Test | 25 | 6 | 24 | 0 | 1 |
| Exposure | 25 | 8 | 25 | 0 | 0 |
| Risk model | 17 | 6 | 17 | 0 | 0 |
| Hidden factors (PCA) | 20 | 4 | 20 | 0 | 0 |
| Combine | 12 | 2 | 12 | 0 | 0 |
| Crowding | 9 | 1 | 8 | 0 | 1 |
| Every page | 16 | 4 | 16 | 0 | 0 |
| Checks before anything is called done | 11 | 0 | 10 | 0 | 1 |
| Blocked, later or dropped | 12 | 0 | 0 | 0 | 12 |
| **Total** | 235 | 47 | 193 | 0 | 42 |

199 to build: 193 done, 6 blocked on data or permission (FA-42, 44, 63, 92, 193, 213).

## Order of work

1. The loader and its dates. The old engines stay as they are and their tests stay green.
2. **Library and Overview** on the factors that need only prices, so both can be seen working on the build machine.
3. **Exposure**, reusing Portfolio's cards. This closes PF-40 and PF-55 once the files are in place.
4. **Hidden factors**: the engine exists, so this is fixes and screens.
5. **Test**, then **Risk model**, then **Combine**.
6. Free data in this order: first-filed statements, factor sets to check against, short interest, large managers.
7. Full market file on the owner's machine: speed, names that stopped trading, then the correlation checks.

## Fix first: numbers that are wrong today

Seen in the code again on 2026-12-25: the lines on noise, average returns, the fixed 1.3, the matrix swap, the name cap, the report's distance, worth trading, break-even, win rate, angles, break days, past matches, defaults, crises, half-life and dead code. The rest come from reading the code in November. None was run with a corrected version yet. The 24 lines left open were dropped on 2026-12-25: they mend the old engines (`factors_v2`, `pca_v2`), which stay as they are because parts of Studio still run on them. The new pages do not use them.

- [x] FA-1 **Top** `[built]` The noise line for hidden factors keeps each name's own swings. The textbook line (Marchenko-Pastur) assumes calm, even noise and finds too many factors: 8 against 2 on our own 127 names over two years, 30 against 3 in [Flores 2026](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7794898). Show both, use the fair one, and count again once the market factor is out, since it hides the smaller ones (H1, H2, H3)
- [x] FA-2 **Top** `[built]` The noise line is worked out on the plain correlation matrix, not on one already shrunk (H1)
- [ ] FA-3 **Top** `[built]` Expected returns are never the plain average of the same days being optimised (`feature_10.py`, `optimization.py`): shrunk, or the reader's own, with the choice named (old F10, H16) **Dropped**: old engine, left as it is
- [ ] FA-4 **Top** `[built]` The warning that a model misses a factor fires at a fixed 1.3, which almost any set of names passes. Use the fair noise line for the names and days in use (H3) **Dropped**: old engine, left as it is
- [ ] FA-5 `[built]` The hidden-factor backtest uses the cleaned matrix it names. It swaps in the plain one today (H15) **Dropped**: old engine, left as it is
- [ ] FA-6 `[built]` The cap on one name also holds in long and short mode (H17) **Dropped**: old engine, left as it is
- [ ] FA-7 `[built]` The robust frontier mixes yearly returns with daily risk. One unit, and its true name: an ellipsoid penalty (H18) **Dropped**: old engine, left as it is
- [ ] FA-8 `[built]` One name whose fit fails no longer stops the whole residual page; the name is listed (H13) **Dropped**: old engine, left as it is
- [ ] FA-9 `[built]` The report prints the distance of each past match. It reads a wrong key and prints "None" (H22) **Dropped**: old engine, left as it is
- [x] FA-10 `[built]` "Worth trading" compares the expected gain with the cost. It only looks at the half-life today (H8)
- [ ] FA-11 `[built]` The break-even score is worked out from its definition or removed (H9) **Dropped**: old engine, left as it is
- [ ] FA-12 `[built]` Win rate counts days with a position, and trades, not every day (H11) **Dropped**: old engine, left as it is
- [x] FA-13 `[built]` The long and short residual book shows its market lean and can be made neutral (H12)
- [x] FA-14 `[built]` Angles between past and present factors use the number of factors chosen, not always 3 (H7)
- [x] FA-15 `[built]` Only the overall break test and its date are flagged, not every day past a line (H6)
- [ ] FA-16 `[built]` Trying several numbers of factors counts as tries and no longer changes the model it is given (H19) **Dropped**: old engine, left as it is
- [ ] FA-17 `[built]` Stress draws can have fat tails; the "parametric" claim goes (H20) **Dropped**: old engine, left as it is
- [ ] FA-18 `[built]` Past matches use the days before the match, not the 30 days after it as well (H21) **Dropped**: old engine, left as it is
- [ ] FA-19 `[built]` Shares of a loss are averaged over the days near the limit, not read off one day (H27) **Dropped**: old engine, left as it is
- [ ] FA-20 `[built]` Stacks of hidden factors through time are lined up from day to day, so factor 2 stays the same factor (H24, H25) **Dropped**: old engine, left as it is
- [x] FA-21 `[built]` History of residuals is fitted only on earlier days; the full-sample version is for today's picture alone (H26)
- [ ] FA-22 `[built]` The regime of a day is judged without that day's return, then average returns by regime are shown (old F04). **Check**: compare with one day's lag first **Dropped**: old engine, left as it is
- [ ] FA-23 `[built]` Error bars that allow for overlap are checked against a known case (H31). **Check** **Dropped**: old engine, left as it is
- [x] FA-24 `[built]` Confidence bands on decay allow for overlapping holding periods; at 63 and 126 days they are too narrow
- [ ] FA-25 `[built]` Half-life is labelled "days until the signal is half as strong as on day 1". The formulas are right for that; the November review called them wrong by mistake **Dropped**: old engine, left as it is
- [ ] FA-26 `[built]` Each default the engine fills in (equal exposure, shocks of 2 standard deviations, impact of 0.1) is shown with the answer (old F11, F09) **Dropped**: old engine, left as it is
- [ ] FA-27 `[built]` Names say what is done: "Share of risk" for marginal risk, "Average breaks (BIC)" for Bai-Perron, "Steady by rule" for statistically robust, "Concentration and liquidity" for the crowding monitor until real crowding data is in (H4, H5, H10, H23, H28, H29, H30, H32, old F06, F14) **Dropped**: old engine, left as it is
- [ ] FA-28 `[built]` The valuation alert says "70th percentile", or waits for a real extreme (old F01) **Dropped**: old engine, left as it is
- [ ] FA-29 `[built]` One calendar of crises for every lab. There are three with different dates (H33) **Dropped**: old engine, left as it is
- [ ] FA-30 `[built]` Dead code, duplicate outputs, unread settings and the empty hedge table go, after a graph and import check (H34 to H41, old F07, F09, F11) **Dropped**: old engine, left as it is
- [ ] FA-31 `[built]` The hourly file is read from `backend/data`, never from the paper package. `research_exports/` stays untouched **Dropped**: old engine, left as it is
- [ ] FA-32 `[built]` How many days and names were dropped for missing prices is shown with every answer that dropped any **Dropped**: old engine, left as it is

## Data

What each factor can honestly be built from. The build machine has prices for 127 names only; the owner's machine has about 4,158 names from 1996, statements for 2021 to 2025, and the French, AQR and macro files.

- [x] FA-33 **Top** `[files]` One loader for factor returns: French, AQR, our own. Dates, units, risk-free rate and missing days checked on load, with a plain message when a file is absent
- [x] FA-34 **Top** `[free]` The day a factor file was downloaded is kept and printed, and older downloads are kept too. A dollar in the French value factor from 1926 to 2005 is $25 in the 2005 file and $40 in the 2022 file ([Akey, Robertson, Simutin](https://revfin.org/noisy-factors-the-retroactive-impact-of-methodological-changes-on-the-fama-french-factors))
- [x] FA-35 `[free]` What changed between two downloads: which factor, which years, by how much
- [x] FA-36 **Top** `[free]` Statements as they were first filed, from the SEC's company facts: filing date, first value, later value, restated or not. Takes value, quality and investment factors from five years of history to about fifteen, and removes the fixed 90-day guess
- [x] FA-37 `[free]` Order of tags for each statement line, since companies change tags; signs, sizes and duplicates checked, with the rows that failed listed
- [x] FA-38 `[free]` Global Factor Data (Jensen, Kelly, Pedersen): 153 factors in 13 themes and 93 countries, daily and monthly, to compare ours with. All 71 countries of the publisher's file by month, and the US by day from 1926
- [x] FA-39 `[free]` Open Source Asset Pricing: 212 signals and their portfolios, October 2026 release, CC BY 4.0
- [x] FA-40 `[free]` q-factors (Hou, Xue, Zhang) and their fifth factor
- [x] FA-41 `[free]` AQR: value with current prices (HML Devil), quality minus junk, betting against beta
- [ ] FA-42 `[free]` India: IIM Ahmedabad (market, size, value, momentum, daily from 1993, three releases a year) and Invespar (43 sets, monthly). **Blocked**: IIM Ahmedabad is in. Invespar asks programs to stay away, so its files are read once saved by hand
- [x] FA-43 `[free]` Short interest by name, twice a month, from FINRA, dated by when it was published and not by when it settled
- [ ] FA-44 `[free]` Large managers' holdings each quarter from the SEC's 13F sets, dated by filing. **Blocked**: the reader is built and tested on files in the SEC's layout; the SEC answers programs only when they name a contact, so set SEC_CONTACT to your own address and run `factor_files.py managers`
- [x] FA-45 `[free]` Rates, credit spreads, dollar, oil, gold, inflation and growth from FRED, dated by release where the release date is known. The day each inflation, output and unemployment figure came out is from the St. Louis Fed's archive; six weeks after the month where it does not reach
- [x] FA-46 `[fund]` Shares and market value on each past date, so size and value weights are not today's
- [x] FA-47 `[prices]` Names that stopped trading are kept to their last day. Until the file has them, every result says how many names it is missing in kind: today none has left
- [x] FA-48 `[prices]` Guard against bad prints: a move of more than 8 times next to its neighbour, a price that has not changed for 15 days, a factor that moves more than 10% in a day with the names that did it (Factor Watch's rules)
- [x] FA-49 `[prices]` Which names count: size, price and dollar volume floors, countries, sectors, any saved universe from the Screener, or a list (all, a list, one kept in the Screener; price, worth and dollars traded as they were then; one sector on the pages that build. Every share here is listed in the US)
- [x] FA-50 `[built]` Upload: a factor's returns, or a score by name and date, in CSV or Excel, with columns recognised and problems listed row by row
- [x] FA-51 `[files]` Rights: the French library states no licence and names CRSP, so its numbers are read from the reader's own download and not shipped with the product

## Overview: what factors are doing now

Question: which factors are working, and is that unusual? Chart that answers it: every factor's return over the chosen span, ranked, against its own history.

- [x] FA-52 **Top** `[prices]` Every factor ranked over a day, week, month, quarter, year to date, year or own dates (Bloomberg FTW, Piper Sandler, Factor Watch)
- [x] FA-53 **Top** `[prices]` How unusual the move is: its place among all such moves in its history ("second worst week since 2010"), with the standard score beside it. The place leads, since returns have fat tails and a score of -5 misleads
- [x] FA-54 **Top** `[prices]` Quilt of months or years, best to worst, one colour per factor, any factor followed across it (Invesco, S&P, Finominal's Factor Olympics)
- [x] FA-55 `[prices]` Leaders and laggards now: who leads, for how many days, who led before
- [x] FA-56 `[prices]` Long side, short side or the difference; against the market or in full
- [x] FA-57 `[prices]` Swings of each factor now against its own past: 5, 20, 60 and 252 days, with the range each length has had
- [x] FA-58 `[prices]` Correlation between factors now, a year ago, and the pairs that changed most
- [x] FA-59 `[fund]` How cheap each factor is: value of its long side against its short side, against its own history, inside sectors as well as across them (JP Morgan, AQR, Research Affiliates)
- [x] FA-60 `[prices]` How far apart the best and worst names are: the room a factor has to work with (JP Morgan)
- [x] FA-61 `[prices]` Breadth: share of a factor's names that are taking part
- [x] FA-62 `[files]` Month of the year: average, middle and hit rate for each factor since 1927 or 1963, with the current month marked and the number of years shown
- [ ] FA-63 `[prices]` The same page for one sector, one size group or one country. **Blocked**: one sector, size group or India's published factors work; no names of other countries are here
- [x] FA-64 `[prices]` What changed since last visit: new extremes, a new leader, a factor that crossed a line the reader set
- [x] FA-65 `[prices]` One factor or a few pinned to the top
- [x] FA-66 `[prices]` Notes on the reader's own portfolio: "momentum fell 4% this week; you hold 0.6 of it"

## Library: every factor on its own page

Question: what is this factor, does it work, and does it still? Chart: growth of the factor before and after it was published, gross and after costs.

- [x] FA-67 **Top** `[prices]` A catalogue with search: name, plain meaning, exact formula, theme, paper and year, what data it needs, whether it can be built here, and its record. The list to build is at the end of this file
- [x] FA-68 **Top** `[prices]` Factor page: growth, yearly return, swings, Sharpe with its error, worst fall, longest wait, best and worst years, by decade
- [x] FA-69 **Top** `[prices]` Before and after: the paper's own years, after them, after publication, and since 2005, side by side. The average factor earned 0.68% a month in its paper's years, 0.44% after costs, 0.09% after publication and 0.04% after 2005 ([Chen and Velikov](https://ideas.repec.org/a/cup/jfinqa/v58y2023i3p968-1004_2.html))
- [x] FA-70 **Top** `[prices]` After costs, at the reader's cost and at three published ones: half the measured spread, the 0.10% a large manager really paid, and one that grows with size (Frazzini, Israel, Moskowitz)
- [x] FA-71 **Top** `[prices]` The range of answers: the same factor built every reasonable way (groups, weights, small names in or out, sector neutral or not, how often), as a cloud with the reader's choice marked. The way a factor is built moves its return as much as chance does: 0.16% a month ([Walter, Weber, Weiss](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4164117)); across 23,040 ways, the best against the worst is 3.5% a year ([Scheuch and Voigt](https://arxiv.org/abs/2612.01559))
- [x] FA-72 `[prices]` Which choice matters most for this factor, in points a year
- [x] FA-73 **Top** `[prices]` What is in it today: long and short names with weight, score, days in the book, and the names that came and went at each change
- [x] FA-74 `[prices]` Return by group, five or ten, with the number of names in each, a test that they rise in order, and the whole spread inside each group
- [x] FA-75 `[prices]` Long side and short side apart. Most of a factor's use to a long-only reader is in one of them ([Blitz, Baltussen, van Vliet](https://www.tandfonline.com/doi/abs/10.1080/0015198X.2020.1779560))
- [x] FA-76 `[prices]` In large, middle and small names; in each sector; in rising and falling markets
- [x] FA-77 `[prices]` How fast it fades: return and rank agreement (IC) at 1 day to 1 year, with bands that allow for overlap, and the day it is half as strong
- [x] FA-78 `[prices]` Trading it: share replaced each time, cost a year, the cost at which it earns nothing, and how much money it can hold
- [x] FA-79 `[prices]` Trading it less: a wider band to leave than to enter, fewer changes, part of the way each time, with what each saves and loses
- [x] FA-80 `[files]` What it adds to the others: return left after the factors the reader names, and whether the best mix improves (spanning regression, GRS, squared Sharpe)
- [x] FA-81 `[files]` Ours against the published one: correlation, average and swing, for the same months. Below 0.9 it is marked and the reason sought
- [x] FA-82 `[prices]` Funds that follow it, with how closely, and what they cost where known. Costs are what Yahoo says today
- [x] FA-83 `[free]` In 93 countries, from Global Factor Data (the file has 71)
- [x] FA-84 `[prices]` The pure version, with every other factor taken out, beside the plain one (Bloomberg pure factors, Fama and MacBeth slopes)
- [x] FA-85 `[prices]` Its story: what is said to cause it, the case against, and what would show it is gone
- [x] FA-86 `[prices]` Compare up to six factors on every measure above
- [x] FA-87 `[prices]` Themes: 13 groups, the average of each, and a map of which factors move together
- [x] FA-88 `[prices]` Any factor used as a symbol in Studio's chart, as a benchmark, or as a driver in Portfolio, by name

## Test: build and judge your own

Question: is my factor real? Chart: return by group with the count of tries beside it. Research keeps the deep signal tests; this page builds the factor and sends it there.

- [x] FA-89 **Top** `[built]` Three ways in: pick from the library and change it, write a formula in Studio's language, or upload scores
- [x] FA-90 **Top** `[prices]` Each step of the build in the open, in order: names, raw value, missing values, trimming, scaling, sector and size taken out, groups, weights, change days, delay, costs. Each has a default with a reason and can be changed
- [x] FA-91 `[prices]` Trim: none, by share, by standard deviations, by middle distance (MAD, the usual one in Chinese tools)
- [ ] FA-92 `[prices]` Scale: rank, standard score, within sector, within country. **Blocked**: ranks and scores inside a sector work; only one country's names are here
- [x] FA-93 `[prices]` Take out: market, sector, industry, size, beta, any factors, by regression or by group averages. An industry with fewer than five names goes with the rest of its sector
- [x] FA-94 `[prices]` Missing: leave out, middle of its sector, last known for so many days; how many were filled is shown
- [x] FA-95 `[prices]` Weights: equal, by value, by value with a cap, by rank, by score, with no single name above a limit
- [x] FA-96 `[prices]` Breakpoints: all names, large names only, or NYSE names. Small names set most of the groups otherwise. Listings are today's, from Nasdaq's symbol list
- [x] FA-97 `[prices]` Change daily, weekly, monthly, quarterly; or spread over overlapping books so that the day chosen does not decide the answer. The luck of the day is shown
- [x] FA-98 `[prices]` Trade at the next close or the one after. The same close is never offered
- [x] FA-99 **Top** `[prices]` Combine several: by average rank, by standard score, by IC, by what each adds, or one after the other. Every weight can be typed
- [x] FA-100 **Top** `[prices]` Does it add to what I have? The reader's list of factors with and without the new one, since factors are used together and the bar chart of one alone does not show it (Portfolio123 users have asked for this since 2025)
- [x] FA-101 **Top** `[prices]` Verdict in one line with the reasons: works, too weak to tell, a copy of a known one, or gone after costs
- [x] FA-102 **Top** `[prices]` Tries counted. Each change of a setting is one, and the bar for "real" rises with them (deflated Sharpe, the ledger in Research)
- [x] FA-103 `[prices]` Copy check: the closest known factors and how close. Above 0.7 it is called a copy (WorldQuant BRAIN's line)
- [x] FA-104 `[prices]` First half against second half, by year, and rolling
- [x] FA-105 `[prices]` Against 1,000 random factors with the same trading, not against zero
- [x] FA-106 `[prices]` Two-way groups: this factor inside size, value, sector or any other, as a 5 by 5 map
- [x] FA-107 `[prices]` Many at once: a list of factors run together, ranked, with the reasons each was kept or dropped, and never two that say the same (Portfolio123 FactorMiner: at most 10, IC over 0.01, correlation under 0.5)
- [x] FA-108 `[prices]` Rank agreement weighted to the ends, plain rank, and plain correlation
- [x] FA-109 `[prices]` Smooth the score over days to trade less, with what it costs in strength (BRAIN's decay)
- [x] FA-110 `[prices]` Which names made the return, and the result without the best five
- [x] FA-111 `[prices]` Send to Research for the full tests, to the Screener as a column or filter, to Studio as a rule, to Portfolio as a view
- [x] FA-112 `[prices]` Save, name, copy, share by link; each version kept, with what changed
- [x] FA-113 `[prices]` Follow it from today: a frozen factor is scored on days that had not happened yet, and cannot be edited after

## Exposure: what a portfolio, fund or share really holds

Question: which factors am I betting on, and did they pay? Chart: exposure against the benchmark, factor by factor, sorted by the difference.

- [x] FA-114 **Top** `[prices]` Pick a saved portfolio, a fund, a share, a strategy from Studio, or paste a list
- [x] FA-115 **Top** `[fund]` From what is held: the weighted score of the holdings on each factor against the benchmark's, on a scale of 1 to 100 or in standard deviations, sorted by the difference (Style Skyline; Piper Sandler; Bloomberg DRIV)
- [x] FA-116 **Top** `[files]` From returns: a regression on the chosen factors, each with its error range, overlap-safe errors, and how much is explained
- [x] FA-117 **Top** Both side by side, and why they differ. On one test portfolio the two disagreed, and three factor sets gave three answers with 61%, 80% and 91% explained ([Finominal](https://wps.factorresearch.com/research-the-complexity-of-factor-exposure-analysis)). What is held leads when it is known
- [x] FA-118 `[files]` Any model: market only, 3, 4, 5 or 6 factors, q, AQR, our own, macro, or a list the reader picks
- [x] FA-119 `[files]` Let the data pick which factors matter (Lasso, as Venn does), with the ones left out listed
- [x] FA-120 `[files]` Factors set to the same swings, so that sizes can be compared. Momentum's lower number is partly its higher swing ([AQR](https://www.aqr.com/-/media/AQR/Documents/Insights/White-Papers/JAI_Summer_2017_AQR.PDF))
- [x] FA-121 `[files]` A note when value uses old prices: it carries about a fifth of momentum and hides the real one. One click to the version with current prices
- [x] FA-122 `[files]` A long-only portfolio measured with long-only factors, so its alpha is not marked down for shorts it cannot have
- [x] FA-123 `[files]` Through time: rolling exposure with bands, 36 months at least by default, and the dates it changed
- [x] FA-124 **Top** `[files]` What each factor earned or cost: return split into market, each factor, sector and the part left, adding up exactly to the total on every span
- [x] FA-125 `[files]` The part left, with its error. "Skill" is said only when it clears it, and how many more years would settle it
- [x] FA-126 **Top** `[prices]` Share of the risk from each factor and from single names, beside share of the money
- [x] FA-127 `[prices]` Drill down: which holdings give each exposure, and what each holding adds and takes away
- [x] FA-128 `[prices]` Exposure within each sector: where the lean comes from
- [x] FA-129 **Top** `[prices]` Bets meant and not meant: the reader marks the ones wanted, the rest are listed by the risk they carry
- [x] FA-130 **Top** `[prices]` Take a bet off: the fewest funds or names that remove it, what is left over, its cost and its record on days not seen. Built on Portfolio's hedge (PF-258)
- [x] FA-131 `[prices]` Why exposure moved: prices, trades, or the names' own scores changing (Style Analytics DeltaZoom)
- [x] FA-132 `[prices]` Funds like this one, by exposure, and cheaper ones with the same (Similyzer, Portfolio Visualizer factor match). "Only cheaper" shows those that cost less than what you hold
- [x] FA-133 `[fund]` One share: its place on every factor among all names and its own sector, now and over time, with the figure behind each
- [x] FA-134 `[free]` To rates, inflation, oil, the dollar and credit: which matter, how sure, and in which years
- [x] FA-135 `[prices]` To liquidity: how the holdings move when trading dries up (old F11, once its errors are checked)
- [x] FA-136 `[prices]` To themes made from the reader's own baskets, each with its dates and reasons
- [x] FA-137 `[prices]` Several portfolios side by side, and added together
- [x] FA-138 `[prices]` Goal: reach a wanted exposure with the smallest change to what is held

## Risk model

Question: how much could it move, and is the forecast any good? Chart: forecast against what happened. This is our own model, not a replacement for Barra or Axioma, and the page says so.

- [x] FA-139 **Top** `[prices]` Factor returns each day from all names at once: market, sectors and styles together, weighted by the root of size, with sectors adding to nothing against the market (Barra, Axioma, Toraniko, OpenFactor)
- [x] FA-140 **Top** `[prices]` Version one from prices alone: market, sector, beta, momentum, short and long reversal, own volatility, downside, liquidity, seasonality. Statements add size, value, yield, growth, quality, leverage, investment when present (15 styles; yield is what holding returned beyond the price)
- [x] FA-141 **Top** `[prices]` Covariance of factors: recent days count more, swings faster than links, allowance for returns that spill into the next day
- [x] FA-142 **Top** `[prices]` Risk of each name alone, pulled towards names like it when its history is short
- [x] FA-143 **Top** `[prices]` Is it right? For real, random and optimised portfolios: how often the move was larger than forecast, against how often it should be (bias near 1, Q-like loss), by year and in crises. No product we read shows this to its users
- [x] FA-144 `[prices]` Adjust when all swings rise or fall together, and for mixes built by an optimiser, whose risk is always guessed too low (Barra's two corrections)
- [x] FA-145 `[prices]` Short and long horizon, side by side, with the gap as a warning
- [x] FA-146 `[prices]` Our model against others on the same portfolios: plain, shrunk (two kinds), hidden factors, factor model with shrinkage. The winner on unseen days is the default ([De Nard, Ledoit, Wolf](https://academic.oup.com/jfec/article-abstract/19/2/236/5285483) find factors with shrinkage and changing swings best). The best on unseen days is ours and the shrunk one half each, ahead by 0.012 with an error of 0.046: a tie, so ours stays the default and the page says so. Portfolio offers both, since the half and half one makes calmer mixes
- [x] FA-147 `[prices]` How much each factor explains, by year, and which have stopped explaining
- [x] FA-148 `[prices]` What the model misses: leftover returns that still move together, and the group of names doing it. Feeds Hidden factors
- [x] FA-149 `[prices]` Make your own: choose factors, weights, half-lives, universe; compare with ours; use it in Portfolio. Use the model, In Portfolio sends it; Portfolio then has it under Covariance, at every rebalance date
- [x] FA-150 **Top** `[built]` What if a factor falls: shock one or several, others follow by their links or stay; loss by holding
- [x] FA-151 `[built]` Past days and crises replayed on today's exposures, each marked with how much was measured and how much estimated
- [x] FA-152 `[built]` Work backwards: the likeliest factor move that loses a given amount
- [x] FA-153 `[built]` Closest past days to today, and what followed, with the count
- [x] FA-154 `[prices]` A budget for each factor: how much risk it may take, how much it takes, a mark when it passes
- [x] FA-155 `[prices]` Exposure, covariance and own-risk tables as files, with the date and version

## Hidden factors (PCA)

Question: what moves these names that nobody named? Chart: strength of each hidden factor against the fair noise line. Any set of names; the reader's portfolio by default.

- [x] FA-156 **Top** `[built]` Strength of each factor with both noise lines, the count each rule gives (fair line, textbook line, Bai and Ng, Ahn and Horenstein, Onatski), and the one used
- [x] FA-157 **Top** `[built]` What each one is: its strongest names on both sides, the sector or known factor it follows most and how closely, and a plain name offered ("Technology against utilities"). "Component 4" means nothing to people, as users say
- [x] FA-158 **Top** `[built]` Price of using few: what is lost at 3, 5, 10 or 17 factors on unseen days. Five instead of all costs 0.45 to 1.10 of Sharpe, and past data choose 17 or more ([Schreindorfer 2026](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7697602)). So the count is never set to 5 without a word
- [x] FA-159 `[built]` Map of names on any two factors, coloured by sector, sized by how well they are described
- [x] FA-160 `[built]` Loadings as a grid sorted by sector, with signs held steady from run to run
- [x] FA-161 `[built]` Which hold up: the share of resampled histories in which each factor comes back. Beyond the market and one or two more, few do
- [x] FA-162 `[built]` Factors matched from one date to another, so a line through time is one factor
- [x] FA-163 `[built]` Turned to be easier to read (varimax, promax), marked as a different picture of the same thing
- [x] FA-164 `[built]` Estimate from: plain, shrunk, robust, recent days first; correlation or covariance; daily, weekly, hourly where held. Hourly closes reach back two years, for 1,485 names
- [x] FA-165 `[prices]` By sector first, then across sectors, so a small sector's own factor is not lost (hierarchical PCA)
- [x] FA-166 `[prices]` Two kinds that also look at average return: risk-premium PCA, and loadings tied to company figures (IPCA, MIT licence). Kept only if better than plain slopes on unseen days
- [x] FA-167 `[built]` How much one factor rules the market now, against its past. Shown as a description: the tests we read do not show that it calls falls
- [x] FA-168 `[built]` Did the structure change: angle to the past, break date, before and after
- [x] FA-169 **Top** `[built]` What is left of each name after the factors, and which are stretched: distance, days to come half way back, how sure, and expected gain after costs
- [x] FA-170 `[built]` One stretched name: its residual with entry, exit and stop lines, every past trade, and the news-free case that it is simply right to have moved
- [x] FA-171 `[built]` All of them traded together, on days not seen, after costs, market-neutral, with the count of tries, by year. The well-known version had a Sharpe of 1.44 after costs from 1997 to 2007, most of it before 2003 ([Avellaneda and Lee](https://math.nyu.edu/inmemoriam/avellaneda/AvellanedaLeeStatArb20090616.pdf)); the page starts from that
- [x] FA-172 `[built]` Leftover links: pairs and groups that still move together, and when they began
- [x] FA-173 `[built]` Any hidden factor used like a named one: in Exposure, Risk model, Studio and Portfolio
- [x] FA-174 `[built]` Hidden against named: how much of each hidden factor the known ones explain, and the reverse
- [x] FA-175 `[prices]` Not only shares: funds, rates, currencies, commodities and crypto, each scaled to its own swings, with raw futures marked as such, and pairs not held (USDTRY, USDCNH) listed as missing

## Combine: put factors together, and decide when

Question: which mix, and should it change? Chart: the reader's mix against an equal mix that never changes, after costs, on days not seen.

- [x] FA-176 **Top** `[built]` A mix of factors with fixed weights first: equal, equal risk, least risk, or typed. Everything else has to beat it
- [x] FA-177 **Top** `[built]` Each way of timing against that fixed mix: momentum of factors, cheapness, swings, season, economy, all together. Same risk, after costs, with trading a day late, and the chance the lead is luck. The newest review says timing profits are often a fixed tilt, more risk or fitting ([Blitz and Fabozzi 2026](https://pm-research.com/content/iijpormgmt/early/2026/10/28/jpm2026083)), so it is off by default
- [x] FA-178 `[built]` Scaling by swings, with and without the leverage it needs
- [x] FA-179 `[built]` Regimes: the chance of each state from past days only, returns of each factor in each, the number of separate spells, and how late it calls the turn. One regime engine, from Volatility
- [x] FA-180 `[free]` Around events: a factor 6 months before and after rate peaks, recessions or dates the reader enters, each past case, the average, and now laid over it (Piper Sandler)
- [x] FA-181 `[free]` Growth and inflation: how each factor did in each corner, with error ranges and the number of spells
- [x] FA-182 `[prices]` From factors to holdings: a list of names with the wanted exposure, limits on names, sectors, trading and money, whole shares. Portfolio's engine builds it
- [x] FA-183 `[prices]` Long only, 130/30, or neutral, with borrowing cost and what the limit to long-only loses
- [x] FA-184 `[prices]` Mix the scores and then pick, or pick for each and then mix: both, and which won
- [x] FA-185 `[prices]` Money it can hold: return after impact as the amount grows, the most it can take, days to get out
- [x] FA-186 `[prices]` Orders to move from now to the target, as a sheet
- [x] FA-187 `[prices]` Send to Portfolio as targets, or to Studio as a strategy

## Crowding

Question: is everyone in it? Built as MSCI builds it, in five parts, each shown alone and only when its data is here.

- [x] FA-188 `[fund]` How dear the long side has become against the short
- [x] FA-189 `[free]` Shorts: how much more the short side is shorted than the long side (FINRA)
- [x] FA-190 `[prices]` How closely each side moves together once the market, size and beta are out
- [x] FA-191 `[prices]` Swings of the factor against the market's
- [x] FA-192 `[prices]` Return over the past three years
- [ ] FA-193 `[free]` Large managers: how many hold each side, and how fast that changes. Known 45 days late, and said so. **Blocked**: the card is built and appears once those reports are here (FA-44)
- [x] FA-194 **Top** `[prices]` One score from the parts that are here, naming those that are not. Never called crowding when only price parts are in it
- [x] FA-195 `[prices]` Did high scores come before falls? Shown on our own data, by factor, with the count of cases. In MSCI's own test, 2007 to 2017, a fall of 5% or more followed within a year 23% of the time above a score of 1 and 3% of the time at low scores
- [x] FA-196 `[prices]` The reader's holdings that sit in crowded factors, and days to sell if others sell too

## Every page

What makes it feel like one instrument. Built from the parts Portfolio and Studio already have.

- [x] FA-197 **Top** One factor, one universe and one set of dates carried from page to page
- [x] FA-198 **Top** Each chart: other forms, own colours and lines, own settings kept, before and after, copy, image, CSV, full screen, as in Portfolio
- [x] FA-199 **Top** At most three controls on a card; the rest in its settings, the same design rules as Studio
- [x] FA-200 **Top** Where a number comes from: formula, dates, names counted, file and its date, in one click
- [x] FA-201 Own pages with any card, words, logo, print and link (Portfolio's)
- [x] FA-202 Kept views: factors, dates, universe, columns and grouping under a name, with a key
- [x] FA-203 Any figure searched from the search box: factor, share, page, action
- [x] FA-204 Two runs side by side with what differs marked
- [x] FA-205 Alerts the reader sets: a factor's move, a crossing, an exposure past a limit, a score that decayed; each scored later on whether it was right
- [x] FA-206 A short report: what moved, what it did to me, what is unusual; as a page, PDF or text for an assistant
- [x] FA-207 Phone: every page readable at 390 px, tables as rows that open
- [x] FA-208 Keys for the main actions, light and dark, readable without colour
- [x] FA-209 The same numbers through our tools for assistants (MCP), read only
- [x] FA-210 Each page answers in under a second for a portfolio, under three for all names; work over that runs apart with progress. Slopes, groups and eigenvalues compiled, following SPEED.md, with equal numbers proved (measured in SPEED.md: 0.05 s when opened again; a first opening on 1,500 names is 2 to 9 s, as a job with progress, no single card over 4 s)
- [x] FA-211 Empty, loading, failed and out-of-date states for every card, each with what to do
- [x] FA-212 Defaults set once by the reader for every page: costs, universe, benchmark, model

## Checks before anything is called done

Each line is a test in the suite.

- [ ] FA-213 Our size, value and momentum against French's, and against Global Factor Data's: 0.95 or more by month on the full files. A careful rebuild elsewhere reached 0.96. **Blocked**: built the way French builds them, since 2010: size 0.90, value 0.88, momentum 0.91, with edges set by names on the New York Stock Exchange. Our own way momentum is 0.93, and book value 0.91 with Global Factor Data. Only the 1,500 names that still trade are here, so 0.95 waits for the full files
- [x] FA-214 Our factors against the funds that follow them, by day (daily, market taken out: size 0.94 with IWM, low beta 0.74 with USMV, value 0.73 with VYM, momentum 0.68 with MTUM; funds only buy, so they follow half way)
- [x] FA-215 Slopes, errors and tests against statsmodels and linearmodels on the same data (`test_factor_lab.py`: statsmodels for figures, exposures and a day of the risk model, linearmodels for monthly slopes)
- [x] FA-216 IC, groups and turnover against alphalens (alphalens-reloaded 0.5.1, momentum over 311 months: IC equal to 1e-16 each month, average group returns within 0.00003, turnover within 0.0006)
- [x] FA-217 Return split and risk split add up to the total to the last digit (`test_exposure_adds_up_every_way`, `test_risk_page_adds_up`)
- [x] FA-218 A hidden factor planted in made-up data is found, and none is found in noise, at the stated rate (two planted, two found in 100 of 100; noise called a factor in 4.5% of 400 tries where 5% is stated. It was 11.5% before the line was corrected)
- [x] FA-219 Bias of the risk model within its expected band on random portfolios (random mixes of our shares: 1.12 on average, inside the band of 0.86 to 1.14). The mix built for the least risk is outside it, at 1.28
- [x] FA-220 Cutting the data at a date changes nothing before it, for every factor, model and timing rule (as of June 2020 on the real files: every factor, exposure, factor return and covariance equal to the last bit. It found companies counted before they were listed, now fixed)
- [x] FA-221 A factor made of random numbers is called random 95 times in 100 (94 in 100 over 200 tries)
- [x] FA-222 A copy of momentum under another name is called a copy (momentum written as a formula: 1.00 with ours, 0.94 with Global Factor Data's)
- [x] FA-223 Each page used in a browser at 1440 and 390 px, light and dark (all eight pages; no error in the console and nothing scrolling sideways)

## Blocked, later or dropped

- [ ] FA-224 Consensus estimates and revisions **Blocked.** No estimates data, and past revisions cannot be bought cheaply; a daily record would have to start now (Factor Watch keeps one)
- [ ] FA-225 Borrowing cost and shares available to short **Blocked.** Paid data. FINRA's shares short stand in
- [ ] FA-226 Options, news and sentiment factors **Blocked.** Paid data
- [ ] FA-227 Factor models for other countries at the level of names **Later.** After the US one passes its checks. India first: 335 price files and 431 companies are on the owner's disk
- [ ] FA-228 Intraday factor moves **Later.** Needs live prices
- [ ] FA-229 Bond, currency and commodity factors built from holdings **Later.** Returns only for now
- [ ] FA-230 An assistant that invents factors **Later.** Decided: AI later. The evidence is that they overfit, so when it comes it uses the same count of tries
- [ ] FA-231 Nets that learn factors (autoencoders) **Dropped.** No gain over plain slopes in the benchmark above, and nobody can read them
- [ ] FA-232 A public library of readers' factors **Dropped.** Decided: no public gallery
- [ ] FA-233 Sending hedges to a broker **Dropped.** Decided: no brokers
- [ ] FA-234 One factor score out of 100 for a portfolio **Dropped.** It hides which bet is which
- [ ] FA-235 Climate and sustainability factors **Dropped.** No data and no request

## The factors to build

Definitions are the usual ones; each is checked against its published series before it is ticked. JKP themes are used so that ours line up with theirs.

| Theme | Factors | Needs |
|---|---|---|
| Momentum | 12 months skipping one; 6 months; 9 months; industry; leftover return after the market; 52-week high; steadiness of the path; factor momentum | prices |
| Reversal | 1 month; 1 week; 1 month within industry; 3 to 5 years | prices |
| Low risk | beta; beta with shrinkage; own volatility; total volatility; downside beta; worst day; best day (lottery); skew; range | prices |
| Liquidity | dollar volume; Amihud; days without trading; spread from high and low; share of shares traded | prices, shares |
| Seasonality | same month in past years; day of the week; turn of the month | prices |
| Overnight and intraday | return from close to open; from open to close; the gap between them | prices |
| Size | market value; middle size | shares |
| Value | book to price; earnings; sales; cash flow; free cash flow; enterprise value to operating profit; payout; with current prices; with intangibles added; average of all | statements |
| Profitability | gross profit to assets; operating profit to book; return on equity; return on assets; cash return; margin | statements |
| Quality | accruals; steadiness of earnings; net operating assets; Piotroski; safety; average of all | statements |
| Growth and investment | growth of assets, capital spending, shares, sales, earnings | statements |
| Debt | leverage; change in debt; interest cover; Altman; distance to default | statements |
| Payout and issues | dividend yield; buybacks; new shares | dividends, shares |
| Short side and holders | shares short; days to cover; change in both; number of large holders and change | FINRA, 13F |
| Macro | sensitivity to rates, credit, inflation, dollar, oil, volatility | FRED |
| Published sets | French 3, 5, momentum, reversals; AQR value, quality, betting against beta; q5; Global Factor Data's 153; Open Source Asset Pricing's 212 | files |

## What people pay for

**O** is the vendor's own page, **T** somebody else's. Prices in US dollars, read 2026-12-25.

| Product | Price | What the money buys for factors | Read |
|---|---|---|---|
| MSCI Barra, FactorLab, crowding model | Not published | 197 descriptors in 12 groups on 77,000 shares; risk models with crowding and machine-learned factors; crowding in five parts | O [FactorLab](https://www.msci.com/data-and-analytics/factor-investing/factorlab), [crowding](http://info.msci.com/MSCI-Integrated-Factor-Crowding-Model) |
| Axioma (SimCorp) | Not published | Company-figure, statistical and macro models at three horizons; build your own model; 37 research factors since February 2026; a factor for what the straight-line model misses | O [library](https://simcorp.com/about-us/news/2026/Introducing-the-Axioma-Factor-Library-Suite), [model](https://simcorp.com/about-us/news/2025/simcorp-launches-improved-axioma-worldwide-equity-factor-risk-model) |
| Bloomberg (FTW, DRIV, PORT, EQBT) | Terminal | Factors ranked by return, Sharpe and IC, plain and pure, live in the day; a fund's strongest traits and whether each has paid; optimiser and attribution | O [1](https://bloomberg.com/professional/insights/trading/create-a-smart-beta-strategy-with-your-own-factors), [2](https://bloomberg.com/professional/insights/trading/here-are-some-key-tools-for-exploring-an-investment-idea) |
| FactSet Alpha Testing | Not published | Groups, IC, payoff, decay and turnover, by market state; own risk models with principal components | O [brochure](https://advantage.factset.com/hubfs/Website/Resources%20Section/Brochures/quantitative-portfolio-management-alpha-testing.pdf) |
| S&P ClariFI, Alpha Factor Library | Not published | Factor tests, simulation, optimiser and attribution in one; over 500 signals | O [page](https://www.spglobal.com/market-intelligence/en/solutions/products/clarifi) |
| Omega Point | Not published | Attribution through several lenses: factors, themes, macro, crowding; hedge baskets; what-if | O [product](https://omegapoint.ai/product) |
| Arcana | Not published | 120 risk models, own models, 50 stress cases, risk budgets, limits; momentum, theme and own hedge baskets compared by what risk is left | O [risk](https://arcana.io/platform/risk-management), [hedges](https://arcana.io/resources/bank-baskets-101-core-baskets-ideas-live-platform-walkthrough) |
| Two Sigma Venn | Not published | 18 factors for all assets, Lasso picks the ones that matter, exposure, risk and return by factor, trend, optimiser with factor limits | O [output](https://help.venn.twosigma.com/en/articles/7136452-understanding-factor-analysis-output), [lens](https://help.venn.twosigma.com/en/articles/2046788-two-sigma-factor-lens-tab) |
| Style Analytics | Not published | 130 factors, 28,000 funds, exposure against benchmark (Skyline), funds alike, why exposure moved | O [page](https://www.confluence.com/products/style-analytics/) |
| Portfolio123 | $84, $167, $250, $500 a month yearly for professionals; T lists $35 to $278 for people | Own rankings, groups with first half against second half, FactorMiner, AI Factor from $250; years of history are the tiers | O [pro](https://portfolio123.com/sv/register/pro), [FactorMiner](https://www.portfolio123.com/docs/research/factorminer/), T [people](https://stockmarketstack.com/tools/portfolio123.md) |
| Finominal | Free, then paid | Exposure from holdings and from returns, Lasso or plain, macro sensitivity, replication, reports | O [tools](https://finominal.com/tools?country=US) |
| Portfolio Visualizer | Free; $30, $55 a month yearly (T) | Regression on published factor sets, rolling, match a fund's factors, principal components | O [help](https://portfoliovisualizer.com/faq), T [prices](https://stockmarketstack.com/tools/portfolio-visualizer) |
| Quantpedia Pro | Not read | Regression on over 80 factors, closest strategies, 100-year states | O [reports](https://quantpedia.com/how-it-works/quantpedia-pro-reports/) |
| FactDecode | $79, $249, $799 a month | What each factor adds, combinations, SHAP, run against run | O [launch](https://xdecode.jp/en/release-notes/factdecode-launch/) |
| Factor Weave | Free; $19, $79, $199 a month | 28 daily factors for 14,000 names; says openly that likeness does not predict returns | O [notes](https://factorweave.com/llms.txt) |
| FactorBench | Free; $29, $49 a month | Screens and backtests; years of history are the tiers | O [site](https://factorbench.com) |
| Lagias | Free; $49, $199 a month | A graded verdict on each factor, by its search listing only: the site showed an unrelated page when opened | T |
| Factor Watch | Free to read | Seven factors, unusual moves by rank, quilt, books with days held, crowding left out on purpose, checked daily against funds; its whole method is public | O [method](https://factorwatch.ai/methodology.html) |
| Piper Sandler dashboard | Clients | Over 100 sector-neutral factors, correlations with the economy, events overlaid with now, portfolio exposure | O [manual](https://factor.dash.strategy.psc.com) |
| BigQuant, RiceQuant, JoinQuant (China) | Free and paid | Daily factor boards, IC, groups, turnover, neutral versions, own formula language, attribution. The deepest single-factor tools for people anywhere | O [BigQuant](https://bigquant.com/wiki/doc/FIfEVSrLf6), [RiceQuant](https://www.ricequant.com/doc/quant/factor-system), [JoinQuant](https://github.com/JoinQuant/jqfactor_analyzer) |
| WorldQuant BRAIN | Free | Formula alphas with delay, decay, cap and neutral settings; passes at Sharpe 1.25, fitness 1, correlation under 0.7 | T [settings](https://github.com/hr-23/Worldquant-Brain-Alpha-/blob/main/How%20to%20choose%20the%20Simulation%20Settings) |
| Stock Rover, Seeking Alpha | Paid | Scores of 0 to 100 or A to F against the sector on five or six factors | O [Stock Rover](https://www.stockrover.com/solutions/quantitative-strategy/) |

## What people say is missing

- "No self-serve version a retail quant can touch ... most of us run blind" ([r/quantfinance, June 2026](https://reddit.com/r/quantfinance/comments/1tub2mv/would_retail_quants_actually_pay_for_a_real)). One reply only, so this is a hint of demand and not proof.
- "This portfolio loads heavily on value stocks is useful. On principal component #4 is not" ([r/quant](https://reddit.com/r/quant/comments/zy79zc/risk_models_on_a_budget)).
- With French's factors "you don't have the ability to choose your own", and they are a month or two old (same thread).
- Portfolio123 users ask for a factor tested beside the ones already held, two-way groups, the spread inside each group, raw figures shown rather than hidden behind a trend line, and settings that stay put ([1](https://community.portfolio123.com/t/testing-factors/74208), [2](https://community.portfolio123.com/t/new-rank-performance-tool-released-about-time/66025), [3](https://community.portfolio123.com/c/feature-requests/19)).
- Practitioners: portfolios that copy a factor exactly are too dense to trade; real hedges are few, liquid and imperfect ([r/quant](https://reddit.com/r/quant/comments/1rlotg7/factor_mimicking_multifactor_model_construction)).

## Free code worth using or checking against

| Library | Use | Licence |
|---|---|---|
| statsmodels, linearmodels, alphalens-reloaded | Test oracles | Already used, except linearmodels: check its licence before adding |
| Toraniko | How a small Barra-like model is put together; one minute for ten years of a 3,000-name market | Not read. Read it before copying anything |
| OpenFactor | List of 30 factors and a public model of 1,000 US names to compare with | Apache-2.0 by a third-party listing |
| ipca (Kelly's lab) | Loadings tied to company figures | MIT |
| jkp-data | Reference build of 153 factors in Python; needs paid source data | Not read |
| jqfactor_analyzer | Layout of a single-factor report | Not read |

## Not certain

- Barra, Axioma, Bloomberg, FactSet, S&P, Omega Point, Arcana and Venn publish no price.
- Papers were mostly read as abstracts, not in full.
- The noise-line test on our prices used 127 names that all still trade, 504 and 1,260 days, 60 random draws. The gap is large at 504 days and small once the market is taken out over 1,260 (13 against 12).
- The free data sets were read about, not downloaded. Their size, gaps and terms are checked when each is added.
- Counts for the owner's files are from earlier notes, not from the files.

# Volatility features

Everything the Volatility lab should do, with the research behind it. One file. Written 2026-12-25 from 44 searches and about 25 pages read with TinyFish and Exa, some two dozen free data sources tried (seven refused or did not answer), and two tests on our own prices. The list came first; the lab was built from it the same day.

- `[x]` works for the reader and was seen working in a browser. `[ ]` is not finished. **Partly**, **Blocked**, **Later** and **Dropped** say why.
- This is the only Volatility tracker. The November checklist and its review were removed the same day.
- **Top** marks what matters most.
- What an item needs: `[prices]` our daily prices are enough. `[cboe]` the free Cboe index and futures files. `[chains]` free option files (India, Bitcoin and Ether) or the reader's upload. `[filings]` the SEC filings already used by Factors. `[hourly]` hourly or 5-minute bars. `[free]` another free download. No mark: nothing new.
- **Built fresh.** The old engine was removed on 2026-12-25. What stays and is reused: the market states in `services/shared/regimes.py`, the 1,500-name price file and statements from Factors, the cards from Portfolio.

## What the research says, in fourteen lines

1. **The number nearly every site shows is the worst one we tested.** "Volatility over the last 21 days, from closing prices" misses next month's by 0.455 on the usual score. A simple model on daily high, low, open and close misses by 0.267, which is 41% less. Our own test, below.
2. **Simple models win.** Under a strict test on 61 shares and twelve crypto pairs, nothing beat log-HAR once every try was counted: not nine foundation models, not nets, not trees ([Hoang and Pham 2026](https://doi.org/10.1016/j.finr.2026.100199)). A second test on 50 assets agrees, with one tiny model ahead by a hair ([Brini 2026](https://arxiv.org/html/2607.05291v2)). Others do find trees ahead ([Christensen and others](https://arxiv.org/pdf/2601.13014)), so the scoreboard stays open to all.
3. **The best model changes with the horizon and the year.** A Federal Reserve paper has regime-switching HAR best at days and long-memory models best at a month ([Kilic 2026](https://doi.org/10.17016/feds.2025.061r1)); another finds the winner changes with the period and an equal mix is safest ([Khan 2026](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6663418)). So we show the set that cannot be told apart, never one winner.
4. **One share alone is not enough.** Adding the market's volatility helps every published test we read and ours.
5. **Forecast ranges break exactly when needed.** Our 90% range for the month ahead held 93% of the time overall and 53% on the worst one day in a hundred. A thesis on four funds found the same. We print both numbers.
6. **The premium for selling insurance shrank.** S&P 500 option strategies had no significant alpha after 2012 ([Dew-Becker and Giglio 2026](https://dew-becker.org/documents/option_decline.pdf)). In our data the VIX stood 4.6 points above what followed up to 2011 and 3.1 points since.
7. **That premium does not time the market day by day.** 6,704 forecasts from 2000 to 2026 gave nothing that survives the count of tries ([Kwok 2026](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7675063)).
8. **Scaling by volatility cuts the bad tail for every asset; it lifts the Sharpe ratio only for shares and credit** ([Harvey and others 2018](https://people.duke.edu/~charvey/Research/Published_Papers/P135_The_impact_of.pdf)). For single factors, costs and bad estimates eat the gain ([DeMiguel and others 2024](https://onlinelibrary.wiley.com/doi/full/10.1111/jofi.13395)).
9. **The free data is far better than expected.** Cboe gives away the VIX since 1990, five maturities, implied correlation since 2006, dispersion since 2014 and every VIX future by contract. India's exchange gives away every option contract, every day, back to 2001. Deribit gives the whole Bitcoin and Ether chain. This was the "blocked" part of the old plan.
10. **Low index volatility can be made of loud shares that cancel out.** Three-month implied correlation was 12.9 on 22 December 2026, against 41 on average since 2006. It says the calm is fragile. It did not predict returns ([test](https://www.thetrading.tools/volatility-premium)).
11. **Spillover charts are oversold.** The usual index is biased upwards, stays high because of its own window, and often moves after the event ([Greenwood-Nimmo and others 2024](https://crawford.anu.edu.au/sites/default/files/2025-01/51_2024_greenwood-nimmo_kocenda_nguyen__0.pdf)). Ours carries a range or is not shown.
12. **Regime labels flicker.** Hidden Markov models change their mind constantly; a jump model with a penalty for switching does not ([Shu and others 2024](https://link.springer.com/article/10.1057/s41260-024-00376-x)). We also show how late each one was.
13. **Traders distrust dealer gamma maps.** "99% of gex services are using made up data", because who is long and who is short is a guess. We leave them out and say why.
14. **People ask for context, not signals:** where is it against its own past, is it dear against what happened, what does an event add, how sure are you. Every page answers those four.

## What we measured ourselves

200 of the most traded US names with prices for the whole time, January 2015 to December 2026. Everything after the first 1,000 days is unseen; models are fitted again every 63 days. The score is QLIKE: lower is better, zero is perfect. The thing forecast is the day's range plus the overnight gap.

| Method | Next day | Next week | Next month |
|---|---|---|---|
| Last 21 days, closing prices (what most sites show) | 0.606 | 0.443 | 0.455 |
| Recent days count more, closing prices | 0.530 | 0.364 | 0.377 |
| Last 21 days, daily range | 0.518 | 0.348 | 0.347 |
| Recent days count more, daily range | 0.488 | 0.317 | 0.321 |
| Log-HAR on the range, each name alone | 0.455 | 0.294 | 0.287 |
| Log-HAR on the range, all names together | 0.455 | 0.292 | 0.283 |
| **The same with the market's volatility added** | **0.435** | **0.269** | **0.267** |

| VIX against what followed over 21 days | VIX | Followed | Gap | Days it was above |
|---|---|---|---|---|
| 1990 to 2011 | 20.6 | 16.0 | 4.6 | 87% |
| 2012 to 2026 | 17.7 | 14.6 | 3.1 | 83% |

The VIX stood above the three-month VIX on 7.6% of days since 2009, in 105 separate spells. The next month swung 27% a year after such days and 14% after the others. The market also rose more after them, 3.4% against 1.1% a month, but the days overlap and cluster in a few crises, so this is a description and not a rule.

**Again on the built lab**, 1,491 names, the last 2,000 days, all unseen (`backend/scripts/volatility_checks.py`):

| Method | Next day | Next week | Next month |
|---|---|---|---|
| Last 21 days, closing prices | 0.665 | 0.515 | 0.565 |
| Trees, same inputs | 0.419 | 0.246 | 0.269 |
| Small net, same inputs | 0.413 | 0.241 | 0.260 |
| **Ours: one log-HAR for all names, learned again every day** | **0.408** | **0.242** | **0.263** |

Ours is better than closing prices on 99.6% of names. Half a year ahead it knows no more than the usual level. Its 90% range holds 90% of the time and 22% on the worst day in a hundred.

Limits of the first tests: the names still trade today; the forecast target comes from the same daily range as the best models, which favours them against the closing-price ones; no costs, no intraday target.

## Pages

| Page | Question | Chart that answers it | Beside it |
|---|---|---|---|
| Overview | How nervous is the market, and is that unusual? | The barometer over time, with its parts | Curve, premium, correlation, state, what changed, my portfolio |
| Screen | Which names are loud or quiet for them? | Every name: now against its own past | Forecast, change, dear or cheap where options exist, sectors |
| Name | How much does this move, and how much will it? | Volatility with the forecast and its range ahead | Cone, estimators, day and night, big days, alike names |
| Forecast | How right is the forecast? | Scoreboard on unseen days | Set of models that cannot be told apart, coverage, by year |
| Options | What does the market charge for movement? | Curve of maturities against a month ago | VIX futures, surface, skew, premium, funds that lose |
| Events | What does this date add? | Moves on past dates against what was priced | Earnings, Fed, inflation, elections, own dates |
| Together | Do things move at once? | Average correlation, implied and real | Dispersion, spillovers with ranges, pairs, what breaks in a fall |
| Size | What should I do about it? | Exposure held steady against left alone | Position sizes, drag, loss limits, alerts |

Eight pages. States of the market (regimes) are cards on Overview, Name and Size, not a page.

## Who does what, so nothing is built twice

| Job | Owner | Volatility does |
|---|---|---|
| Loss limits, stress and hedges of a portfolio | Portfolio | Sends the forecast; reuses PF-52 and its record of being right |
| Correlation of holdings, weights, optimiser | Portfolio | Adds implied correlation and dispersion of the market |
| Swings of factors | Factors | Gives the forecast engine |
| States of the market | `services/shared/regimes.py` | Reads them; the jump model is added there, so Factors gets it too |
| Strategy tests | Studio | Each volatility series is a symbol and each state a filter there |
| Screens | Screener | Offers forecast, rank and change as columns |
| Learned models | ML | Takes their forecasts onto the same scoreboard |
| Count of tries | Research | Adds to it |

## Where it stands

| Area | Items | Top | Done | Partly |
|---|---|---|---|---|
| Data | 17 | 5 | 15 | 1 |
| Overview | 15 | 5 | 14 | 0 |
| Screen | 12 | 2 | 11 | 1 |
| Name | 21 | 4 | 20 | 1 |
| Forecast | 21 | 5 | 19 | 1 |
| Options | 24 | 8 | 23 | 1 |
| Events | 12 | 3 | 11 | 1 |
| Together | 14 | 3 | 14 | 0 |
| Size | 14 | 3 | 12 | 2 |
| Every page | 19 | 4 | 17 | 2 |
| Checks before anything is called done | 12 | 0 | 10 | 1 |
| Blocked, later or dropped | 12 | 0 | 0 | 0 |
| **Total** | 193 | 42 | 166 | 11 |

Built 2026-12-25. 166 done, 11 partly, 16 blocked, later or dropped.

## Order of work

1. **Data**: one downloader for Cboe, then India, Deribit and event dates. Dates and gaps checked on load.
2. **Name and Forecast**: prices alone, our strongest result, and the engine every other page needs.
3. **Overview and Screen**.
4. **Options**: curve, futures, premium and funds first (Cboe only), then the surface.
5. **Events**, then **Together**, then **Size**.
6. Full market file on the owner's machine: speed, then the checks.

## Data

One downloader per source, a copy of each day kept, the day of the download printed with every number that uses it. Tried on 2026-12-25 unless marked.

- [x] VL-1 **Top** `[cboe]` The VIX family, daily: VIX from 1990, 9 days from 2011, 3 months from 2009, 6 months from 2008, 1 year from 2007, volatility of the VIX from 2006, SKEW from 1990
- [x] VL-2 **Top** `[cboe]` Other markets from Cboe: Nasdaq, Russell, gold, oil, emerging markets, long bonds, Apple
- [x] VL-3 **Top** `[cboe]` Implied correlation (1 and 3 months, from 2006), dispersion and average single-share volatility (from 2014), left tail index (from 2006)
- [x] VL-4 **Top** `[cboe]` VIX futures by contract: settlement, volume and open interest. 2020 onwards from one address, older ones back to 2005 from the archive; both answered (kept: 266 contracts since 2004)
- [x] VL-5 `[cboe]` Strategy indices: selling calls (from 2002), selling puts (from 1991), VIX tail hedge (from 2006), for the record of the premium after real prices
- [x] VL-6 `[free]` Bond volatility (MOVE) and India VIX from Yahoo
- [x] VL-7 **Top** `[chains]` India: every option and future on NSE, one file a day, 224 underlyings today, back to 2001. Read back in this session: NIFTY for 19 January gave 11.9% from calls and 12.1% from puts, with India VIX at 12.7 (kept: 4,675 days from 2008, 456 underlyings)
- [x] VL-8 `[chains]` Bitcoin and Ether: the whole chain live from Deribit, and its volatility index by day from 2021
- [x] VL-9 `[chains]` Upload: any chain or implied volatility history in CSV or Excel, columns recognised, problems listed row by row. The way in for US chains
- [x] VL-10 `[filings]` Earnings days and the minute they came out, from 8-K filings with item 2.02, for every US name we hold. Before or after the bell is read from the time
- [x] VL-11 `[free]` Dates of Fed decisions, inflation, jobs and growth releases, past and coming, with the time of day. Factors already reads release dates; the time of day was not tried
- [x] VL-12 `[free]` Uncertainty in the news: daily US policy uncertainty from 1985, geopolitical risk by day
- [ ] VL-13 `[hourly]` Bars of 5 minutes (60 days) and 1 hour (two years) from Yahoo, and the hourly file on the owner's disk from 2023. **Partly:** 5-minute bars of 60 days and hourly bars of two years are here for the 212 names that trade most. The owner's own hourly file is not read yet
- [ ] VL-14 `[free]` VOLARE, a free library of volatility from tick data for shares, currencies and futures (2009 or 2015 onwards), to check ours against. **Blocked.** The download page asks for an account. Our own 5-minute bars check the daily measure instead: correlation of the logs 0.80, level 0.4% apart, 150 names
- [x] VL-15 `[prices]` Guard on daily bars: high below low, open outside the range, splits, a price that does not change, a move of more than 8 times. What was dropped is counted on the card
- [x] VL-16 `[prices]` Trading days of each market and its hours, so a year is 252 days for shares and 365 for crypto, and a Monday is not counted as three days unless asked
- [x] VL-17 A missing series says so and names the file to fetch. Nothing is filled in, and the VIX never stands in for another market

## Overview

Question: how nervous is the market, and is that unusual? Chart: one barometer over time, opened into its parts on a click.

- [x] VL-18 **Top** `[cboe]` Barometer from 0 to 100: the average rank of level, curve, premium, real volatility, volatility of the VIX, correlation and distance from the high, each ranked only against days before it. Every part shown, weights the reader's to change ([method we compared with](https://portfolio-lab.net/knowledge/methodology/volatility))
- [x] VL-19 **Top** `[cboe]` Each figure with its place in its own past over 1, 3, 5 years or all of it. After a quiet year 20 looks high; over all years it does not, so two periods stand side by side
- [x] VL-20 **Top** `[cboe]` Curve of maturities now, a week and a month ago, and whether it is upside down, since when, and how often that lasted
- [x] VL-21 **Top** `[prices]` State of the market: calm, normal, stressed, with how sure, for how many days, and how late the model was at past turns
- [x] VL-22 **Top** What changed since yesterday and last week, in a sentence, with the largest movers named
- [x] VL-23 `[cboe]` Why the VIX moved: how much of the day is explained by the share price move alone, from the usual beta of recent months, and what is left over
- [x] VL-24 `[cboe]` VIX beta: points per 1% fall, now against its past, for up days and down days apart
- [x] VL-25 `[cboe]` Calm made of noise: average single-share volatility against index volatility, and implied correlation, with the record marked
- [x] VL-26 `[cboe]` All markets on one map: shares, tech, small caps, bonds, gold, oil, emerging, India, crypto; implied where it exists, forecast where not
- [x] VL-27 `[free]` News uncertainty against market volatility: when one is loud and the other quiet
- [x] VL-28 `[prices]` World shock index: how much names all over jumped on the same day beyond what they usually do ([common volatility, V-Lab](https://vlab.stern.nyu.edu/docs/covol/COVOL))
- [x] VL-29 `[prices]` Breadth: the share of names louder than their usual, by sector, as a map
- [x] VL-30 What came after days like today: next 1, 3, 6, 12 months of volatility and return, with the number of separate spells, and the plain average beside it
- [x] VL-31 The reader's portfolio: its volatility ahead, against the market's, and what moved it
- [ ] VL-32 Pin up to six figures; the rest folds away. **Dropped.** The reader's own pages take any card and any number of them

## Screen

Question: which names are loud or quiet for them? Chart: every name by volatility now against its own past.

- [x] VL-33 **Top** `[prices]` Every name in one table: volatility now, forecast for a week and a month, place in its own past, change over 5 and 21 days, usual day in percent and in money
- [x] VL-34 **Top** `[prices]` Loudest and quietest against their own past, not in plain points: a utility at 30% is news, a biotech at 60% is not
- [x] VL-35 `[prices]` Coiled: names whose range has shrunk the most for the longest, and what such stretches were followed by, with the count. No claim about direction
- [x] VL-36 `[prices]` Woken: names whose last days broke out of their forecast range, sorted by how far
- [x] VL-37 `[prices]` Own noise against the market's: how much of each name's volatility is its own
- [x] VL-38 `[chains]` Dear or cheap: implied against our forecast, for names with chains, after taking events out
- [x] VL-39 `[filings]` Reporting in the next two weeks, with the usual move on the day
- [x] VL-40 `[prices]` Map by sector and size, coloured by change or by place
- [x] VL-41 `[prices]` Filters on any column, any saved universe from the Screener, a list, or a portfolio
- [x] VL-42 `[prices]` Two names or two groups side by side
- [x] VL-43 Send the list to the Screener, Studio or a watchlist
- [ ] VL-44 Kept screens, each run again every night, with who came in and who left. **Partly:** who came in and who left since a day, a week or a month works, and a kept view keeps the screen. Nothing runs by itself at night

## Name

Question: how much does this move, and how much will it? Chart: volatility over time, and the forecast with its range drawn ahead of today.

- [x] VL-45 **Top** `[prices]` Volatility line with the forecast ahead as a fan: 1 day to 6 months, with 50% and 90% ranges, and beside it how often those ranges held for this name and on the worst days
- [x] VL-46 **Top** `[prices]` In plain words and money: "a usual day is 1.4%, about $310 on your holding; one day in twenty is beyond 2.9%"
- [x] VL-47 **Top** `[prices]` Which measure and why: closing prices, Parkinson, Garman and Klass, Rogers and Satchell, Yang and Zhang, recent days first. The reader picks one; the others stay on the card, with how noisy each is (Garman and Klass needs about a seventh of the days for the same accuracy, [Molnar 2012](https://doi.org/10.1016/j.irfa.2011.06.012))
- [x] VL-48 **Top** `[prices]` Cone: for each span from a week to a year, the lowest, usual and highest it has been, with now on top. Allows for spans that overlap
- [x] VL-49 `[prices]` Day and night apart: how much of the movement comes between the close and the open, and whether that share is growing
- [x] VL-50 `[hourly]` By time of day: the usual curve through the session, today on top, and how much of the day is still to come
- [x] VL-51 `[prices]` By day of the week, month, and around holidays, with ranges that say whether it is more than chance
- [x] VL-52 `[prices]` Up against down: volatility of rises and of falls, and how much a fall today raises tomorrow's against an equal rise
- [x] VL-53 `[prices]` The ten biggest days, what each was (earnings from filings, market, Fed day), and what is left without them
- [x] VL-54 `[prices]` Jumps against ordinary movement: how much of the year came in a handful of days
- [x] VL-55 `[prices]` How long a shock lasts: days until half of it is gone, now and in earlier years, with its range
- [x] VL-56 `[prices]` Steady or restless: volatility of the volatility, and how strongly loud days follow loud days
- [x] VL-57 `[prices]` Long view: the slow level under the daily noise, and where it broke
- [x] VL-58 `[prices]` Tails: how fat, how lopsided, compared with a bell curve and with its sector, with the days beyond the chart counted
- [x] VL-59 `[prices]` What drives it: market, sector, own. Its volatility if only the market moved
- [x] VL-60 `[prices]` Names that swing like it, and names that swing when it is quiet
- [x] VL-61 `[prices]` Against other holdings: what it adds to the reader's portfolio
- [x] VL-62 `[prices]` Several names on one chart, each against its own usual
- [ ] VL-63 `[prices]` Any span, any frequency (day, week, month, hour), any market, any way of making it yearly, all said on the card. **Partly:** any span, market, measure and yearly, monthly, weekly or daily units. Days are the smallest step; volatility from weekly or monthly returns is not offered
- [x] VL-64 `[prices]` A fund, a pair, a spread or a whole portfolio as the name
- [x] VL-65 `[prices]` Its own history of forecasts: what we said and what came, day by day, and never edited

## Forecast

Question: how right is the forecast? Chart: scoreboard on days no model had seen. This page is the reason to trust every other one.

- [x] VL-66 **Top** `[prices]` Default model: log-HAR on the daily range, all names together, with the market's volatility added. It won our test at a day, a week and a month
- [x] VL-67 **Top** `[prices]` Scoreboard for one name, a group or all names: each model by day, week and month, on unseen days only, against "same as the last 21 days", which every model must beat
- [x] VL-68 **Top** `[prices]` The set that cannot be told apart (model confidence set), shown as a set. No crown on a tie
- [x] VL-69 **Top** `[prices]` Is the range honest: how often 50% and 90% ranges held, overall, in calm, in stress, and on the worst days. Built from past misses, widened when recent ones were large (adaptive conformal), pooled over names so a quiet history does not make a narrow range ([method](https://doi.org/10.2139/ssrn.6944142))
- [x] VL-70 **Top** `[prices]` Scored by QLIKE, by squared error on logs, by the size of over and under, and by what a wrong forecast would have cost a portfolio held to a set risk
- [x] VL-71 `[prices]` HAR and its kin: plain, log, with good and bad days apart, with day and night apart, with jumps, with correction for noisy days, with states that switch
- [x] VL-72 `[prices]` GARCH and its kin: plain, with falls counted more (GJR), EGARCH, two components, long memory, fat tails; the range used where the return is noisy (Realized GARCH). Fitted by compiled code
- [x] VL-73 `[prices]` Path-dependent volatility: past returns and their size with two slow decays. Up to 65% of later daily volatility explained in its paper ([Guyon and Lekeufack 2023](https://www.tandfonline.com/doi/full/10.1080/14697688.2023.2221281)); kept only if it earns a place on our board
- [x] VL-74 `[prices]` Trees and a small net on the same inputs, from ML, on the same board and the same days (the net is 0.5% ahead of ours at a week and 1.3% at a month, which may be chance; behind at a day)
- [ ] VL-75 `[prices]` A small pretrained time-series model, only if its release date is before the days it is scored on. Older scores flatter such models. **Later.** Needs a large new library, and the strict tests put such models level with ours at best
- [x] VL-76 `[cboe]` With the VIX or the name's own implied volatility as an input, where it exists, and how much that adds
- [x] VL-77 `[prices]` Mix of models: equal weights first, then weights from past scores. Shown against its parts
- [ ] VL-78 `[prices]` Horizons of the reader's choice, each forecast directly, and the direct way against rolling forward one day at a time. **Partly:** 1, 5, 21, 63 and 126 days, each forecast directly and compared with rolling forward. Other horizons cannot be typed
- [x] VL-79 `[prices]` By year, by state of the market, by sector, by size: where each model fails
- [x] VL-80 `[prices]` What the forecast listens to: how much comes from yesterday, last week, last month and the market
- [x] VL-81 `[prices]` What if tomorrow falls 5%: the forecast after a shock of any size, and how it fades
- [x] VL-82 `[prices]` Refit every day, week or month: what it costs in accuracy and time
- [x] VL-83 `[prices]` Build your own: pick inputs, spans and horizon, see it take its place on the board, with the tries counted
- [x] VL-84 `[prices]` Upload forecasts from elsewhere and score them on the same days
- [x] VL-85 `[prices]` A frozen record from launch day: forecasts written down each evening, scored in public, never recalculated
- [x] VL-86 `[prices]` New listings: borrows from its sector until it has 60 days of its own, and says so

## Options

Question: what does the market charge for movement? Chart: the curve of maturities, against a week and a month ago. Four tabs: Curve, Surface, Premium, Funds.

- [x] VL-87 **Top** `[cboe]` Curve of the VIX from 9 days to a year, now and at any past date, with the usual band behind it
- [x] VL-88 **Top** `[cboe]` VIX futures: every contract, the slope from first to second and fourth to seventh month, a 30-day future made of the first two, and what holding it earns or costs a day if nothing moves
- [x] VL-89 **Top** `[cboe]` History of the slope from the files that reach back to 2005, with spells upside down and what volatility followed. In our data it swung 27% a year after such days against 14%
- [x] VL-90 **Top** `[cboe]` Premium: implied against what followed (not against what came before, as most sites show), month by month, with the forecast's own guess for this month and its range
- [x] VL-91 **Top** `[cboe]` Has it shrunk: before and after 2012, by year, with the test beside it. The page says plainly that selling insurance is not free money now
- [x] VL-92 **Top** `[chains]` Surface for any name with a chain: implied volatility by strike and maturity, as a map first and in 3D on request, with the raw points on it
- [x] VL-93 **Top** `[chains]` Fit that cannot be arbitraged (SSVI, or SVI for each maturity), the miss in points, the strikes really traded, and the parts that are only drawn on
- [x] VL-94 **Top** `[chains]` Forward price from calls and puts together, so rates and dividends are not guessed. A strike whose call and put disagree is marked
- [x] VL-95 `[chains]` Skew: puts against calls at equal distance, by maturity, against its own past; wings against the middle
- [x] VL-96 `[chains]` Skew for each maturity on one scale (by the square root of time), and where the pattern breaks
- [x] VL-97 `[chains]` What the market thinks the price will be: the whole spread of outcomes from the prices, its chance of ending beyond any level, beside what our forecast says
- [x] VL-98 `[chains]` Forward volatility: what is charged between two dates, and the date that stands out
- [ ] VL-99 `[chains]` The surface through time: any two days subtracted, a slider, and the three moves that make up most changes (level, tilt, bend). **Partly:** any two days subtracted, with level, tilt and bend. A day picker in place of a slider
- [x] VL-100 `[chains]` When the price moves, what does the surface do: stay by strike, stay by distance, or neither, measured over the last months with the points shown. Users doubted labels without evidence
- [x] VL-101 `[chains]` Own VIX for every underlying with a chain, by the published method, checked against India VIX and Deribit's index
- [x] VL-102 `[chains]` Implied against forecast for each maturity: the richest and the cheapest, after events are out
- [x] VL-103 `[chains]` Implied place and rank over a year, both, since one spike ruins rank for a year
- [x] VL-104 `[chains]` Price of a contract and its sensitivities at the fitted volatility, as a calculator. No order, no strategy builder
- [x] VL-105 `[cboe]` Records of real strategies: selling calls, selling puts, buying tails, against the index, after 2012 shown apart
- [x] VL-106 `[prices]` Funds that hold VIX futures: what the roll has cost each year, what the daily reset cost, and what a holder over 1, 3, 12 months got
- [x] VL-107 `[prices]` Funds with two or three times the move: the drag from volatility worked out from the real path, and the return of the index at which the fund falls behind
- [x] VL-108 `[cboe]` Fear of the tail: SKEW, left tail index, volatility of the VIX, each with its place and what came after
- [x] VL-109 `[cboe]` Bonds, gold, oil, currencies against shares: where implied is dear against its own past
- [x] VL-110 `[chains]` Quality on every point: traded today or not, days since, spread where known. Settlement prices of strikes that never traded are left out by default

## Events

Question: what does this date add? Chart: moves on past dates against what was priced.

- [x] VL-111 **Top** `[filings]` Earnings: the last 20 reactions of a name, the usual and the largest, before the bell or after, and how the days before and after behaved
- [x] VL-112 **Top** `[filings]` The forecast with and without the date: a month that holds an earnings day is not the same month. The forecast says which days carry it
- [x] VL-113 **Top** `[free]` Fed days, inflation, jobs, growth: the usual extra movement by market and by name, with ranges. A Fed study found options over a Fed day cost 7.5% more volatility ([Federal Reserve](https://www.federalreserve.gov/econres/ifdp/files/ifdp1376.pdf))
- [x] VL-114 `[chains]` The move priced for one date, taken from two maturities around it, against past moves for the same kind of date
- [ ] VL-115 `[filings]` Was it dear: past priced moves against what happened, where chains exist, with the count. The difference between a name's past moves and the priced one has carried information ([Milian 2023](https://www.mdpi.com/1911-8074/16/5/270)). **Partly:** the move priced for the next date works. A record of past priced moves needs dates of Indian results, which are not free to read
- [x] VL-116 `[filings]` Calendar of the next month: each date with the size it usually brings to the reader's names
- [x] VL-117 `[filings]` Names that move on each other's earnings
- [x] VL-118 `[prices]` Volatility before, on and after: the average path in 20 days each way, with every past case behind it
- [x] VL-119 `[free]` Elections, expiry days, index changes, holidays: the same card for any kind of date (index changes fall on the quarterly expiry)
- [x] VL-120 `[prices]` Own dates pasted in: the path around them and whether it differs from ordinary days, tested against random dates
- [x] VL-121 `[hourly]` Minutes around a release, where bars exist
- [x] VL-122 `[prices]` Which kind of date matters for this name: ranked, with chance counted

## Together

Question: do things move at once? Chart: average correlation of the market, implied by options and as it turned out.

- [x] VL-123 **Top** `[cboe]` Implied correlation against what followed, since 2006, with the record low of July 2026 marked and a plain reading of what low means
- [x] VL-124 **Top** `[prices]` Average correlation of any set of names over time, the forecast for the next month, and how it splits into market, sector and rest
- [x] VL-125 **Top** `[prices]` In a fall: correlation on the worst days against ordinary ones, corrected for the fact that loud days raise it by themselves
- [x] VL-126 `[cboe]` Dispersion: single shares against the index, implied and real, and what the gap earned
- [x] VL-127 `[prices]` Correlation of volatility: which markets grow loud together, as opposed to which prices move together
- [x] VL-128 `[prices]` Who leads: when one market grows loud, how much the others' later volatility changes, one arrow at a time, each with a range. Arrows that cannot be told from nothing are not drawn
- [x] VL-129 `[prices]` Spillover index with bias taken out and a range, and the share of its rise that is only its own window. Marked as a description after the fact
- [x] VL-130 `[prices]` Forecast of the whole table of correlations: recent days first, shrunk, DCC with shrinkage, one-factor. Scored by the risk of the least-risk mix on unseen days; the winner feeds Portfolio
- [x] VL-131 `[prices]` A pair: rolling correlation and beta with ranges, day and night, up days and down days
- [x] VL-132 `[prices]` Tree and map of names by how they swing
- [x] VL-133 `[prices]` Turbulence: how odd today's set of moves is as a whole, even when each alone is ordinary
- [x] VL-134 `[prices]` How much one force holds everything (share of the first hidden factor, from Factors), beside correlation
- [x] VL-135 `[prices]` What to add to the reader's portfolio that has been quiet when it was loud
- [x] VL-136 `[prices]` Any two sets against each other: my shares and the market, tech and banks, India and the US

## Size

Question: what should I do about it? Chart: exposure held at a steady risk against the same thing left alone, after costs.

- [x] VL-137 **Top** `[prices]` Hold risk steady: set a target, see the exposure today, the record on unseen days, worst fall, turnover, cost and time outside the market. Beside it the same average exposure held fixed, which is the fair comparison
- [x] VL-138 **Top** `[prices]` Said plainly: where it helped (worst months, almost everywhere) and where it did not (return for risk outside shares and credit), on the reader's own holdings
- [x] VL-139 **Top** `[prices]` Position size: money at risk, stop in usual days, and shares to buy, for one name or a list at equal risk
- [x] VL-140 `[prices]` Rules compared: forecast used, only cutting in stress, only downside, a band before trading, a cap on borrowing, monthly or weekly. The full range of answers, not the best one
- [x] VL-141 `[prices]` Volatility drag: what swings alone took from the compounded return, and what holding the steady version kept
- [x] VL-142 `[prices]` Loss limits for tomorrow and ten days from past days rescaled to now, with fat tails fitted where there are enough of them, and how often each was broken ([compared on 80 assets](https://researchonline.lse.ac.uk/id/eprint/122887/))
- [x] VL-143 `[prices]` Worst case for a stay of so many days: the spread of the lowest point, from days redrawn with today's volatility
- [x] VL-144 `[prices]` States as a switch: exposure by state, a day late, after costs, against never switching, with the count of switches and tries
- [x] VL-145 `[prices]` Jump model and hidden Markov side by side: days in each state, switches a year, days late at each past turn
- [x] VL-146 `[prices]` Protection priced: what a put would cost from the surface or a flat guess, against holding less. Said to be a guess where no chain exists
- [x] VL-147 `[prices]` Budget: how much of the allowed risk is used, by holding, with a mark when it passes
- [x] VL-148 `[prices]` Best size by growth (Kelly) with doubt about the return, always as a fraction and with the chance of a deep fall
- [ ] VL-149 Send the rule to Studio as a strategy, the target to Portfolio, the test to Research. **Partly:** the rule goes to Studio as code and what it made to Portfolio, tried in both. Nothing goes to Research
- [ ] VL-150 Alerts: volatility crosses a level, leaves its range, the curve turns upside down, the state changes, a name wakes. Each scored later on what followed. **Partly:** lines on volatility, place, move, state, VIX and curve, each with what followed. Seen when the page is opened; no message is sent

## Every page

What makes it feel like one instrument. Built from the parts Portfolio, Studio and Factors already have.

- [x] VL-151 **Top** One name, one universe, one measure and one set of dates carried from page to page
- [x] VL-152 **Top** At most three controls on a card; the rest in its settings. The first screen answers the question without a click
- [x] VL-153 **Top** Each chart: other forms, own colours and lines, own settings kept, before and after, copy, image, CSV, full screen, as in Portfolio
- [x] VL-154 **Top** Where a number comes from: formula, days counted, days dropped, file and the day it was downloaded, in one click
- [x] VL-155 Units the reader likes: a year, a month, a day, points, percent, or money on a holding
- [x] VL-156 Colour means loud or quiet, never good or bad. Readable without colour
- [x] VL-157 Own pages with any card, words, logo, print and link
- [x] VL-158 Kept views under a name, with a key
- [x] VL-159 Any figure or name from the search box
- [x] VL-160 Any series here is a symbol in Studio's chart and rules: forecast, state, curve slope, premium, barometer (on the chart and in strategies written as code; the formula language has no way to name another symbol)
- [x] VL-161 Two runs side by side with what differs marked
- [ ] VL-162 A short report each evening: what moved, how unusual, what it means for my holdings, what is coming. As a page, PDF or text for an assistant. **Partly:** a page, a PDF or text, made when asked. Not sent by itself each evening
- [x] VL-163 The same numbers through our tools for assistants, read only
- [x] VL-164 Phone: every page readable at 390 px, tables as rows that open
- [x] VL-165 Keys for the main actions, light and dark
- [ ] VL-166 Under a second for one name, under three for all names. Models compiled, following SPEED.md, with equal numbers proved. **Partly:** Name 0.2 s, all names 1.3 s, any page again under 0.05 s. Forecast 5.5 s, Size 3.1 s and Options 3.0 s on a first look
- [x] VL-167 Empty, loading, failed and out-of-date states for every card, each with what to do
- [x] VL-168 Defaults set once: measure, universe, market, horizon, costs
- [x] VL-169 India as a full second market from the first day: names, chains, India VIX, trading days, rupees

## Checks before anything is called done

Each line is a test in the suite.

- [x] VL-170 Every measure against made-up prices of known volatility, with drift, gaps and few trades a day; each stays inside its published accuracy (within 2% of a known 32%)
- [x] VL-171 GARCH family against `arch`; HAR against statsmodels; states against made-up data with known turns (GARCH within 0.001 of `arch`, HAR to five digits, states equal to `hmmlearn` to 3e-12)
- [ ] VL-172 Our daily volatility against VOLARE's from tick data: correlation and bias by name. **Blocked.** Same reason; `days_match_their_five_minutes` stands in
- [ ] VL-173 Our own VIX against India VIX and Deribit's index on the same days, within one point on usual days. **Partly:** 0.24 points from India VIX on a usual day over 4,605 days, correlation 0.991. Against Deribit only today's chain could be compared: Bitcoin 62.2 against 60.3, Ether 70.6 against 68.2
- [x] VL-174 Prices turned into volatility and back, to the last digit; no arbitrage on a dense grid of the fitted surface; the spread of outcomes adds up to one and has the right forward (2e-11; 133 smiles of 60 names; chances add up to one within 0.0012)
- [x] VL-175 Cutting the data at a date changes nothing before it, for every forecast, rank, state and barometer (forecasts within 1e-5, ranks and GARCH the same)
- [x] VL-176 A planted spillover is found; none is found among unlinked series, at the stated rate (0 of 12 false, the planted one found)
- [x] VL-177 A range of 90% holds 90 times in 100 on made-up data with shifting volatility, and the real figure is printed when it does not (90.4% on made-up markets)
- [x] VL-178 On pure noise no model is called better than another more than 5 times in 100 (six in a hundred times at the 10% level)
- [x] VL-179 The roll cost of a VIX fund rebuilt from futures matches the real fund within 1% a year, before fees (VXX -40.2% a year, rebuilt -39.2%)
- [x] VL-180 Moving a rule one day later never improves it by more than chance, and signal and trade never share a price (Sharpe 0.768, a day later 0.771; Studio's own engine makes the same line, correlation 0.998)
- [x] VL-181 Each page used in a browser at 1440 and 390 px, light and dark

## Blocked, later or dropped

- [ ] VL-182 Live or daily chains for US names, for free **Blocked.** Cboe's delayed page refuses programs, Yahoo asks for a key it does not give out, and the free Dolt set did not answer. Until then: upload, India, crypto, and Cboe's indices. Cheapest paid sources read: ORATS from $99 a month for its tools and $199 for data, FlashAlpha from $79
- [ ] VL-183 Volatility from tick data for every name **Blocked.** Paid data. The daily range stands in, and VOLARE checks it
- [ ] VL-184 Over-the-counter volatility for currencies and rates **Blocked.** Paid data. MOVE and Cboe's indices stand in
- [ ] VL-185 CME's volatility indices (CVOL) for bonds, currencies, metals, energy and crops **Later.** Free to look at; whether a program may read the files is not checked
- [ ] VL-186 Same-day options **Later.** Needs live chains
- [ ] VL-187 China: 70 option markets on futures and the big index funds **Later.** Local tools cover them; free files not looked for yet
- [ ] VL-188 Dealer gamma maps, walls, flip levels, vanna and charm flows **Dropped.** They rest on a guess of who is long; the owner's rule is that no number is invented.
- [ ] VL-189 Unusual options trades, dark pools, sweeps **Dropped.** Paid data and another product
- [ ] VL-190 Strategy builder and options orders **Dropped.** Decided: no options trading, no brokers
- [ ] VL-191 A trade signal or a buy or sell label from volatility **Dropped.** The evidence above does not carry one
- [ ] VL-192 Rough volatility as its own model **Dropped.** At daily scale simpler models explain the same, and it fails at the short end ([Guyon and others 2025](https://afmathconf.ugent.be/Abstracts/AFMathConf2025_GuyonJulien.pdf)). Its long memory is already in the HAR
- [ ] VL-193 Large nets trained here for one name at a time **Dropped.** Worst of the serious methods in both strict tests

## Formulas behind the main numbers

Written down so that a card and a test use the same one. $h, l, c$ are the log high, low and close from the open, $g$ the log gap from the last close to the open.

Daily variance from the range and the gap, the default measure:

$$ v_t = \tfrac{1}{2}(h_t - l_t)^2 - (2\ln 2 - 1)\,c_t^2 + g_t^2 $$

Forecast $k$ days ahead for name $i$, with $\bar v^{(n)}$ the average over the last $n$ days and $m$ the market:

$$ \ln \bar v_{i,t+1:t+k} = a_i + b_1 \ln v_{i,t} + b_5 \ln \bar v^{(5)}_{i,t} + b_{21} \ln \bar v^{(21)}_{i,t} + d \ln \bar v^{(5)}_{m,t} + e_{i,t} $$

Score of a forecast $f$ against what came, $y$:

$$ \text{QLIKE} = \frac{y}{f} - \ln\frac{y}{f} - 1 $$

Variance charged for one date inside the later of two maturities $T_1 < T_2$, with implied $\sigma_1, \sigma_2$ and $\sigma_0$ for ordinary days:

$$ \sigma_{\text{event}}^2 = \sigma_2^2 T_2 - \sigma_1^2 T_1 - \sigma_0^2 (T_2 - T_1) $$

What a fund with daily multiple $L$ keeps, before fees and interest:

$$ \ln\frac{V_T}{V_0} \approx L \ln\frac{S_T}{S_0} - \frac{L^2 - L}{2}\int_0^T \sigma_t^2\,dt $$

## What people pay for

**O** is the vendor's own page, **T** somebody else's. Prices in US dollars a month, read 2026-12-25.

| Product | Price | What the money buys for volatility | Read |
|---|---|---|---|
| Bloomberg | Terminal | Volatility across indices, shares, commodities and currencies ranked dear or cheap; surface, skew, curve; implied correlation; pricing with scenarios | O [functions](https://bloomberg.com/professional/insights/trading/navigating-derivatives-market-sentiment-with-volatility-and-correlation-analysis) |
| Cboe LiveVol | Core $105, Pro $420 ($350 yearly) | Live surface and skew, statistics, earnings analysis, history from 2011 | O [pages](https://livevol.com/analytics-platforms), O price on the same page, yearly T [price](https://stockmarketstack.com/tools/livevol) |
| volAI | $750, professionals differ | Surfaces and flow for desks, questions in plain English, risk of a whole book | O [site](https://vol-ai.com) |
| SpotGamma | Alpha $299; desks from $1,999 | Dealer levels, live hedging flow, a dashboard of curve, skew and relative value for 3,500 names | O [platform](https://spotgamma.com/platform), T [price](https://alltradingtools.com/tools/spotgamma) |
| FlashAlpha | Free; $79, $299, $1,499 | Exposure data; fitted surfaces with arbitrage checks; forecasts (EWMA, HAR, GARCH), dispersion and variance swaps only in the top plan | O [pricing](https://flashalpha.com/pricing) |
| ApexVol | $55, $95, $195 | 50 modules: rank, cone, premium, smile, 3D surface at $95; term, skew, earnings, pairs and scanners at $195 | O [pricing](https://apexvol.com/pricing) |
| ORATS | Tools $99; data $199 delayed, $299 live | Smoothed surfaces since 2007, forecasts, earnings taken out of implied volatility, size priced for Fed and inflation days each hour | O [data](https://orats.com/data-api), [guide](https://orats.com/llms.txt) |
| Market Chameleon | Free; $99 | Implied rank against own history, earnings moves and what they cost | T [review](https://alltradingtools.com/tools/market-chameleon) |
| IVolatility | $60 ($45 yearly) delayed | Implied history, surface, scanners, no-code tests | T [review](https://alltradingtools.com/tools/ivolatility) |
| Unusual Whales | Not read | VIX curve, premium, a radar that mixes five measures into one score, how fast each name calms down | O [hub](https://unusualwhales.com/volatility) |
| Volatility Trading Strategies | $89 | Daily barometer and trades in VIX funds, spreadsheet of futures | O [plans](https://volatilitytradingstrategies.com/vts-subscribe) |
| Laevitas | Free for a week of history; $50; $500 | Crypto curve, skew, butterfly, cone, forward volatility, surface through time | O [measures](https://guide.laevitas.ch/guides/our-metrics.md), T [price](https://bykaranteli.com/alternatives/laevitas) |
| Block Scholes | £499, £999 | Fitted crypto surfaces and indices by API | T [price](https://www.rfp.wiki/crypto/digital-assets-nfts/crypto-data-analytics-market-risk/block-scholes/amberdata) |
| Sensibull, Opstra (India) | ₹800; ₹1,300 and tax | Implied volatility and its rank for NIFTY and shares, option chain | T [prices](https://oidata.in/blog/best-oi-analysis-tools-in-india-2026-compared) |
| OpenBox, OpenVlab (China) | Not read | Implied rank, premium, skew, curve and fitted surface for over 70 option markets, every minute | O [1](https://openboxskill.cn/options), [2](https://openvlab.cn/academy) |
| CME QuikStrike | Free with login | Implied and real volatility, skew, cone, curve against last week, event volatility, for futures | O [tools](https://www.cmegroup.com/tools-information/quikstrike/pricing-volatility-strategy-tools.html) |
| NYU V-Lab | Free | GARCH of every kind for the world's markets, correlation, systemic risk, common shocks. The deepest free models; no ranges that are scored, no portfolio, no options | O [docs](https://vlab.stern.nyu.edu/docs) |
| VIX sites (vixterm, vixstructure, thetrading.tools, Portfolio Lab) | Free | Futures curve, roll cost, ratios, ranks; the last two test their own figures in public | O [1](https://vixterm.com), [2](https://portfolio-lab.net/knowledge/methodology/volatility) |

**What none of the pages we read shows:** a forecast with its range and how often that range held; the premium against what followed instead of what came before; models that tie shown as a tie; what an event adds to the forecast from prices alone; and one place for a name, a portfolio and the market. That is where this lab wins.

## What people say is missing

- "No retail brokers really offer volatility tools. Who offers vol tools that don't cost thousands?" They ask for implied volatility of each maturity through time, the surface through time, and what really happened beside it ([r/options](https://reddit.com/r/options/comments/1bm0u5f/no_retail_brokers_really_offer_volatility_tools)).
- On a dashboard with GARCH signals: "incredibly naive vol forecast being compared to recent realized vol with zero lag" ([r/quant](https://reddit.com/r/quant/comments/1r2fcrs/i_created_a_volatility_trading_dashboard)). Our scoreboard answers exactly this.
- On a tool that labels states: show "the observations and confidence behind the label", quote quality, look-back and sample size; "unusual feature, then historical and data-quality context" ([r/VolatilityTrading](https://reddit.com/r/VolatilityTrading/comments/1tbricw/building_vol_analysis_toolfeedback_and_input)). The same thread asks for average single-share volatility, implied correlation and VIX beta.
- "99% of gex services are using made up data" ([r/options, July 2026](https://reddit.com/r/options/comments/1v8ky2e/gexx)).

## Free code worth using or checking against

| Library | Use | Licence |
|---|---|---|
| arch, statsmodels | Tests of our GARCH, HAR and long-memory models | Already used |
| [vollum](https://github.com/SrikarNarra16/vollum) | Implied volatility, forwards, SVI and SSVI, arbitrage checks, outcomes. Young, but says what it tests | BSD-3-Clause |
| [svi-py](https://github.com/marwinsteiner/pysvi) | SVI, SSVI, eSSVI, SABR behind one door, numba | MIT |
| [voltorch](https://github.com/savabs/voltorch) | Surfaces free of arbitrage from live Deribit chains; careful about what it claims | Apache-2.0 |
| jumpmodels | Jump model for states | Not read. Check before use |

Default: write the few hundred lines we need in numba and use these as test oracles, so no dependency is added.

## Not certain

- Our test used names that still trade and a range-based target. It is repeated on VOLARE's tick-based target before the default is final.
- Papers were mostly read as abstracts and extracts, not in full.
- NSE, Cboe and Deribit files were read from this machine; their terms for a paid product were not read. Before anything is sold, rights are checked and, as with French's files, the reader's own machine downloads them.
- India's file gives closing prices, not quotes, so strikes that hardly trade are noisy. The strikes that did trade gave sensible curves on the one day looked at.
- Bloomberg, Unusual Whales and the Chinese tools showed no price on the pages read.
- The three-month VIX in the inversion count starts in 2009, so 2008 is not in it.

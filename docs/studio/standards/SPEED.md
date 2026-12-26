# Speed

The owner's goal: every part of the app runs as fast as it can be made to, whatever the number of users. This covers every backend service and the frontend. Correctness comes first: a faster wrong number is a bug. How to state a measurement is in [CODE_STANDARDS.md](CODE_STANDARDS.md), section 11.

## The loop

1. **Measure** a realistic case (100 names, the full period), not a toy one. `cProfile` sorted by own time for the backend, the browser's performance metrics for the page.
2. **Take the largest cost first.** A part that is 10% of the time can never give back more than 10%.
3. **Remove work before speeding it up:** do not compute it twice, do not compute what nobody shows, do not load columns nobody reads.
4. **Compile what is left** with the tools below.
5. **Prove the numbers are the same** in a test against the old code: bit for bit, or a stated tolerance with the reason.
6. **Measure again and write it in the log below.** If the whole run is not faster, take the change out.

## Backend tools

| Work | Use | Avoid |
|---|---|---|
| Loops over days, simulation, statistics | Numba, `@njit(cache=True)`, over contiguous arrays | Python loops, `apply`, `iterrows` |
| Loading, joining and grouping tables | Polars, lazy, only the columns and dates needed | pandas for large tables |
| Matrix maths | NumPy and SciPy over whole arrays | Loops over cells, `inv` where `solve` will do |
| Rolling windows | Running sums or one compiled pass | Working out each window afresh |
| Many independent runs | Processes over all cores (`core/crew.py`) | Threads for Python code, which take turns |
| Several native libraries at once | One maths thread for each process, if measured to help | Processes that each start a thread per core |
| The same question again | A cache keyed by code, data version and settings | A cache that cannot tell when it is out of date |
| Web requests | Heavy work in jobs; many outside calls at once with async | Blocking the event loop |
| Large answers | Send only what the page draws; compress | Whole tables as JSON |

- `parallel=True` in Numba only where nothing else already uses the cores.
- `fastmath` stays off: it changes results and breaks missing values.
- 32-bit floats only for stored curves, never for sums.
- Numba compiles on first use. Keep `cache=True`, and count that first wait separately.
- `ta.py` must also run alone in the sandbox, with numpy only. Its compiled loops live in `core/fast.py`.

## Frontend tools

| Work | Use |
|---|---|
| Long tables | Draw only the rows in view |
| Thousands of points or lines | Canvas; WebGL when canvas is measured to be too slow |
| Heavy sums in the page | Do them on the server, or in a web worker |
| Repeated drawing | Keep props stable, memoise where a profile shows it helps |
| First load | Load a view when it is opened |
| Dragging and typing | Answer at once, send the request after a pause |

Judge the page on a production build. Development mode is slower.

## Another language

Rust, as one small module, only when a profile shows a compiled Numba function is still the largest cost. VectorBT PRO publishes both: the trade simulation is about even (0.93 to 1.19 times), Sharpe is 4.2 times and drawdown 2.9 times faster in Rust ([benchmarks](https://vectorbt.pro/features/performance/benchmarks)). The page stays in TypeScript.

## Order of work

Profile each before changing it. "Where to look" comes from reading or searching the code and is not yet measured unless it says so.

| Part | State | Where to look |
|---|---|---|
| Studio engine | Compiled | Per-setting cost on one name (measured, about 0.6 ms) |
| Studio indicators | `ema`, `rma`, `rsi`, `atr` compiled | `rank`, 11.8 ms on 100 names; `rsi` 8.7 ms; `highest` 8.1 ms (measured) |
| Studio sweep statistics | NumPy | `goals.measure` to Numba, for the 100,000 settings a minute target (O-140) |
| Optimise page | Measured in development mode | Table tab, 0.7 s |
| Studio validate | Shuffling and `sma` compiled; shuffled pasts are made and run on every core; Python children stay warm, 0.44 to 0.10 s a run | A Full run on 5,000 names, not yet measured |
| Studio portfolio, live | Not profiled | |
| Portfolio | Weights, simulation, lots, plan and resampling compiled; every page answers in 0.1 to 1.3 s on 8 holdings (measured) | Smallest expected shortfall, 13 ms a solve in HiGHS |
| Factors, Screener, Research, Volatility | Some Numba already, in `core/performance.py` or `core/stats.py` | `apply` and `iterrows` in `core` |
| ML, PCA, Macro, Options | No Numba | `apply` and `iterrows` in ML |
| Data loading | Not profiled | Columns read but not used |
| Other pages | Not profiled | |

## Log

Four shared cores, 2026-12-24. Times are single runs.

| What | Before | After | Same numbers |
|---|---|---|---|
| `ema(close, 50)`, 3,235 days by 100 names | 21.0 ms | 3.3 ms | Bit for bit, `test_studio_v3_ta.py` |
| Sweep of 100 settings, 100 names, under the profiler | 2.5 s | 1.4 s | From the line above |
| `goals.measure`, 2,400 days | 0.84 ms | 0.51 ms | Within 1e-8 on 400 random curves |
| Sweep of 20,000 settings, one name | not measured on one core | 17.5 s on four | Test compares one core with four |
| Quick validation, 100 names (`reordered`, `sma` compiled) | 19.7 s | 13.4 s with first compile | `sma` within 1e-13 of pandas, `test_studio_v3_ta.py` |
| Quick validation, 100 names, altered pasts on one core and on four | 15.0 s | 13.2 s | Every test's number equal |
| Quick validation, 100 names, shuffled pasts made on every core and indicators shared inside a past | 21.9 s | 9.2 s | Every p value equal |
| `cross above` on 3,235 days by 100 names | 1.18 ms | 0.48 ms | Equal on random and real prices |
| Backtest of a Python strategy, cost steps, start dates and survivors side by side | 4.0 s | 1.87 s | Every table and chart equal |
| Signals left behind, the day's volume average kept between random picks | 12.9 s | 0.49 s | Every pick equal |

Portfolio, four shared cores, 2026-12-25. Times are medians.

| What | Before | After | Same numbers |
|---|---|---|---|
| Least-risk weights, 8 holdings, least and most limits (cvxpy to a compiled kernel) | 7.0 ms | 0.006 ms | Within 1e-8, `test_portfolio_v2_math.py` |
| The same with group, borrowing or turnover limits (cvxpy to Clarabel called directly) | 7.0 ms | 0.38 ms | Same goal as cvxpy to 1e-5, for four sets of limits |
| Construct page with a group limit, every method on 14 unseen years | 15.4 s | 2.3 s | From the line above |
| Every page after the second pass, 115 cards, 11 holdings, 16 years | not there | 0.05 s (Rebalance) to 3.0 s (Backtest) | Backtest: rules for switching 0.8 s, random portfolios 0.6 s, luck 0.5 s |
| Factors: opening 1,500 names, 26 years of daily bars (read from parquet, then a ready copy as arrays) | 5.4 s | 0.1 s | `test_prices_are_kept_ready` |
| Factors: one factor built 216 ways (from day by day to change by change, prices gathered once) | 40 s | 1.3 s | Equal to the daily one to 1e-6, `test_quick_way_agrees_with_the_days` |
| Factors: crowding of 21 factors over 26 years (Python loops to Numba) | 3.0 s | 0.3 s | Every pair by hand, `test_average_link_holds_every_pair` |
| Factors pages, warm: Overview 0.8 s, Library 0.2 s, Factor 4.5 s, Exposure 2.2 s, Hidden factors 4.6 s | not there | | |
| Factors: one factor inside each of 11 sectors, and any other recipe (scores of a calendar worked out once for every recipe) | 5.5 s | 0.4 s | Equal |
| Factors: six risk models over 92 quarters (no inverse nobody reads, a Cholesky root in place of eigenvalues to see that a matrix is sound) | 16.8 s | 1.8 s | Equal, and every Portfolio estimate goes the same way |
| Factors: calm and wild states over 56 years (the filter to Numba; Volatility uses it too) | 9.4 s | 2.3 s | Within 1e-10 |
| Factors: loads tied to company figures (sums over months as one matrix product, each year from where the last ended) | 24 s | 0.4 s | Within 1e-5 |
| Factors pages, first opening on 1,500 names, prices warm: Overview, Library, Factor, Test, Exposure, Risk model, Combine, Hidden factors | 8.9, 1.8, 18.1, 5.0, 4.6, 21.3, 18.3, 6.6 s | 6.9, 1.9, 8.6, 4.6, 4.1, 6.9, 9.2, 7.0 s | From the lines above |
| The same pages opened again with nothing changed (answers kept until prices, files, settings or what the reader saved change) | 2.3, 0.5, 3.6, 2.7, 3.6, 17.5, 9.1, 2.4 s | Under 0.05 s | The same answer |
| Volatility: log-HAR of 1,500 names over 26 years, solved again every day at five horizons (running sums and one small solve a day in Numba, kept on disk) | not there | 16 s once, then read | Equal |
| Volatility and Factors: hidden Markov states (hmmlearn's steps in Numba, from its own starting point) | 1.4 s a fit of 4 states | 0.3 s | Equal to 3e-12 with the same number of steps |
| Volatility: Results soon (the next date of every company worked out at once) | 2.9 to 8.0 s | 0.13 s | Same dates |
| Volatility pages, first opening of a name nobody asked for: Overview, Screen, Name, Options, Events, Together, Size, Forecast | 1.3, 10.2, 0.3, 8.9, 0.7, 10.6, 10.7, 5.3 s | 1.1, 1.3, 0.2, 3.0, 0.4, 1.9, 3.1, 5.5 s | Pages warmed at the start, and the two lines above |
| The same pages opened again | | Under 0.05 s | The same answer |
| Factors: Test, the first idea after a start (the 35 factors it is compared with are kept on disk, by prices, files and code) | 9.6 s, 1,347 MB held | 3.3 s, 970 MB held | Bit for bit, factors and answer |
| Portfolio: bars of 5 names (asked for as the file writes them, so only their part of it is read) | 0.44 s | 0.03 s | Same rows |
| ML: bars of 5 names, the same way | 0.68 s | 0.06 s | Same rows |
| Charts: 78 Pine formulas over 2,000 daily bars (ours, compiled to JavaScript and run in a web worker) | not there | 0.42 s | 77 of 78 equal to PyneCore; one differs on the first bar only |
| Data: a picture of each column of all 8.2 million daily prices | 5.1 s | 0.85 s | Pictures from 200,000 rows evenly apart; counts, lowest and highest from all rows |

The whole app, four shared cores, 2026-12-26. Every page, study and read endpoint was run on the old and the new code and its answer compared: equal, or the same to 13 digits.

| What | Before | After | How |
|---|---|---|---|
| Backend memory after every read endpoint once | 3,101 MB | 1,769 MB | Polars reads files a piece at a time (`shared/prices.py`), and the data browser no longer holds the whole file |
| One line for each name over 8 million rows | 0.25 s, 779 MB | 0.12 s, 98 MB | The same setting |
| A look at a job, and a progress tick, with 800 jobs kept | 5.6 and 13.5 ms, more with every job | 0.01 and 0.02 ms, always | A small database in place of one file rewritten whole |
| Screener indicators at one past date, 400 names | 2.1 s | 0.6 s | Every name at once in Numba, and matrices filled in place without a pivot |
| Screener's list of features on the wire | 335 KB | 43 KB | Every reply is compressed; finished results are sent as they are kept |
| Script for a 3D surface | 4.6 MB | 1.6 MB | Plotly's 3D build |
| Every page | Hidden until its script ran, then 280 ms of fade, and rebuilt on each change of page | Shown at once and kept | The wrapper is gone |
| Mac: two calculations at once | The backend stopped | Both finish | Compiled loops that use every core take turns (`shared/cores.py`) |
| Screener Composite over 500 names, nothing kept yet, two cores each | 125.6 s | 40.0 s | From the lines above |
| Screener Valuation, 100 names, the same way | 11.4 s | 6.6 s | From the lines above |

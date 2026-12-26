# Research features

Everything the Research lab should do, with the research behind it and an honest check of what is there. One file. Written 2026-12-26 from about 115 searches and 80 pages read with TinyFish and Exa, all of the lab's engines, and our own tests run on them. **Nothing here is built yet: this is a list, not a report.** What people need every day, whatever they study, is its own part near the end: [Every day](#every-day-what-people-need-most).

- `[x]` works and was seen working in a browser, dark, light and at 390 px. `[ ]` is not finished. **Partly**, **Blocked**, **Later** and **Dropped** say why.
- This is the only Research tracker.
- **Top** marks what matters most.
- What an item needs: `[built]` no new data, and it starts from an engine or screen we have. `[prices]` our daily prices are enough. `[have]` files the Factors lab already loads (first-filed statements, published factors, 212 published signals, short interest, macro with release dates). `[free]` a new free download. `[paid]` needs bought data. `[upload]` the reader's own file. No mark: nothing new.

## The idea in one paragraph

Finding a pattern is now nearly free. A program can write a thousand papers. What is scarce is a result that someone else believes. So the lab does one job better than anyone: **take a claim about markets, test it the way the hardest referee would, count every try, and hand over a paper with the data and code that rebuild it.** Backtesting tools stop at a chart. Statistics packages stop at a number. The published protocol for this ([Assaying Anomalies](https://assayinganomalies.com/get-started/)) is excellent, covers only monthly US stock signals, and needs a data subscription, 70 to 80 GB of memory and about two hours on 16 cores for one signal.

## What the research says, in seventeen lines

1. **Published finance reproduces, then fades.** A program rebuilt the main result of 1,328 papers from the three top journals. 75% reproduce in their own years. After them, 42% do, and the effect is 0.45 of what was printed. The drop comes at the exact month the paper's data ends ([Muravyev 2026](https://dmurav.com/replications)).
2. **Most of what is left is small.** Across some 200 known signals, the middle one earned 48 basis points a month before 2006 among all stocks, and 7 since among all but the tiniest ([What Useful Alphas? 2026](https://arxiv.org/pdf/2607.06502)). Every result must show old against new and all against large.
3. **The bar is a t of 3, at least.** Harvey, Sancetta and Zhao get there without guessing how many tests the world has run, and ask for the chance that this one result is false ([NBER 34898, 2026](https://www.nber.org/papers/w34898)). Others read the same evidence more kindly ([Chen](https://arxiv.org/pdf/2204.10275)). We show both readings.
4. **Choices move the answer as much as luck does.** A portfolio sort has at least 14 decisions ([Walter, Weber and Weiss](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4164117)). One result is one draw.
5. **It is worse for natural experiments.** 324 papers, 62,409 sensible versions: 42% of main estimates could be rebuilt, and across versions 25% keep the sign with p below 0.10. Regression discontinuity holds better than difference in differences ([Gao and Xiao 2026](https://arxiv.org/pdf/2611.25184)).
6. **The real protocol tests a signal against its nearest relatives.** In the authors' own example a signal passes alone with t = 3.02 and has nothing left (t = -0.38) once its six closest known signals are allowed in ([sample report](https://assayinganomalies.com/report)).
7. **Machines make signals faster than anyone can judge them.** Some 30,000 mined signals leave 96 after the protocol ([NBER 33363](https://nber.org/system/files/working_papers/w33363/w33363.pdf)). In another study 9,656 machine hypotheses left 11 ([SignalLab](https://github.com/Chihche-Liew/signal-laboratory)). What made it honest was that the program could pick the idea and never the test.
8. **Ideas from the literature beat ideas from search.** Without papers to read, a language model's signals are about as good as luck ([Grounding Beats Evolution 2026](https://arxiv.org/html/2612.25399)).
9. **One wrong price column can invent a career.** Sorting on prices adjusted for later splits gave 14.80 points a year (t = 5.11); on the prices people saw, 4.59 (t = 1.26) ([test](https://xfinlink.com/blog/lookahead-bias-split-adjusted-prices-python)). A [second test](https://quantpedia.com/guardrails-make-the-researcher-what-an-ai-agent-got-right-and-wrong-replicating-nine-equity-anomalies) agrees. Ours does it too, below.
10. **The same mistake made the carbon premium.** With emissions dated when they were known, it is gone ([Robeco, via Quantpedia](https://quantpedia.com/the-illusion-of-the-carbon-premium/)).
11. **Modern estimators did not fix the error bars.** Callaway and Sant'Anna's method rejects far too often with few treated groups, as badly as the old one ([Karim and others 2026](https://arxiv.org/pdf/2602.12043)).
12. **More controls can make a model worse.** A control that is a result of both sides (a collider) bends the estimate while raising the fit ([López de Prado and Zoonekynd](https://rpc.cfainstitute.org/research/foundation/2025/causality-factor-investing)). The choice of controls needs a drawing, not a checkbox.
13. **"Not significant" is not "no effect".** Papers rarely say the smallest effect that would matter or whether they could have seen it ([van Rensburg 2026](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6872888)).
14. **Journals now run your code.** The Review of Financial Studies has a data editor who reruns it ([policy](https://sfs.org/review-of-financial-studies/code-sharing-policy/)); the Journal of Financial Economics asks for a full package too ([policy](https://jfinec.com/data-and-code-sharing-policy)). A quarter of 110 recent studies had coding errors, some while matching the printed numbers ([Brodeur and others, via CEPR](https://cepr.org/voxeu/columns/letting-ai-agents-write-econometric-code)).
15. **Funds want a memory.** Every idea ever tested, live or dead, with why, and how close the new one is to it ([notes on an alpha library](https://quantmemo.com/concepts/building-an-internal-alpha-library)). The output they want is a decision with its limits, not a Sharpe ratio ([write-up guide](https://halleytech.substack.com/p/quant-research-writeup-killing-ideas)).
16. **The free data for this is new and very good.** Returns and costs for 4,105,728 ways to build 179 signals, dead companies included, given away ([Tidy Finance 2026](https://huggingface.co/datasets/tidy-finance/factor-library)). Beyond its authors' [own demo](https://factors.tidy-finance.org) we found no tool that uses it.
17. **No one tool covers it.** Python spreads the methods over a dozen packages ([comparison](https://brycewang-stanford.github.io/StatsPAI/tasks/python-econometrics-libraries)); firms build their own because bought tools carry other people's assumptions ([Reddit](https://reddit.com/r/quant/comments/1uh6slv/how_much_of_your_quant_research_production_stack)).

## What we measured ourselves

Run on our own engines, 2026-12-26, on US names from the price file on the build machine (1,539 names, January 2000 to December 2026).

**Do our tests cry wolf?** 60 made-up signals with nothing in them, each slow-moving like a real one, on 300 names, each run through the whole report card. A fair test at the 5% setting fires about 3 times in 60.

| Test | Fired | Fair? |
|---|---|---|
| Slopes name by name (Fama-MacBeth) | 3% | Yes |
| Slopes, all rows together | 3% | Yes |
| Spanning by known factors | 3% | Yes |
| Groups rise in order | 2% | Yes, a little shy |
| Drop after publication | 2% | Yes, a little shy |
| Market states: three tests | 2% to 3% | Yes |
| A break in time | 7% | Yes |
| Two-pass model fit | **20%** | No |
| **Joint alpha test (GRS)** | **100%** | **No. 60 of 60** |

**Why the joint test always fires.** Not its formula. On returns rebuilt with no alpha it fires 4% of the time, as it should. The 300 names earn 0.40% a month that no model explains, **with no signal at all**, The test is reporting our list of names. The main cause is that nearly all of them survived; equal weights play a part we have not separated.

| The same mistake, three more ways | Result |
|---|---|
| Names whose history has ended, out of 1,539 | 2 |
| The 400 longest histories, equal weights, against the market, 2001 to 2026 | 15.8% a year against 10.1% |
| Buying shares that look cheap on the adjusted price, a column that knows every later split | 1.97% a month, t = 9.1 |

**What the report card says about noise.** Its placebo page gave 59 of 60 empty signals an amber, "some placebos fail", and one a red. The grade did better: all 60 got a D or an F.

**What the causal page says when nothing happened.** 60 random firms and dates, then 60 random groups of ten, 120 names. There is nothing to find, so 5% is the fair answer.

| Method | One firm treated | Ten firms treated |
|---|---|---|
| Two-way fixed effects | **85%** "significant" | 8% |
| Callaway and Sant'Anna | **87%** | 10% |
| Gardner two-stage | **85%** | 8% |
| Random firms as placebos (already on the page, lower down) | 2% | 3% |

With one treated firm, which is what most people will try first, three of the four headline methods are wrong six times out of seven. The fourth was right all along and is not the one that leads. Newer estimators did not help, as the literature says. Sun and Abraham's returned no t-value in any of the 120 runs.

## Honest review of what is there

About 7,900 lines of engines, 5,000 of screens, seven pages. It is a better base than most paid tools have. It is not yet something to put a name to.

**Strong, keep and build on**

- The formula language is safe (a closed list of functions, no `eval`), refuses future data in the formula, and drives every test from one signal.
- Fama-MacBeth, spanning, double sorts, two-pass with both corrections, robust regression discontinuity, instruments with Anderson-Rubin, and four kinds of synthetic control run on real libraries, not imitations.
- A sealed holdout, plans written before the test, a ledger of tries, links to share, tables in LaTeX, Markdown and PDF. No rival has all of these in one place.
- The tests on one signal behave: slopes, spanning, rising groups, breaks and market states cry wolf 2% to 7% of the time on random signals, close to the 5% they promise.
- One shared panel for all tests makes a full report card fast.

**Wrong today**

- The main alpha test answers a question nobody asked: whether this list of names is lucky (table above).
- A company's size is its adjusted price times its share count. The adjusted price has every later dividend taken out, so past sizes are too small: Coca-Cola's January 2005 price reads $10.75. If the file keeps share counts as they were filed, splits make it far worse, up to ten times for a 10 for 1 split, and a split also looks like new shares being issued. Nothing in the code handles either. Size, value and weights by size inherit it. Statements are not on this machine, so the split half is read from the code, not seen.
- "Alpha" as the thing explained uses one beta at a time where five factors are related. That is not a five-factor alpha.
- One treated firm gets clustered error bars, which mean nothing there. On our example the old estimator said t = -9.6, the new one t = +6.9, and the placebo said p = 0.48.
- Synthetic control ranks its answer against placebos made by a different, faster estimator. The rank only means something when both are made the same way.
- The difference between market states is judged with a Chow test that assumes independent errors. On momentum it said p = 0.0000000007 where the correct test beside it said t = -1.15, and the wrong one is the headline.
- A share of the "placebo passed" count can never fail: the flipped signal is the same test in a mirror.

**Only sounds good**

- "Power" is worked out from the result itself. That is a known fallacy: it says nothing the p-value did not.
- The letter grade averages unrelated scores, so a fatal flaw can be hidden by good marks elsewhere.
- "Following the Novy-Marx and Velikov protocol" is five short steps. The real one is about twenty exhibits.
- Decay half-lives are fitted to overlapping averages. One gave 1.5 months, with no band.
- "Novelty" compares with 13 built-in signals; 212 published ones are already on disk in the Factors lab.
- "Largest coverage first" sounds neutral. It picks the names that lasted longest, which is the strongest survivor filter there is.
- Three of the warnings light up on 80 to 100 of every 100 random signals, so they warn of nothing.

**On the screens**

- Before a run, a page is a stack of empty boxes. The first thing seen should be a question, a claim or a past answer.
- "Canonical tests", "Placebo suite", "Diagnostics" are our words for methods. A reader arrives with a question.
- A tagline sits under every title, the same shortcut list fills the right side of three pages, and the anomaly table runs under the edge of its card at 1440 px. On a phone the tagline of Signal takes nine lines and its main button runs off the screen.
- 33 outputs under one heading come with no order of importance.

## Pages

| Page | Question | The one exhibit that answers it | Beside it |
|---|---|---|---|
| Overview | What am I working on, and what is settled? | Claims with their state: idea, planned, tested, stands, failed | Tries spent, what changed, reports due |
| Question | What am I claiming, and how should it be tested? | The claim in one sentence with the design that fits it | Smallest effect that could be seen, close papers, plan to sign |
| Signal | What exactly is measured, and when was it known? | The value across names and through time | Formula, coverage, copies, leak check |
| Proof | Does it pay, and is it new? | What is left after its closest known relatives | Sorts, slopes, models, costs, large against small, old against new |
| Robustness | Would other choices say the same? | Every sensible version, ordered, with yours marked | Which choice matters, fake signals, market states, halves |
| Events | What happened around these dates? | Average path around the event, with its band | Seven tests, long run, by group, one firm alone |
| Causal | Did this cause that? | Treated against what would have happened | Assumption checks, placebos, how wrong it could be |
| Time | Does this predict that, or move with it? | Forecast against the plain average, on unseen months | Breaks, response to a shock, long-run link |
| Literature | What is already known, and does it still hold? | Published effect against ours, then after publication | Closest signals, replications, clusters |
| Paper | Can someone else check it? | The paper, each number linked to the run that made it | Tables, figures, package, plan and what changed from it |
| Data | Is my data right? | The table with its faults marked | Clean, join, first table, shelf of ready data |
| Notebook | Can I just try something? | Cells that already have the data | Any test in the lab, charts to the paper |

Report card becomes the top of Proof. Pricing tests, Decay and Novelty go inside Proof and Literature. Literature is also the library: reading, highlights and notes. Paper is the writing room. Regression in three clicks sits on Data. Twelve pages, four groups in the menu: **Work** (Overview, Literature, Data, Notebook), **Ask** (Question, Signal), **Test** (Proof, Robustness, Events, Causal, Time), **Write** (Paper).

## Who does what, so nothing is built twice

| Job | Owner | Research does |
|---|---|---|
| Building, comparing and following factors; costs on a factor; risk model | Factors | Takes a factor from there and proves or breaks it. Reads the same files and the same builder |
| First-filed statements, published factors, 212 signals, macro with release dates, short interest | Factors (`backend/data/factor_files`) | Reads them, never downloads twice |
| Backtest with fills and money, deflated Sharpe, overfitting checks | Studio | Sends rules, reads results |
| Learned models, tuning | ML | Sends features, takes predictions as a signal and tests them |
| Volatility forecasts and scoring | Volatility | Uses them as inputs |
| Market states | `services/shared/regimes.py` | Reads them |
| Saved lists of names | Screener | Reads them |
| Count of tries, sealed data, signed plans, papers | **Research** | Owns them for every lab |

The line between Factors and Research: **Factors answers "how has this factor done?" in seconds. Research answers "would a hostile referee believe it?" and leaves a paper.**

## Where it stands

| Area | Items | Top | Later or dropped |
|---|---|---|---|
| Fix first | 33 | 13 | 0 |
| Data | 24 | 8 | 0 |
| Question | 12 | 7 | 0 |
| Signal | 18 | 5 | 0 |
| Proof | 26 | 13 | 0 |
| Count of tries | 14 | 7 | 0 |
| Robustness | 19 | 6 | 0 |
| Events | 18 | 5 | 0 |
| Causal | 22 | 7 | 0 |
| Time | 22 | 6 | 0 |
| Models | 13 | 2 | 1 |
| Other markets | 7 | 0 | 0 |
| Text and filings | 6 | 1 | 0 |
| Literature | 10 | 3 | 0 |
| Paper | 18 | 8 | 0 |
| Every page | 16 | 6 | 0 |
| Agents, later | 5 | 0 | 5 |
| Checks before anything is called done | 12 | 5 | 0 |
| Left out, blocked or for later | 9 | 0 | 9 |
| Every day | 88 | 38 | 0 |
| **Total** | 392 | 140 | 15 |

Nothing is ticked. 377 to build.

## Order of work

1. **Fix first**, with the empty-signal and known-effect checks running beside it. No new screen before the numbers hold.
2. **Data**: the price as traded, true size, the Factors files read directly, names by date. Most other items stand on this.
3. **Signal and Proof** on the published signals, with the survivor-free library beside our own names. This is the heart, and the first thing to show anyone.
4. **Count of tries and Robustness**, since both read what Proof produces.
5. **Question and Overview**: easy to build once the tests they lead to are right.
6. **Paper**: live exhibits, package, clean rerun, hostile referee.
7. **Events, then Causal.** Events first: more people ask that question, and it needs less.
8. **Time**, then **Models**, then **Literature** beyond the shelf.
9. **Text, other markets, agents.**

10. **Every day** runs beside this from step 3, in the order of its own ten: project and files, data desk, regression in three clicks and the linked table first, since the tests need them; then library, writing and notebook.

If only a third is ever built, it should be 1 to 4 and the package from 6. We found nobody selling that.

## Fix first: numbers that are wrong or mislead today

- [ ] RE-1 **Top** `[built]` Company size uses the price as traded with the shares of that day. Today it uses a price with later dividends and splits taken out (`ml_v2/core/alpha.py:72` too; `core/panel.py:126`, `causal.py:114`, `signal_service.py:94`, `synthetic.py:349`)
- [ ] RE-2 **Top** `[built]` The price as traded is stored beside the adjusted one. Any rule on a price level (price, distance from a high, a $5 floor) uses the traded price; returns use the adjusted one
- [ ] RE-3 **Top** `[built]` The joint alpha test (GRS) and the two-pass test say how much of the alpha belongs to the list of names and how much to the signal. Shown first: what this list earned that no model explains
- [ ] RE-4 **Top** `[built]` Both tests take returns over cash, as their own notes say (`canonical.py:46`)
- [ ] RE-5 **Top** `[built]` Alpha as the thing explained comes from one regression on all factors together, with betas from earlier months only
- [ ] RE-6 **Top** `[built]` One or few treated firms: no clustered error bar at all. Random-date and random-firm tests lead, with the reason in one line. On random firms the three headline methods are "significant" 85% of the time. Few groups: cluster jackknife, for the old estimator and for Callaway and Sant'Anna
- [ ] RE-7 **Top** `[built]` When two estimators disagree in sign, the page says the design has failed, not which one to like
- [ ] RE-8 **Top** `[built]` Synthetic control: the treated firm and every placebo go through the same estimator, and leave-one-out too, fast enough to check itself on 1,000 random firms (`synthetic.py:235`)
- [ ] RE-9 **Top** `[built]` Difference between market states: the date-clustered interaction leads. The Chow test with independent errors goes
- [ ] RE-10 **Top** `[built]` The placebo verdict gives noise a red. Today it gave 59 of 60 random signals an amber. The flipped-signal test, which cannot fail, stops counting
- [ ] RE-11 **Top** `[built]` "Power" goes. In its place, the smallest effect this sample could have found, worked out before the result is shown
- [ ] RE-12 **Top** `[built]` The letter grade goes. A verdict names the first gate that failed and the exhibit that shows it
- [ ] RE-13 **Top** `[built]` "Protocol" is only said of the full protocol (see Proof)
- [ ] RE-14 `[built]` A liquidity or price floor uses each month's own values, not today's (`universes.py:144`)
- [ ] RE-15 `[built]` The default list of names is the largest or most traded **at each date**, not the ones with the longest history
- [ ] RE-16 `[built]` Sectors carry a date, or the result says today's sectors were used
- [ ] RE-17 `[built]` Share issuance and turnover correct for splits. **Check** first how the owner's file stores share counts
- [ ] RE-18 `[built]` Decay is measured on returns that do not overlap, with bands on the half-life, and "cannot tell" when the band is wider than the sample
- [ ] RE-19 `[built]` The date others are said to have found the signal is only shown when the break test passes
- [ ] RE-20 `[built]` Break tests use error bars that allow for memory (Andrews with HAC, Bai and Perron), with bootstrap values that can never be exactly zero
- [ ] RE-21 `[built]` The joint test over many versions shuffles whole histories between names, so a slow signal stays slow, and uses all versions, not the first 40
- [ ] RE-22 `[built]` Model scores (AIC, BIC) are compared only on the same rows
- [ ] RE-23 `[built]` Fixed-effects against random-effects: the robust form (Mundlak), not Hausman on an absolute value
- [ ] RE-24 `[built]` Warnings are judged by what they would change. Fat tails in returns are a fact, not a flag
- [ ] RE-25 `[built]` A treated firm "fits well" when it fits on months held back, not when its error is small against a rising line (`synthetic.py`, fit quality)
- [ ] RE-26 `[built]` Sun and Abraham's estimator returns its t-value. It returned none in 120 runs
- [ ] RE-27 `[built]` Missing months in synthetic control are missing, not zero
- [ ] RE-28 `[built]` An error type the table cannot use is refused. Today a clustered choice on a Fama-MacBeth column quietly gives Newey-West
- [ ] RE-29 `[built]` Effects are shown in points a year for a normal difference between names, beside the raw slope
- [ ] RE-30 `[built]` A ratio between two numbers of different sign is not printed
- [ ] RE-31 `[built]` The ledger counts tries of an idea, not every click, and reads results by name, not by the label on a card
- [ ] RE-32 `[built]` Crisis and split dates come from the one shared calendar and can be changed
- [ ] RE-33 `[built]` Every test is run on 1,000 made-up signals with nothing in them, and on made-up signals with a known effect. The pass rates are on a page anyone can open (see Checks)

## Data

- [ ] RE-34 **Top** `[have]` One reader for everything the Factors lab has on disk: statements as first filed, 212 published signals, factor sets, macro by release date, short interest
- [ ] RE-35 **Top** `[free]` **Four million versions of 179 known signals**, monthly returns 1960 to 2024 and trading costs from 1994, built from the full US data with the dead names in, given away as CC0 ([Tidy Finance Factor Library](https://huggingface.co/datasets/tidy-finance/factor-library)). It gives us a survivor-free record of every known signal, its range over all choices, and its costs, without buying data. Read by signal, never the whole set
- [ ] RE-36 **Top** `[free]` S&P 500 with every past member priced each day since 1970, including the ones that vanished, by its author's account ([sp500-data](https://github.com/Johnbrick123/sp500-data)). This is the first free list we found without survivors only. **Check first**: it states no licence and its early prices come from CRSP, so it may be read on the reader's machine at most, never shipped, until that is clear
- [ ] RE-37 **Top** `[free]` Who was in the S&P 500 on each date, from a source that can be used freely, joined to our own prices, with the share of members we cannot price printed on every result
- [ ] RE-38 **Top** `[upload]` The reader's own licensed file (CRSP, Compustat, Sharadar, Norgate, a bank's own) read in place, with its columns mapped once
- [ ] RE-39 **Top** `[prices]` A size for the survivor problem on every result: what the same names earned with no signal at all, against the market
- [ ] RE-40 `[paid]` US prices with delisted names. Sharadar was quoted near $30 a month, HistoricalData.net $299 once. The owner decides; nothing waits for it
- [ ] RE-41 `[prices]` Return on delisting: the filed one where known, else a stated guess (-30% for failures is the usual one), with the result under both
- [ ] RE-42 `[have]` New York Stock Exchange breakpoints from Ken French's file, so small names do not set the groups
- [ ] RE-43 `[free]` What companies announced and when (8-K items with the time accepted), 2001 on, for events
- [ ] RE-44 `[free]` Trades by insiders, from the SEC's quarterly sets
- [ ] RE-45 `[free]` Trades by members of Congress, public contracts, lobbying, daily short volume, patents ([market-trackers-data](https://github.com/LuxAlgo/market-trackers-data), offered as CC0). Dated by when they became public
- [ ] RE-46 `[free]` Corporate bonds: 108 factors since 1973 and a panel ([Open Bond Asset Pricing](https://openbondassetpricing.com/data)). **Check** its terms and that it is still changing
- [ ] RE-47 `[free]` Macro series as first printed and as later revised (FRED-MD and ALFRED)
- [ ] RE-48 `[free]` 46 predictors of the whole market since 1926 (Goyal, Welch and Zafirov)
- [ ] RE-49 `[prices]` Bid-ask spread of each name each month from daily high, low, open and close, by the best published method (EDGE), with three older ones to compare
- [ ] RE-50 `[prices]` Other measures of trading ease: Amihud, Roll, Corwin-Schultz, Abdi-Ranaldo, zero-return days, turnover
- [ ] RE-51 `[prices]` Overnight and daytime returns kept apart
- [ ] RE-52 **Top** Every value knows when it was known. A test asks for data "as of" a date and cannot be given anything later
- [ ] RE-53 **Top** Each run keeps the fingerprint of the data it used. When data changes, old results are marked and can be run again to show what moved. Data vendors rewrite the past: one moved 9.62% of all monthly returns in 2025 ([Schwarz, Walter and Weiss](https://doi.org/10.1017/s0022109026102774))
- [ ] RE-54 A page for each file: where it is from, its dates, its holes, its rights, who uses it
- [ ] RE-55 `[upload]` Any table by name and date, or by date alone, in CSV, Excel, Stata, SAS or Parquet. Dates and names recognised, problems listed row by row
- [ ] RE-56 `[upload]` Link names across files: ticker with dates, company number at the SEC, name with a likeness score and the doubtful ones listed for a yes or no
- [ ] RE-57 Missing values: how many, whose, and whether being missing predicts returns by itself. Leave out, middle of the sector, or filled by a model of the other signals (Bryzgalova and others), always shown side by side

## Question: say it before testing it

- [ ] RE-58 **Top** The claim in one sentence with blanks: **what**, in **which names**, over **which horizon**, **after taking out what**, and what would show it is wrong. The rest of the lab reads its settings from it
- [ ] RE-59 **Top** The right test from a few plain questions (one series or many names, a date or a value, who was treated, was it random, how many), with the reason and what would be needed for a stronger one
- [ ] RE-60 **Top** Can it be seen at all? The smallest effect this many months and names could find at t = 2 and t = 3, drawn before any result
- [ ] RE-61 **Top** The smallest effect that would matter, set by the reader. Results then read "matters", "too small to matter" or "cannot tell"
- [ ] RE-62 **Top** Has it been done? Closest published signals and papers, with what happened after publication
- [ ] RE-63 Why should it exist: risk, mistake, or a rule someone must follow, who loses, and why they go on. Each answer sets what else must be true, and those become tests
- [ ] RE-64 **Top** Draw the causes: names and arrows on a small canvas. It says which controls are needed, which must stay out (results of both sides), and what the drawing itself predicts and can be checked
- [ ] RE-65 **Top** A plan to sign before looking: claim, data, main test, versions, what counts as failure. Locked, dated, with a fingerprint
- [ ] RE-66 Changes from the plan are kept as a list with reasons, not forbidden
- [ ] RE-67 Export the plan in the layout of the AEA registry and OSF
- [ ] RE-68 Start from a paper: its claim, sample, formula and main number typed or taken from our list, ready to rebuild
- [ ] RE-69 Quick looks ("how often did it rise after five down days?") answered in one card with its count, base rate and band, and counted as a try

## Signal: what is measured, and when

- [ ] RE-70 **Top** `[built]` Daily, weekly and monthly formulas in one language, the one Factors and Studio already share. The lab's own monthly one goes
- [ ] RE-71 **Top** `[prices]` Form on any day, wait any number of days, hold any length, with overlapping books (Jegadeesh and Titman), so that the day chosen does not decide the result
- [ ] RE-72 **Top** `[built]` Leak test: change every price and figure after a date, compute again, and nothing before it may move. It checks the formula and the lab's own code
- [ ] RE-73 **Top** `[built]` The second leak test: figures use the day they were filed, plus a delay the reader sets, and the first number, not the corrected one
- [ ] RE-74 **Top** `[have]` 212 published signals ready to load from their authors' own values, beside our 56 formulas. A formula of ours that agrees less than 0.9 with the original says so
- [ ] RE-75 `[built]` Coverage by month: share of names and share of market value with a value
- [ ] RE-76 `[built]` Spread of the values through time (5th to 95th), so a change of meaning or a break in the data is seen
- [ ] RE-77 `[prices]` How slow it is: how much of today's order is left after 1, 3, 6, 12, 36 and 60 months
- [ ] RE-78 `[have]` What it is made of: how much other signals explain it, and the ten it is closest to
- [ ] RE-79 `[built]` Every step in the open and in order: raw, missing, trimmed, scaled, taken out. Turn one off and see the result move
- [ ] RE-80 `[prices]` Beta four ways: plain monthly, daily with recent days counting more, shrunk, and Welch's with extreme days cut, with which one best says next year's
- [ ] RE-81 `[prices]` Own swings from daily returns against 3, 4 or 5 factors, fitted once per window
- [ ] RE-82 `[prices]` Higher moments: skew, tails, downside, co-skewness, worst days, lottery measure
- [ ] RE-83 `[prices]` From other names: leaders and followers, sector neighbours, names that move alike
- [ ] RE-84 `[upload]` A score made elsewhere (a model, a survey, an analyst), with the date each value was known
- [ ] RE-85 `[built]` Two or more signals: which one carries the other, by joint slopes, double sorts and the best mix
- [ ] RE-86 `[built]` A signal in words becomes a formula to read and change, with the reader's own AI plan. The formula is what runs
- [ ] RE-87 `[built]` Versions of a signal kept with what changed. Each is a try

## Proof: does it pay, and is it new?

The full Assaying Anomalies protocol, on whatever names the reader has, and with what it leaves out. Their code is MIT, so parts of it can be used with the notice kept.

- [ ] RE-88 **Top** `[built]` One button, one report, in the order a referee reads. Each exhibit says in a line what it shows. The first gate that fails is at the top
- [ ] RE-89 **Top** `[prices]` Four numbers first, always: all names and large ones, before 2006 and since. This one table settles most claims
- [ ] RE-90 **Top** `[prices]` Five groups weighted by value with exchange breakpoints: return, five alphas, slopes, number and size of names in each
- [ ] RE-91 **Top** `[prices]` The spread built five ways (weights, breakpoints, groups), before and after costs
- [ ] RE-92 **Top** `[prices]` Costs from each name's own spread, not 10 points for all
- [ ] RE-93 **Top** `[prices]` What it adds after costs to someone who already trades the known factors at cost (generalised alpha)
- [ ] RE-94 **Top** `[prices]` Inside each size group: five by five, with the return and share of market value in each
- [ ] RE-95 **Top** `[have]` Its place among the 212: return, Sharpe, alpha before and after costs, as a mark on their spread
- [ ] RE-96 **Top** `[have]` Against each of the 212 one at a time: is anything left, by slope, by spanning, by sorting within
- [ ] RE-97 **Top** `[have]` Against its six closest together. This is where most signals die
- [ ] RE-98 **Top** `[have]` Does the best mix of all known signals get better with it, on months not used to make the mix? Six ways to mix
- [ ] RE-99 **Top** `[free]` When the reader's names are survivors, the same test on the closest known signal from the survivor-free library, beside it. The gap is the size of the problem
- [ ] RE-100 `[built]` Slopes name by name each month (Fama-MacBeth), plain and weighted by size, with and without the tiniest
- [ ] RE-101 `[built]` Many controls at once, chosen by the data without bias (double-selection lasso, Feng, Giglio and Xiu)
- [ ] RE-102 `[built]` Do the groups rise in order? Patton and Timmermann, and where the return comes from: long side, short side, middle
- [ ] RE-103 `[prices]` The shape: straight, curved, or only in the ends, with a fitted curve and its band. A line is not assumed
- [ ] RE-104 `[prices]` Up to 60 months after forming: does the gain stay, or come back? Coming back means price pressure or mistake, staying means news
- [ ] RE-105 `[prices]` When it is earned: overnight or in the day, near statements, in January, at month end
- [ ] RE-106 `[prices]` Risk or mistake: does it pay in bad times, load on a factor, live in hard-to-trade names, shrink with attention
- [ ] RE-107 `[have]` Hard to sell short: the result without names that cost much to borrow, using short interest as the free stand-in. Two thirds of the option signals' power goes with them ([Muravyev, Pearson and Pollet](https://sciencedirect.com/science/article/pii/S0304405X25001618))
- [ ] RE-108 `[prices]` How much money it can hold, by size of name
- [ ] RE-109 `[built]` Without the best month, the best year, the best ten names, one sector at a time
- [ ] RE-110 `[have]` The same signal in the other countries of Global Factor Data (71 in the file) and in India, where a published version exists. The best second opinion there is
- [ ] RE-111 `[prices]` From today on: a frozen signal scored only on days that had not happened, by the same clock Factors uses
- [ ] RE-112 `[built]` Before and after the paper, the sample and a rule change, with the test for a real drop
- [ ] RE-113 **Top** `[built]` The verdict in words with its three reasons: stands, too weak to tell, known under another name, gone after costs, gone since 2006, or an artefact of the data

## Count of tries

- [ ] RE-114 **Top** `[built]` Every try is kept with its claim, settings, data and result. Nothing can be removed; it can be marked "check", "control" or "mistake" with a reason
- [ ] RE-115 **Top** `[built]` Tries that are nearly the same count as part of one (how many independent ideas these really are)
- [ ] RE-116 **Top** `[built]` The chance that this result is false (local false discovery rate), under a hopeful, a middle and a hostile starting belief, side by side
- [ ] RE-117 **Top** `[built]` What the number shrinks to: the best guess of the true effect once luck is taken out
- [ ] RE-118 `[built]` The bar now, for this idea: t of 3 at least, higher with the tries in this project, and which rule set it
- [ ] RE-119 `[built]` Corrections to choose from: Bonferroni, Holm, Benjamini-Hochberg, Benjamini-Yekutieli, Storey, Romano-Wolf step-down, reality check, SPA. With one line on which fits
- [ ] RE-120 **Top** `[built]` Looking every month without cheating: evidence that stays valid however often it is read (e-values, [Liu 2026](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7357270))
- [ ] RE-121 `[built]` Missed findings too: what the bar costs in true ones, and the right bar when missing one costs more
- [ ] RE-122 `[built]` The Sharpe ratio done right: error with skew, tails and memory, length needed, chance of beating a named level, tries taken off
- [ ] RE-123 `[built]` Is my pile of results honest? The spread of all t-values in a project, with a jump at 1.96 marked
- [ ] RE-124 **Top** `[built]` Sealed data: opened once, for one signed claim, and it says how small an effect the sealed part can see at all. One year sees very little
- [ ] RE-125 `[built]` Studio, Factors, ML and Screener add to the same count, each kept apart and labelled
- [ ] RE-126 **Top** `[built]` The library: every idea ever tested, live or dead, why it died, what it is close to, who tried it. Search it before starting
- [ ] RE-127 `[built]` "Tried before" appears while typing a formula that matches an old one

## Robustness

- [ ] RE-128 **Top** `[built]` All sensible versions, not one at a time: names, dates, breakpoints, groups, weights, trimming, delay, holding, controls, errors, costs. The 14 decisions of Walter, Weber and Weiss as the start list
- [ ] RE-129 **Top** `[built]` One picture: versions in order, yours marked, the published one marked, choices under it. Pick any point to open that version
- [ ] RE-130 **Top** `[free]` Is this wide or narrow? The spread of the reader's versions beside the spread of 179 known signals over up to 23,040 versions each, and beside the original, the JKP and the Hou-Xue-Zhang version of the closest one
- [ ] RE-131 **Top** `[built]` The middle answer, the share with the same sign, the share past t = 2 and 3, and the spread caused by choices beside the spread caused by luck
- [ ] RE-132 **Top** `[built]` Which choice matters most, in points a year, with how choices act together (a tree, not only one by one)
- [ ] RE-133 `[built]` Versions that do not test the same claim are kept apart. A control the drawing forbids is a different question, not a robustness check ([Okubo 2026](https://arxiv.org/abs/2609.16618))
- [ ] RE-134 `[built]` Versions weighted by how reasonable the reader says they are, fixed before looking
- [ ] RE-135 `[built]` A joint test that the whole set beats chance, on signals that keep their own memory
- [ ] RE-136 **Top** `[built]` Fake signals: random ones with the same memory, sector and size, 1,000 of them, and where the real one falls
- [ ] RE-137 `[built]` Fake dates, fake names, wrong lag, a result known before the cause
- [ ] RE-138 `[built]` Halves, decades, rolling and growing windows, with bands that allow for looking many times
- [ ] RE-139 `[built]` Market states from the shared store, known at the time, and states the reader draws on a chart
- [ ] RE-140 `[built]` States of the economy: rates up or down, inflation, recession, fear, funding, each as it was first published
- [ ] RE-141 `[built]` Fit on one half of names, test on the other. Names in the same sector stay together
- [ ] RE-142 `[built]` Drop one year, one sector, one name, one month at a time, and the few points that hold the result up
- [ ] RE-143 `[built]` Error bars side by side: plain, White, Newey-West, by name, by date, both, Driscoll-Kraay, wild bootstrap, near neighbours in size or industry (Conley). The widest sensible one leads
- [ ] RE-144 `[built]` Resampling: whole months, blocks, stationary, names and months together
- [ ] RE-145 `[built]` How strong a hidden cause would have to be to undo it, against the ones we know (Cinelli and Hazlett; Oster)
- [ ] RE-146 `[built]` Breakdown point: how far an assumption can be bent before the answer is gone, for each one

## Events

- [ ] RE-147 **Top** `[built]` One firm, one date. The commonest question, refused today. Judged by its own quiet days and by the same day at similar firms
- [ ] RE-148 **Top** `[built]` Many firms, many dates: average and total path with a band, day by day
- [ ] RE-149 **Top** `[built]` The tests as a set with which to trust: t, Patell, BMP, Kolari-Pynnönen for shared dates, sign, generalised sign, rank, generalised rank, wild bootstrap
- [ ] RE-150 **Top** `[built]` What is normal: market, sector, 3 to 6 factors, matched firms, a synthetic twin, or the mean, compared on quiet days
- [ ] RE-151 **Top** `[free]` Pick events without a file: earnings, 8-K items (new boss, loss of auditor, deal, default, restated accounts), index changes, splits, dividends, large moves, insider buys
- [ ] RE-152 `[have]` Rate decisions, inflation and job days, with the surprise where a forecast exists
- [ ] RE-153 `[built]` The exact minute it became public. News after the close belongs to the next day
- [ ] RE-154 `[built]` Other things on the same days: flagged, and the result without them
- [ ] RE-155 `[built]` Firms hit on the same day are not separate proofs. The count of independent dates is shown
- [ ] RE-156 `[built]` Long run, one to five years: buy and hold against matched firms with the skew handled, and the calendar-time way. When they disagree, it says so
- [ ] RE-157 `[built]` Not only price: volume, spread, swings, turnover, short interest around the date
- [ ] RE-158 `[built]` Why some moved more: the size of the move explained by the firm's traits, with the right error bars
- [ ] RE-159 `[built]` Split by group, by first and repeat, by decade
- [ ] RE-160 `[built]` Did it leak? Moves before the date
- [ ] RE-161 `[upload]` Inside the day: minute bars around the time, with the day's usual shape taken out
- [ ] RE-162 `[prices]` Many events a name can have, overlapping, as a panel regression
- [ ] RE-163 `[built]` A gallery of all single events behind the average, sorted, each one opens the chart in Studio
- [ ] RE-164 `[prices]` What could be seen: the smallest move this many events could find

## Causal

- [ ] RE-165 **Top** `[built]` Before anything: who was treated, when, against whom, and how many. The page refuses a design that cannot work and says what would
- [ ] RE-166 **Top** `[built]` Difference in differences, new kind first: Callaway-Sant'Anna, Sun-Abraham, Borusyak-Jaravel-Spiess, Gardner, stacked, local projections, de Chaisemartin-D'Haultfoeuille. The old two-way version is shown only to explain a difference
- [ ] RE-167 **Top** `[built]` Honest pre-trends: not "the test passed" but how large a drift could hide, and the answer if the drift went on (Roth; Rambachan and Roth)
- [ ] RE-168 **Top** `[built]` Few treated: random assignment tests, cluster jackknife, wild bootstrap, with how many ways there were to assign
- [ ] RE-169 `[built]` Treatment in amounts, that turns on and off, or that hits everyone by different doses
- [ ] RE-170 `[built]` The groups made comparable first: matching, weights, entropy balance, doubly robust, with balance shown before and after
- [ ] RE-171 `[built]` Spillover: rivals and suppliers of the treated are not a clean control. Shown apart
- [ ] RE-172 **Top** `[built]` Synthetic control family: classic, ridge-corrected, demeaned, synthetic difference in differences, matrix completion, with prediction ranges (Cattaneo, Feng and Titiunik) and fit on months held back
- [ ] RE-173 `[built]` On returns, not on prices added up, with both shown. Long price paths fit anything
- [ ] RE-174 **Top** `[built]` Regression discontinuity: robust ranges, picture with bins, density test, other cut-offs, a hole at the line, other widths, balance at the line, discrete scores
- [ ] RE-175 `[have]` The Russell 1000 and 2000 line and other index rules, with what has been shown to go wrong with each (the size the index maker uses is not the size we see, [Wei and Young](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2780660))
- [ ] RE-176 `[built]` Kinks and bunching at a line
- [ ] RE-177 **Top** `[built]` Instruments: the effective first-stage F, ranges that hold when the instrument is weak (Anderson-Rubin, tF), whom it speaks for, and the plain regression beside it
- [ ] RE-178 `[built]` Built-up instruments: shift-share with its own error bars and the shares that matter, judge leniency, heteroskedasticity
- [ ] RE-179 `[built]` Double machine learning for many controls, with cross-fitting and the answer under several learners
- [ ] RE-180 `[built]` Who reacts most: causal forest and best split, tested on names held back
- [ ] RE-181 `[built]` Through what: how much of the effect goes through a named middle step, with what must be assumed
- [ ] RE-182 `[built]` When the answer is only a range: bounds under weak assumptions
- [ ] RE-183 `[built]` Panel basics every finance paper needs: many fixed effects, errors by two groups, dynamic panels (Arellano-Bond, Blundell-Bond), counts (Poisson), yes or no outcomes, time until (Cox), selection (Heckman), quantiles
- [ ] RE-184 `[free]` A shelf of dated rule changes in the US and India with who was hit, the papers that used each, and how many times it has been used. The 2005 short-sale pilot alone served more than 40 studies, and many of their results fail once that is counted ([Heath and others](https://onlinelibrary.wiley.com/doi/full/10.1111/jofi.13250))
- [ ] RE-185 `[built]` The answer under each reused outcome corrected for all the others tried on the same date
- [ ] RE-186 `[prices]` Search for causes in many series (PCMCI and others). Labelled as a source of questions, never as proof

## Time: one series, and what moves it

- [ ] RE-187 **Top** `[have]` Does X predict the market? In-sample, then on unseen months against the plain average, with the score by date (Goyal, Welch and Zafirov's way)
- [ ] RE-188 **Top** `[prices]` Slow predictors done right: the known bias (Stambaugh) and tests that hold for any memory (IVX, bootstrap)
- [ ] RE-189 **Top** `[prices]` Long horizons without false proof: overlapping months handled (Hodrick), and how many independent periods there really are
- [ ] RE-190 `[prices]` What a forecast is worth to an investor, after costs, under sensible limits
- [ ] RE-191 `[prices]` Comparing forecasts: Diebold-Mariano, Clark-West, Giacomini-White, the set that cannot be told apart, encompassing, and plain averages, which are hard to beat
- [ ] RE-192 **Top** `[prices]` What a series is: trend, unit root (ADF, KPSS, Phillips-Perron, DF-GLS), memory, breaks, seasons, tails, one screen
- [ ] RE-193 `[prices]` Is it random? Variance ratio with wild bootstrap, runs, spectral, Hurst with its band and a warning about how often it is wrong
- [ ] RE-194 `[prices]` Breaks: how many, when, with ranges for the dates (Bai and Perron)
- [ ] RE-195 **Top** `[prices]` Two or more series: do they move together for good (Engle-Granger, Johansen, bounds test), who corrects, how fast
- [ ] RE-196 **Top** `[prices]` Response to a shock over time by local projections, and by a long vector model, with bands for the whole path
- [ ] RE-197 `[prices]` What counts as a shock: order, signs, an outside instrument, large-swing dates. Said in words
- [ ] RE-198 `[prices]` Who leads whom: Granger with the count of pairs corrected, by horizon and by frequency
- [ ] RE-199 `[prices]` Parts of a series: trend and cycle (Hamilton, and Hodrick-Prescott with its warning), wavelets, state space, Kalman
- [ ] RE-200 `[prices]` Relations that drift: moving, state-space and regime versions, compared on unseen months
- [ ] RE-201 `[prices]` Relations that differ in the ends: quantile regression, quantile paths, tail dependence, copulas
- [ ] RE-202 `[prices]` Extreme events: tail index, threshold and block methods, with ranges
- [ ] RE-203 `[have]` Many monthly series into a few: factors from FRED-MD, today's growth from early figures, mixed daily and quarterly data (MIDAS)
- [ ] RE-204 `[prices]` Links across markets with their range and what pure noise would show
- [ ] RE-205 `[prices]` Pairs and groups that return to each other: speed, stability on unseen months, tries counted
- [ ] RE-206 `[prices]` Calendar effects judged against all calendar effects one could have tried
- [ ] RE-207 `[prices]` Forecast ranges that keep their promise (conformal), scored by date
- [ ] RE-208 `[prices]` Foundation models as one more forecaster on the board, on dates after they were trained

## Models: which one explains returns, and learned ones

- [ ] RE-209 **Top** `[have]` Which factor model wins on the same months: average alpha, joint test, best Sharpe, distance (Hansen-Jagannathan), Barillas-Shanken, with a test of the difference
- [ ] RE-210 **Top** `[have]` Is this factor priced? Two-pass with every known repair: errors in betas, weak factors, missing factors (Giglio-Xiu three-pass, supervised components), and how strong the factor is at all
- [ ] RE-211 `[have]` Test on single names as well as groups, since the choice of groups decides the answer (Lewellen, Nagel and Shanken)
- [ ] RE-212 `[have]` Tests that work with more names than months (Pesaran-Yamagata; Fan, Liao and Yao)
- [ ] RE-213 `[have]` Betas and alphas that move with the firm's traits (IPCA), and what is left
- [ ] RE-214 `[have]` Probability of each factor over all possible models (Bryzgalova, Huang and Julliard), and the average model
- [ ] RE-215 `[have]` All known factors shrunk together (Kozak, Nagel and Santosh)
- [ ] RE-216 `[have]` Mimicking portfolio for something that cannot be traded, such as inflation or a news index
- [ ] RE-217 `[prices]` Learned return models with the ML lab, judged here: unseen years, large names, after costs, against a simple average of signals
- [ ] RE-218 `[prices]` The range over many settings of a learned model, not the best one. Published choices alone move the result a great deal ([1,000 models](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5031755))
- [ ] RE-219 `[prices]` What it learned: main effects, pairs, shape, and whether that holds in the other half
- [ ] RE-220 `[prices]` No row of the future in training: purged and embargoed splits, drawn as a picture
- [ ] RE-221 `[prices]` What investors ask for: who holds, who must trade, and how prices give way (demand systems). **Later**, needs holdings

## Other markets

- [ ] RE-222 `[prices]` The same Proof for currencies, futures, crypto and country funds, with each market's own benchmark factors and few names handled honestly
- [ ] RE-223 `[free]` Corporate bonds on corrected data. Most of the 108 known factors have no alpha left after the repair ([Dickerson, Robotti and Rossetti 2026](https://arxiv.org/abs/2604.07880)), so any new one starts there
- [ ] RE-224 `[free]` Option signals and returns on India's free option files and on Bitcoin and Ether, from the Volatility lab
- [ ] RE-225 `[have]` India as a full second market: own factors, own rule changes, own calendar
- [ ] RE-226 `[prices]` Pool markets that share a cause, with errors that know they move together (Macrosynergy's panel test)
- [ ] RE-227 `[upload]` Funds and managers: skill or luck, with the false ones estimated, and dead funds asked for
- [ ] RE-228 `[upload]` Emissions and similar scores, always dated by when they were published

## Text and filings

- [ ] RE-229 `[free]` Change in a filing against last year's, section by section, as a signal (the "lazy prices" idea)
- [ ] RE-230 `[free]` Risk words, tone, length and ease of reading, with word lists we may use. The best known one is not free for commercial use
- [ ] RE-231 `[free]` Topics and themes across all filings through time
- [ ] RE-232 `[upload]` A label made by a language model: the prompt, the model and its date are part of the method; a sample checked by hand; the error it brings put into the result ([Grieser and others](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7177500))
- [ ] RE-233 **Top** Language models remember the future. Tests with names and dates hidden, and results split at the model's training date ([measure and repair](https://arxiv.org/abs/2612.05165))
- [ ] RE-234 `[free]` Read beside the number: the passage that gave each value opens on click

## Literature

- [ ] RE-235 **Top** `[have]` A shelf of the 212 signals with paper, year, sample, printed t, ours for the same years, and since
- [ ] RE-236 **Top** `[have]` Rebuild a paper: same sample first, then after. Reported as "matches", "partly" or "does not", with the likely cause, before anything new is tested on it
- [ ] RE-237 **Top** `[have]` What happens after papers come out: the average drop, by kind, by size of printed t, by journal, and where the reader's signal should expect to land
- [ ] RE-238 `[have]` The map: signals that move together as groups, the reader's own in it
- [ ] RE-239 `[free]` 205 rebuilt papers with code and notes ([Muravyev](https://dmurav.com/replications)) linked from ours. **Check** the terms before using any code
- [ ] RE-240 `[free]` Paper search by claim, not only by word (OpenAlex, free of rights), with citations in and out
- [ ] RE-241 A table of what is known: claim, sample, method, size, sign, built by the reader and kept. Exports to the paper
- [ ] RE-242 Combine studies: average effect, spread between them, and the hole where weak results are missing (funnel, selection models)
- [ ] RE-243 `[free]` Watch: a new paper close to one of my claims
- [ ] RE-244 The reader's own papers and notes by claim, with the exact line quoted

## Paper: so that someone else can check it

- [ ] RE-245 **Top** `[built]` The paper as a page made of live exhibits and the reader's words. A number in a sentence is linked to its run and changes with it
- [ ] RE-246 **Top** `[built]` When data or a setting changes, every number it touches is marked old. No stale tables
- [ ] RE-247 **Top** `[built]` Package for the journal in one click: code that runs without us, data or how to get it, a list of which program makes which table, versions, seeds, run time, and the README the data editors ask for
- [ ] RE-248 **Top** The package is run on a clean machine first, and compared to the paper number by number
- [ ] RE-249 **Top** `[built]` Tables in the style of each journal to LaTeX, Word and Excel: stars or none, errors or t-values, notes written from the settings
- [ ] RE-250 **Top** `[built]` Figures at print size in vector form, readable in grey and by colour-blind readers
- [ ] RE-251 `[built]` The code behind any exhibit in Python, and in R or Stata where the method exists there
- [ ] RE-252 **Top** `[built]` The same number from a second package. Agreement shown, disagreement explained
- [ ] RE-253 `[built]` Methods paragraph and sources written from what was really run, plain and exact, to edit
- [ ] RE-254 `[built]` Limits paragraph written from the checks that failed or could not be done
- [ ] RE-255 `[built]` Made-up data of the same shape when the real data cannot be shared
- [ ] RE-256 **Top** `[built]` The hostile referee: the ten strongest objections to this paper, found by rule from its design, each with the test that would answer it and a button to run it
- [ ] RE-257 `[built]` Answers to a referee: each comment with what was run and where it is in the paper
- [ ] RE-258 `[built]` One page for people who decide: claim, evidence, size, risks, what would kill it, state
- [ ] RE-259 `[built]` Slides from the same exhibits
- [ ] RE-260 `[built]` A link to read, with the settings open to turn and nothing to install. Anyone who opens it can change a choice and see the answer move
- [ ] RE-261 `[built]` Several authors: comments on an exhibit, who ran what
- [ ] RE-262 `[built]` A fixed copy with a date and a fingerprint, ready for Zenodo or a journal's archive

## Every page

- [ ] RE-263 **Top** `[built]` The answer first: one sentence, one exhibit, the size of the doubt. The rest folds under it
- [ ] RE-264 **Top** `[built]` No empty stack of boxes. Before a run, a page shows a real finished example or the last run
- [ ] RE-265 **Top** `[built]` Questions as names. Method names sit inside, for those who look for them
- [ ] RE-266 **Top** `[built]` Any exhibit: change its settings in place, see its data, its code, its formula in proper notation, what it assumes, its source
- [ ] RE-267 **Top** `[built]` A range is drawn before a star. A dot plot of likely values where a decision is made
- [ ] RE-268 **Top** `[built]` Nothing above three seconds for a full report on 1,500 names at rest, one second for a change (`docs/studio/standards/SPEED.md`)
- [ ] RE-269 `[built]` Three levels of settings, and the reader's own defaults
- [ ] RE-270 `[built]` Any table: sort, hide, add a column, round, copy to Excel or LaTeX
- [ ] RE-271 `[built]` Any exhibit pinned to a board, a paper, or the workspace
- [ ] RE-272 `[built]` Compare two runs side by side with what was different between them
- [ ] RE-273 `[built]` Bring a test: a Python function with a fixed shape becomes a card like the others, with its false alarm rate measured for it
- [ ] RE-274 `[built]` All of it from Python and by HTTP, with the same names. A run in a notebook appears in the lab
- [ ] RE-275 `[built]` Long jobs can be left, stopped and picked up again
- [ ] RE-276 `[built]` Recipes: a whole study saved as steps, run on another signal or another market
- [ ] RE-277 `[built]` Light, dark, 390 px, keyboard, by the rules in `UI_GUIDE.md`
- [ ] RE-278 `[built]` The tagline under each title, the shortcut list on the right and the repeated descriptions go

## Agents, later

- [ ] RE-279 **Later** An agent may propose claims, formulas and wording. It may never change the test, the data, the count or the sealed part. Every one of its tries counts
- [ ] RE-280 **Later** It must quote the line in a paper that an idea comes from
- [ ] RE-281 **Later** Two checks on its work: does the code do what the plan says, and do the results look like the plan would make them
- [ ] RE-282 **Later** The hostile referee written by a model, on top of the one by rule
- [ ] RE-283 **Later** The lab's tools offered to outside agents, on the reader's own plan. We keep no key

## Checks before anything is called done

- [ ] RE-284 **Top** Each test on 1,000 empty signals: it cries wolf about as often as it says it will. Between 3% and 7% at a 5% setting, or it is repaired or labelled
- [ ] RE-285 **Top** Each test on signals with a known effect: how often it finds it
- [ ] RE-286 **Top** Each estimator against a second program to six digits, or the reason why not (linearmodels, statsmodels, pyfixest, R by saved answers)
- [ ] RE-287 **Top** Ten known papers rebuilt in their own years on their authors' signals. Off by more than a tenth: found and explained
- [ ] RE-288 **Top** Our Proof against the sample report published by the protocol's authors on the same signal
- [ ] RE-289 The future changed after a date: nothing before it moves, on every engine
- [ ] RE-290 Sizes of 20 companies on 5 dates against what their filings said, with splits in between
- [ ] RE-291 A package built, moved to a clean container, run, and equal
- [ ] RE-292 Time and memory for each page on the full file, in the speed log
- [ ] RE-293 Every page seen in a browser, dark, light, phone, with a real result
- [ ] RE-294 Words read by someone outside: is each claim no stronger than its test
- [ ] RE-295 Checks are scripts kept out of the repo, as the owner asked

## Left out, blocked or for later

- [ ] RE-296 **Later** Prices for all delisted US names before a licence is bought or a free source is cleared
- [ ] RE-297 **Later** Holdings and flows by fund, until the 13F files can be fetched
- [ ] RE-298 **Later** Tick data: price impact, informed trading (PIN, VPIN). Needs trades and quotes
- [ ] RE-299 **Later** Analyst forecasts and calls. No free source with dates
- [ ] RE-300 **Dropped** Topology, chaos and fractal signals as pages. Where tested they mostly repeat volatility. A reader can bring one as a signal and it is judged like the rest
- [ ] RE-301 **Dropped** A single score or letter for a study
- [ ] RE-302 **Dropped** A public feed or ranking of readers' signals
- [ ] RE-303 **Dropped** Buy and sell advice. The lab says how sure a claim is
- [ ] RE-304 **Dropped** Papers written and sent without a person. The lab writes what was run; the reader writes what it means

## Every day: what people need most

Added 2026-12-26, after the owner settled who this is for: **free for everyone, researchers and students first.** The parts above are what makes a result true. This part is what makes someone open the site every morning. From 35 more searches and about 30 pages, a dozen of them Reddit threads.

### What a day looks like now

Zotero for papers, Obsidian or Word for notes, Python, R or Stata for numbers, Excel for data, Overleaf for writing, Notion for tasks. Six places. The same few complaints come back in every thread:

| What people say | Where | What it asks of us |
|---|---|---|
| "Organizing random notes and papers across like 5 platforms is such a pain" | [r/PhD](https://www.reddit.com/r/PhD/comments/1ly0mzd/what_tool_do_you_wish_existed_to_make_your/) | One project holds papers, notes, data, code, results and text |
| Thirty papers read and highlighted, then no idea what each one said when it is time to write | [r/PhdProductivity](https://www.reddit.com/r/PhdProductivity/comments/1tkhqkr/lets_actually_talk_about_research_workflows_whats/) | Notes become a table, and the table sits beside the draft |
| "Double-checking references in Overleaf takes me ages" | same thread | References that check themselves |
| Hours of formatting for a journal, then rejected, then again for the next | same thread | Change the journal, not the paper |
| "I struggle relentlessly remembering which paper I remember something from" | [r/PhdProductivity](https://reddit.com/r/PhdProductivity/comments/1ug61hs/how_do_you_keep_track_of_papers_when_your_reading) | Search inside everything ever read |
| Code is never shared because cleaning it is a job of its own, and it is ugly | [r/PhD](https://reddit.com/r/PhD/comments/1v7k7kr/why_do_people_not_put_their_code_on_github_even) | Code that is clean because of how it was made |
| "I urgently need monthly data", from a student whose university has no WRDS | [r/quant](https://reddit.com/r/quant/comments/1lu7txl/could_someone_with_wrds_access_run_a_query) | Free data, ready, with honest limits |
| "Start with the data, then decide what questions" to ask, a teacher's advice | [r/AskEconomics](https://reddit.com/r/AskEconomics/comments/1kphu9y/which_would_be_the_best_topic_for_a_master_thesis) | Show what can be studied with the data at hand |
| "My results are not statistically significant", asked in every field, every year | [r/academiceconomics](https://www.reddit.com/r/academiceconomics/comments/wt60ko/my_results_are_not_statistically_significant/) | A calm, correct page for a null result |
| Stata stays because `reg y x, r` just works | [r/AskEconomics](https://reddit.com/r/AskEconomics/comments/i00g0b/why_is_stata_given_so_much_reverence) | A regression in one line, or in three clicks |

### Four rules this gives us

1. **Do not fight Zotero.** It is free, open and loved; the threads are close to one voice. We read from it and write to it.
2. **Nothing is locked in.** One person's fear of a tool "going bust and my research lost forever" is everyone's. Every project is a folder of plain files, and leaves in one click.
3. **AI stays quiet.** Threads that smell of an AI product are removed or mocked. More than half of what scientists send to ChatGPT is about reading and writing ([study by its maker](https://nature.com/articles/d41586-026-03898-z)), so the help is wanted, but asked for, on their own plan, never in front.
4. **The writing room alone is not a moat.** OpenAI gives away a LaTeX workspace with no limit on co-authors ([Prism](https://openai.com/index/introducing-prism)). Overleaf's free plan has one co-author and a 10 second limit ([limits, by a rival](https://letx.app/blog/overleaf-free-plan-limits-2026)). Neither can run a test, hold the data, or know that a number changed. The join is ours.

### Project: one home

- [ ] RE-305 **Top** A project holds everything: papers, notes, data, notebooks, runs, tables, draft. One search across all of it
- [ ] RE-306 **Top** Start from a kind: bachelor or master thesis, paper, replication, class exercise, quick question. Each brings its steps, an outline and a finished example
- [ ] RE-307 **Top** Open where you stopped: last page, last cell, what was running, the next step you wrote yourself
- [ ] RE-308 **Top** Everything as plain files (`.tex`, `.bib`, `.py`, `.csv`, `.md`, PDF), in a folder of yours or as one zip. No account needed to read them later
- [ ] RE-309 **Top** Saved all the time, on the device first. Works without a connection, goes back to any moment, and nothing is ever called final_v2
- [ ] RE-310 Undo for everything, across pages
- [ ] RE-311 A board of steps with dates, and the thesis timeline worked back from the deadline
- [ ] RE-312 A research diary that writes itself: what was run, read and changed today, with room for your own line
- [ ] RE-313 Share with a supervisor by link: read and comment, no account
- [ ] RE-314 Meeting page: what changed since last time, three results, open questions, what was agreed
- [ ] RE-315 Co-authors at the same time, with names on changes
- [ ] RE-316 Two-way with GitHub, using the git that Studio already has
- [ ] RE-317 A class: one exercise for forty students, each with their own copy, handed in by link

### Library: papers

- [ ] RE-318 **Top** Bring in Zotero, Mendeley or a `.bib` file, and stay in step with Zotero both ways, folders, tags and highlights included
- [ ] RE-319 **Top** Add a paper by link, DOI, title or by dropping a PDF. Its details fill in, and the free legal copy is found
- [ ] RE-320 **Top** Read here: highlight, comment, look up a reference or a figure without leaving the page. Highlights stay in the PDF
- [ ] RE-321 **Top** A line for each paper, asked on saving: why did I keep this?
- [ ] RE-322 **Top** The literature table: question, data, years, method, result, size, my view. Filled by the reader, or drafted from the paper with the line it came from. This is what most people do in Excel
- [ ] RE-323 **Top** Search every PDF, highlight and note at once: "which paper said that?"
- [ ] RE-324 From a paper: who it cites, who cites it, what is like it
- [ ] RE-325 Read, reading, to read, with what matters most first
- [ ] RE-326 New papers each week on your topics, from open sources, short
- [ ] RE-327 The result table of a paper lifted into data, and points read off a chart, with a check by eye
- [ ] RE-328 "Test this": a paper's claim goes to Question with what we have to test it
- [ ] RE-329 Marked at once when a paper you cite is withdrawn

### Notes

- [ ] RE-330 **Top** Notes in plain Markdown with maths, links between them, and a paper, a run or a chart dropped in live
- [ ] RE-331 Import an Obsidian folder and keep it as it is
- [ ] RE-332 A quick note from anywhere with one key, sorted later
- [ ] RE-333 Outline: claims in order, each with the papers and results that carry it. An empty one shows. It becomes the draft
- [ ] RE-334 A photo of a handwritten page or a formula becomes text

### Data desk

- [ ] RE-335 **Top** Open Excel, CSV, Stata, SPSS, SAS or Parquet by dropping it. Millions of rows scroll. Nothing is uploaded unless a test needs it
- [ ] RE-336 **Top** See the trouble at once: missing, twice, impossible, wrong type, dates in three styles, commas for points, one jump too large
- [ ] RE-337 **Top** Clean by clicking, and every click is a line of code that can be read, changed and run again. The raw file is never touched
- [ ] RE-338 **Top** Join two tables with the count shown before and after: matched, lost, doubled. Most silent errors are born here
- [ ] RE-339 **Top** A shelf of ready data to add in one click, with its rights and its holes: factors, published signals, macro, statements, India, events
- [ ] RE-340 **Top** What can I study with this? The questions the data can bear, by number of names, years and events
- [ ] RE-341 Wide to long, daily to monthly, lags, returns, groups, trimming, logs, as buttons with the usual mistakes blocked (a lag never crosses to another firm)
- [ ] RE-342 A code book written as you go: what each column is, its unit, its source
- [ ] RE-343 The first table of every paper: count, mean, spread, quartiles, correlations, before and after trimming
- [ ] RE-344 Refresh a source and see what moved in the results
- [ ] RE-345 A survey file read with its labels and scales, and the usual reliability checks

### Numbers in three clicks

- [ ] RE-346 **Top** Pick what to explain and what explains it. The regression is there, with the sensible error bars for this data chosen and the reason said
- [ ] RE-347 **Top** The same in one typed line, for those who know: `reg ret size bm, fe(firm year) cluster(firm)`. Stata's words are understood
- [ ] RE-348 **Top** Columns side by side, add one with a click, and the table is already the one for the paper
- [ ] RE-349 **Top** In plain words under it: what this number says, how large it is, how sure, and what it does not say. A sentence the reader may use, not a verdict
- [ ] RE-350 **Top** Nothing significant? Whether the data could have seen it, what range is ruled out, how to write it, and why searching for a star would be the real failure
- [ ] RE-351 The checks a supervisor asks for, listed for this design, with which are done
- [ ] RE-352 The everyday tests with their conditions checked: t, rank, chi-square, ANOVA, correlation, normality, reliability, factor analysis
- [ ] RE-353 Say what is wrong when it fails: "all firms have the same value in this column", not a trace of code
- [ ] RE-354 The code of any click in Python, R and Stata, to learn from or hand in
- [ ] RE-355 Turn any setting and watch the number move, before it is written down

### Notebook

- [ ] RE-356 **Top** A notebook in the project that already has the data, the runs and the papers. Python first, one cell can call any test in the lab
- [ ] RE-357 **Top** Cells that know each other: change one and what depends on it runs again. No hidden order, the reason most shared notebooks do not run
- [ ] RE-358 **Top** Runs in the browser when it is small, with nothing to install and no cost to us, on our server or the reader's own machine when it is large. It says which
- [ ] RE-359 **Top** Never lost: the state is kept when the tab closes. Colab ends free sessions, and people lose work
- [ ] RE-360 R cells, and tables passed between R and Python
- [ ] RE-361 SQL cells on any table, as Studio has
- [ ] RE-362 Any chart or table goes to the paper and stays linked
- [ ] RE-363 Clean copy: only the cells the results need, in order, named, without the scratch work. This is what makes code shareable
- [ ] RE-364 Open and save Jupyter files. Nobody should have to move
- [ ] RE-365 Show it as a page with sliders and no code, for people who only read

### Writing

LaTeX is one of three doors to the same text, not the room itself.

- [ ] RE-366 **Top** Write as in Word, with maths, tables, figures and references. The LaTeX is underneath for those who want it, and either side can be edited
- [ ] RE-367 **Top** The PDF beside it follows as you type, made in the browser, no time limit, no queue
- [ ] RE-368 **Top** Change the journal or the thesis template and the paper is set again: margins, title page, references, tables, order of parts
- [ ] RE-369 **Top** Every reference checked against open records: does it exist, is it withdrawn, are the year and names right, and the working paper replaced by the published one. Invented references now reach journals, and tools to catch them appear every month
- [ ] RE-370 **Top** Cite by typing a few letters. Any of the thousands of styles
- [ ] RE-371 **Top** Errors in words, at the line, with the fix. LaTeX's own are famous for being unreadable
- [ ] RE-372 Word in and out with changes and comments kept, since many supervisors only use Word
- [ ] RE-373 Comments and suggested changes, free, for any number of authors
- [ ] RE-374 Before you send it: numbers in the text against the tables, figures never mentioned, undefined words, length, missing statements, names left in a blind copy
- [ ] RE-375 Grammar and spelling on the device, offered and never forced
- [ ] RE-376 Equation by clicking, by typing, or from a photo
- [ ] RE-377 Tables made by hand as in a spreadsheet, out as clean LaTeX
- [ ] RE-378 Slides and a poster from the paper's own figures
- [ ] RE-379 Where to send it: journals that print this kind of work, what they ask, dates of conferences, what was sent where and the answer
- [ ] RE-380 Statement on the use of AI, filled from what was really used

### Learning while doing

- [ ] RE-381 **Top** Any word or number explained in two lines where it stands, with an example from the reader's own data
- [ ] RE-382 **Top** Finished studies to open and take apart: a real event study, a factor test, a policy change, from question to PDF
- [ ] RE-383 Short guides by task ("my first event study"), each done on real data in the lab, not read
- [ ] RE-384 The common mistakes for the test being used, shown before they are made
- [ ] RE-385 In simple English, then Hindi and others, methods and errors first

### Free, fast and theirs

- [ ] RE-386 **Top** Free means whole: no locked button, no trial, no mark on the PDF. If the server is busy, a heavy test waits its turn or runs on the reader's machine
- [ ] RE-387 **Top** Work on the device first: writing, notes, data, small tests and the PDF cost us nothing to run
- [ ] RE-388 **Top** Unpublished ideas are private, never used to train anything, and can be deleted for real. Said in one sentence
- [ ] RE-389 Sign in only to sync or share. The first result comes before any form
- [ ] RE-390 Good on a weak laptop and a slow line: first page small, the rest when needed
- [ ] RE-391 The public site shows only data we may show. Yahoo prices are for a reader's own download, not for us to hand out. Published factors, signals and filings lead
- [ ] RE-392 Whether the code is opened is the owner's choice. If it is, the GPL and AGPL parts below stop being a problem, and researchers can check our tests

### If only ten of these are built

1. Project of plain files, saved on the device. 2. Zotero in and out. 3. Read and highlight, with one search over everything. 4. The literature table. 5. Open any data file, see its faults, clean by clicking. 6. Regression in three clicks or one line. 7. The table in the paper that follows the result. 8. Write like Word, PDF at once, change the journal. 9. References that check themselves. 10. A notebook that already has the data and never forgets.

### Open code to stand on

| For | Take | Licence | Note |
|---|---|---|---|
| PDF from LaTeX in the browser | [wasmtex](https://github.com/corca-ai/wasmtex): pdfLaTeX, XeLaTeX, LuaLaTeX, language help, jump between text and PDF | MIT for its own code; the engines keep theirs | Best fit: made to be embedded, and works with the editor we have. Young, 20 stars |
| The same, lighter | [tectonic-wasm](https://github.com/nl5887/tectonic-wasm) | MIT | **Not 1 MB**: 3.4 MB engine and 11 MB of packages, once, then kept |
| A whole editor to learn from | [TeXbrain](https://github.com/swimmingbrain/texbrain): folder on disk, git, errors in plain words | MIT | Its error cards are what we want. No real BibTeX yet, packages of 2020 |
| The most complete one | [TeXlyre](https://github.com/TeXlyre/texlyre): co-authors, comments, tracked changes, TeX Live 2026 | **AGPL** | Only if our code is opened too |
| Quick drafts | [Typst](https://github.com/typst/typst) | Apache-2.0 | Fast and small. Almost no journal takes it, so a second door only |
| Writing like Word | [Tiptap](https://tiptap.dev/) | MIT core | Import and export of Word is partly paid: check |
| Several authors at once | [Yjs](https://github.com/yjs/yjs) | MIT | Also gives work without a connection |
| Reading PDFs | [EmbedPDF](https://github.com/embedpdf/embed-pdf-viewer) | Apache-2.0 | Highlights and notes in |
| Calm reading, ideas | [Xivly](https://github.com/julien-blanchon/xivly) | MIT | Looks up references and figures on hover; notes saved in the PDF |
| Notebook | [marimo](https://github.com/marimo-team/marimo) | Apache-2.0 | Cells that depend on each other, plain `.py` files, runs in the browser through Pyodide. Not every package works there |
| R in the browser | [webR](https://docs.r-wasm.org/) | MIT, R itself GPL | Loaded only when asked |
| Large tables | [Glide Data Grid](https://github.com/glideapps/glide-data-grid), DuckDB in the browser | MIT | Files stay on the device |
| Cleaning ideas | [OpenRefine](https://openrefine.org/) | Open; licence not checked | Its grouping of near-same names |
| Tables out of PDFs | [Camelot](https://github.com/camelot-dev/camelot) | MIT | Text PDFs only |
| References | [Citation.js](https://github.com/citation-js/citation-js); citeproc-js | First not checked; second CPAL or **AGPL** | Styles by the thousand |
| False references | [citegate](https://github.com/chrisyangsong/citegate) | Not checked | Checks Crossref, OpenAlex, DBLP and withdrawals |
| Papers | [OpenAlex](https://help.openalex.org/access/pricing) | Data CC0 | One free key gives $1 of use a day for the **whole site**, not for each reader. Single look-ups are free. At scale: the free quarterly copy |

### Not certain here

- Reddit shows who speaks up, mostly PhD students in the US and Europe. Few threads from Indian students could be read. Ten interviews would teach more than another hundred searches.
- "Most wanted" is judged from how often a thing came up in what we read, not from a count.
- None of this code was run by us yet. Sizes and features are as their authors state them.
- This part is a product of its own size. Built all at once it would sink the lab. The ten above, in that order, after the numbers are fixed.

## The methods behind the main numbers

$$\text{size}_{i,t}=P^{\text{as traded}}_{i,t}\times \text{shares}^{\text{filed by }t}_{i}$$

Smallest effect that can be seen, for a chosen bar $c$ (2 or 3) and a chance of 80% to find it, over $T$ months with monthly swings $\sigma$:

$$\delta_{\min}=(c+0.84)\,\frac{\sigma}{\sqrt{T}}$$

For a spread with 3% monthly swings over 20 years that is 0.55% a month at $c=2$, and 0.74% at $c=3$. The middle published signal has earned about 0.07% a month since 2006.

Chance that a result is false, given its own $t$, a starting share of false ideas $\pi_0$ and the spread of $t$ over all tries $f$:

$$\text{lfdr}(t)=\frac{\pi_0\,f_0(t)}{f(t)}$$

Alpha of the list of names, which belongs to no signal (this is what the joint test found 60 times of 60):

$$\bar r_t-r^f_t=\alpha_{\text{list}}+\beta'F_t+e_t$$

What a signal adds after costs, where $M_X$ is the best mix of what the reader can already trade, net, and $M_{X,s}$ the best mix with the signal ([Novy-Marx and Velikov](https://nber.org/system/files/working_papers/w20721/w20721.pdf)):

$$\frac{M_{X,s}}{w_s}=\alpha^{*}+\beta^{*}M_X+\varepsilon^{*}$$

Few treated firms: with $G$ firms that could have been chosen, the share of fake assignments with an effect at least as large. It can never be below one over the number tried:

$$p=\frac{1+\#\{|\hat\tau_{\text{fake}}|\ge|\hat\tau|\}}{1+N_{\text{fake}}}$$

## What people pay for

| Product | What they pay for | Price seen | What we do with it |
|---|---|---|---|
| Stata, EViews | Trusted estimators, tables | $995 a year for Stata/MP; $2,450 for EViews 14, commercial | The same estimators where Python has them, checked against a second program |
| WRDS | Data, event studies, betas, linking | University contract | Events and betas on our own and the reader's data. We cannot replace the data |
| Assaying Anomalies | The protocol | Free, needs WRDS | Proof |
| Bloomberg BQuant signal lab, FactSet Alpha Testing | Groups, decay, turnover, coverage, lineage | Not published | Signal and Proof |
| Portfolio123 | Point-in-time US data and ranking | About $35 to $278 a month when read | Reader's file, or later data |
| WorldQuant BRAIN | Formulas scored at once, copies refused | Free; they keep the signal | Same speed, the reader keeps it, with a real verdict |
| Quantpedia, Papers With Backtest | Papers already tested | Subscription | Literature, and a rebuild the reader can open |
| Refine.ink | A critical read of a finished paper | $49.99 a paper; used by economics journals | The hostile referee. Theirs reads the text, ours runs the test |
| Elicit, Consensus, Scite, Undermind | Finding and summing up papers | Subscription | Link out. Only claims and numbers are ours |

## What people say is missing

- About three hours of data work for each hour of analysis. Hence one reader, one memory of names, holes listed.
- "Is it just momentum?" is asked of every signal and answered by hand every time. Hence the closest six, always.
- Fear of a referee's thirtieth check, months later. Hence all versions at once, and a study that can be run again in a year.
- Methods scattered over languages, with different answers. Hence the second program beside the first.
- Failed ideas are not written down, so they are tried again. Hence the library.
- Tools that hide their choices. Hence every step, formula and assumption one click away.

## Free code worth using or checking against

| Package | Use | Licence |
|---|---|---|
| linearmodels, statsmodels, arch, scikit-learn | Base, already in | NCSA, BSD |
| pyfixest | Fixed effects, error bars, wild bootstrap, tables. In, at 0.60; 0.70 is out | MIT |
| pysyncon | Synthetic control. In | MIT |
| differences | Callaway-Sant'Anna. In | **GPL-3** |
| rdrobust, rddensity | Regression discontinuity. In | **GPL-3** |
| diff-diff 4.3 | More than 20 difference-in-differences estimators, honest pre-trends, power. Could replace `differences` | MIT |
| assayinganomalies 0.9 | Exhibits and generalised alpha | MIT |
| openassetpricing 0.1 | 212 signals | Data CC BY 4.0 |
| tidyfinance (Python and R) | Reads the four million versions, builds sorts the same way | Data CC0; package not checked |
| bidask 2.1 | Spreads from daily prices | MIT |
| PySensemakr | Hidden-cause strength | MIT |
| DoubleML, EconML | Double learning, forests | BSD, MIT |
| tsecon | 215 time-series functions in Rust: long-horizon tests, local projections, connectedness, copulas | MIT or Apache-2. Young: checked before trusted |
| StatsPAI 1.50 | Wide cover and journal tables. Good to check against, too young to stand on | MIT |
| scpi 4 | Prediction ranges for synthetic control | **GPL-3** |
| tigramite 6 | Cause search | **GPL-3** |
| BayesianFactorZoo | Model averaging, in R with a Python version by its authors | Not checked |

GPL code is fine on our own server. Handing it to readers is another matter: if ATLAS is ever shipped as a program to install, three packages we already use must be replaced or kept apart. Worth deciding before more of the lab leans on them.

## Not certain

- Papers were mostly read as abstracts and summaries; the protocol, the replication project and the multiverse papers in more depth. Numbers are as their authors give them.
- Several of the 2026 papers are drafts, not yet refereed. The replication study was done by a program and says its rebuilds may contain errors.
- Our tests ran on 120 to 400 of the 1,539 US names in this machine's price file, nearly all still trading. The owner's full file will move the numbers, not the direction.
- 60 random signals fix a false alarm rate only roughly: 5% could show as 0 to 12%. The 100% and the 20% are far outside that.
- The same check on synthetic control did not finish: the runs were stopped after several minutes. Its fault is read from the code, and its speed is on the list.
- Statements are not on this machine, so tests on value, size and quality were read in the code, not run.
- The four million versions were read about, not downloaded. Its cards give two release dates for the signals (October 2025 and October 2026), to be settled on download. CC0 covers the authors' work; they note it grants nothing over the CRSP data behind it.
- The free S&P 500 file was read about, not downloaded. Its claims are its author's.
- Prices come from vendors' pages, search results or reviews, seen in November and December 2026.

# Portfolio research

What portfolio tools offer, what they charge, what people miss, and what the evidence says works. Read on 2026-12-24 and 2026-12-25 with TinyFish and Exa. The features that came out of it are in [FEATURES_PORTFOLIO.md](FEATURES_PORTFOLIO.md).

**O** is the vendor's own page. **T** is somebody else's page, or a rival's comparison. **U** is a user on a forum or issue tracker. **P** is a paper. Prices are US dollars unless marked and are as shown on the day; many December prices are sale prices, so list prices are given where the page shows them.

## What it says, in ten lines

1. **People cannot get their true return.** The oldest and most repeated complaint is that trackers show gain, not a money-weighted or time-weighted return. When a tracker shows only one of the two, half its users call it wrong. Show both, and the plain gain, and say what each answers.
2. **"Am I beating the market?" means the same deposits, on the same days, into an index.** Small sites exist only to answer this. The large trackers do not.
3. **A list of positions is not a risk report.** The newest tools all sell the same picture: share of the money beside share of the risk, and what a trade does to it before it is placed.
4. **No optimiser reliably beats equal weight after costs.** Two replications and one comparison of 21 methods agree. No tool we read says so on the page where it sells its optimiser. This is our opening.
5. **Minimum variance does lower risk, out of sample, every time it is tested.** Hierarchical methods have not been shown to beat it.
6. **Rebalance rules matter less than their cost and their date.** Bands beat calendars by a few basis points a year; the luck of the rebalance day can be worth far more than that.
7. **Risk forecasts that react to recent volatility pass their tests; plain history does not.** Its breaches come in clusters. Tools show VaR and never show whether it was right.
8. **Correlations rise in a fall.** International shares went from about −17% correlated with US shares in the best months to +87% in the worst.
9. **"Chance of success" hides how bad failure is.** Planners now ask for the size of the shortfall beside the chance of one.
10. **What people build in spreadsheets:** orders in whole shares across accounts, putting in new money without selling, choosing tax lots, and one allocation across brokers.

## 1. Products and prices

### For people with a portfolio

| Product | Price | What the payment buys | Read |
|---|---|---|---|
| Portfolio Visualizer | Free; Basic $30, Pro $55 a month, billed yearly | Free: 15 assets, limited history (10 years, says a rival quoting its FAQ), no saving, no export. Basic: 150 assets, 50 saved portfolios, exports, own data series, fees. Pro: commercial use, 150 saved, team sync | O [pricing](https://www.portfoliovisualizer.com/pricing), T [macroplane](https://macroplane.com/compare/portfolio-visualizer-alternative) |
| testfolio | Free; Pro $12.50, Pro+ $25, Max $80 a month, billed yearly | Pro: CSV import, exports, email when it is time to rebalance, optimisers with walk-forward, rebalancing sensitivity, turnover and tax, attribution, a saved portfolio used as a ticker, own data. Pro+: larger simulations, 25 alerts. Max: PDF, MCP | O [pricing](https://testfol.io/pricing) |
| PortfoliosLab | Free; Plus $8.33, Pro $20.83, Max $75 a month, billed yearly | Private portfolios, 40 years of history, walk-forward optimiser, risk parity, HRP, HERC; NCO only in Max | O [subscription](https://portfolioslab.com/subscription) |
| Sharesight | Free; Starter $7, Standard $18, Premium $23.25 a month, billed yearly | Free: 10 holdings. Standard: contribution, currency, drawdown reports, labels. Premium: many periods side by side | O [pricing](https://www.sharesight.com/us/pricing/) |
| Kubera | Essentials $250, Black $2,500 a year | Net worth over accounts, currencies and entities; Black adds nested portfolios and owner tags | O [help](https://help.kubera.com/article/129-what-is-kubera-black) |
| Koyfin | Free; Plus $39, Premium $79 a month yearly; advisers $209 and $299 | Portfolio analytics start at Premium; attribution only at $299 | O [pricing](https://www.koyfin.com/pricing/) |
| Snowball Analytics | Free; $55.99, $104.99, $174.99 a year on sale | Rebalancing in full only when paid (free tool suggests purchases only), backtests, any benchmark | O [pricing](https://snowball-analytics.com/pricing) |
| Portseido | Free to 100 transactions; $8, $12 a month yearly | Unlimited transactions, several portfolios | O [pricing](https://www.portseido.com/pricing) |
| Capitally | $7, $13, $27 a month yearly | Time-weighted, money-weighted and simple return together; split into price, dividends, currency, fees and tax; up to 10 benchmarks, one of them "my own portfolio if I had never traded" | O [features](https://www.mycapitally.com/features/analyze-performance) |
| Stock Rover | $29, $49, $79, $149 a month yearly | Portfolio tools from the first tier, 15 to 300 portfolios | O [plans](https://www.stockrover.com/plans/) |
| Passiv | Free; Elite $99 a year | Drift, cash notices, one-click trades across accounts | O [pricing](https://passiv.com/pricing) |
| PortfolioPilot | Free; $20, $49, $99 a month yearly | Free: score, written assessment, plan with 1,000 simulations. Paid: recommendations, tax | O [pricing](https://portfoliopilot.com/pricing) |
| Empower | Free | Paid for by sales calls. Users say links break for weeks | U [1](https://www.bogleheads.org/forum/viewtopic.php?t=455329), [2](https://www.bogleheads.org/forum/viewtopic.php?t=462077) |
| Morningstar Investor | $249 a year or $34.95 a month | X-Ray of funds, overlap, fees | T [exent](https://exent.ai/compare/portfolio-visualizer-alternatives) |
| Composer | Free; $10, $32 a month yearly | Automatic trading of rules | O [pricing](https://www.composer.trade/pricing) |

### The new risk tools (2025 and 2026)

| Product | Price | What it does that older ones do not | Read |
|---|---|---|---|
| Macroplane | $19.99 a month | VaR and shortfall by holding, four crises replayed with a note on how much of the weight was estimated from beta, trade checked against saved limits first, hedge sizes tested on data they were not fitted on | O [page](https://macroplane.com/compare/portfolio-visualizer-alternative) |
| Exent | $59 a month | 16 checks in a minute: concentration, clusters that move together, crash replays, a benchmark that takes the same risk, what-if | O [page](https://exent.ai/compare/portfolio-visualizer-alternatives) |
| Vanadis | Not read | Effective bets ("thirty holdings, 7.9 bets"), component VaR with hedges negative, risk score split each day into "your edits" and "the market" | O [site](https://vanadis.app/) |
| TradeShock | Free, open repository | Opens on "what does this trade do", compares up to 10 trades on the same simulated futures, scores each day's risk forecast against what happened | O [repository](https://github.com/ahnafia/TradeShock) |
| MEDGE | €14.99 to €159 a month | Share of money beside share of variance, on a page with no sign-up | O [page](https://medgecapital.com/best/free-portfolio-analyzers) |

### For advisers and institutions

| Product | Price | Notes | Read |
|---|---|---|---|
| Nitrogen (was Riskalyze) | $199 a month for risk, $149 research, $99 tax, yearly terms | One risk number, stress tests, proposals | O [pricing](https://nitrogenwealth.com/pricing/) |
| YCharts | $3,000 Analyst, $6,300 Professional, first seat, a year | Optimiser, scenarios and transition tax only in Professional | O [PDF](https://f.hubspotusercontent20.net/hubfs/1645474/Plans-and-Pricing.pdf), undated |
| Morningstar Advisor Workstation | $3,500 to $4,750 a year (2024) | X-Ray, scenario builder, risk score | O [PDF](https://assets.contentstack.io/v3/assets/blt4eb669caa7dc65b2/blte92b68c01e4da716/66203434ad926e66e3a4abbd/AWS_Price_Package.pdf) |
| Orion | From $275 a month | Household rebalancing, daily loss harvesting | T [findmymoat](https://www.findmymoat.com/vs/addepar-vs-orion-advisor-tech) |
| Bloomberg PORT, FactSet, MSCI Barra, Aladdin, Axioma, Morningstar Direct, Addepar | Not published | PORT's tabs are the standard set: Holdings, Characteristics, Tracking error, VaR, Scenarios, Performance, Attribution, Optimiser | O [PORT guide](http://somfin.gmu.edu/courses/fnan311/PORT_guide.pdf), T [prices not published](https://www.purebenchmarks.com/portfolio-performance-attribution-tools-pricing/) |

### For people who run strategies

| Product | What it does | Read |
|---|---|---|
| StrategyQuant Portfolio Master | Searches for the best set of strategies: size of the set, a ranking function, correlation and sector limits, conditions, an unseen part. It does not change capital per strategy | O [manual](https://strategyquant.com/doc-new/portfolio-master/) |
| Build Alpha 3.1 | "Portfolio lift": each candidate scored by what it adds to the set, not alone. "Portfolio suggest": sets that pass correlation and performance limits, with weights shown | O [release, 2026-09](https://www.buildalpha.com/software-update-v3-1/) |

Prices for both, and for RealTest, QuantConnect and Portfolio123, are in [COMPETITORS.md](../studio/research/COMPETITORS.md), fifth pass.

## 2. What users say

| What they say | Where |
|---|---|
| "Every portfolio tracks total return over time, which is almost completely useless… I'm so sick of doing these calculations myself." | U [r/investing, 2025](https://www.reddit.com/r/investing/comments/1l4wg6n/are_there_any_portfolio_trackers_that_include/) |
| Ghostfolio moved to time-weighted return only; users called it "entirely useless" for one investor's own decisions and stayed on an old version for two years until a choice came back | U [discussion 2960](https://github.com/ghostfolio/ghostfolio/discussions/2960) |
| −60% shown where the truth is −4.65%, because a dividend came before a later purchase | U [issue 5451](https://github.com/ghostfolio/ghostfolio/issues/5451) |
| Withholding tax typed as a fee ruins the fee total: dividends, tax and fees need their own fields | U [issue 3233](https://github.com/ghostfolio/ghostfolio/issues/3233) |
| Two backtesters give different returns for the same funds; four were compared in a spreadsheet and differ most in volatility and drawdown, because one uses monthly prices | U [1](https://www.bogleheads.org/forum/viewtopic.php?t=468161), [2](https://www.bogleheads.org/forum/viewtopic.php?t=453157) |
| "Have I helped, hurt or made no difference against three index funds?" was the only backtest one user cared about | U [t=432090](https://www.bogleheads.org/forum/viewtopic.php?start=100&t=432090) |
| "How will adding ticker XYZ affect the portfolio?… If my portfolio has a beta of 2 and no alpha, I might as well buy SPY." | U [Hacker News](https://news.ycombinator.com/item?id=19198748) |
| "I usually don't know what questions to ask to get started." "What's the main value of Monte Carlo here?" | U [Hacker News, 2026](https://news.ycombinator.com/item?id=47720247) |
| Needs which lots to sell, how much, to raise cash and keep the mix, with losses carried forward | U [t=419828](https://www.bogleheads.org/forum/viewtopic.php?t=419828) |
| Account links that break; ends with a spreadsheet updated by hand each month | U [t=455329](https://www.bogleheads.org/forum/viewtopic.php?t=455329) |

Small tools already sell the rebalancing gap: whole shares for ETFs, dollars for funds, buy-only when money comes in, a taxable-first order when it goes out, lots by highest cost, and "months of saving until this fixes itself" (O [RangefinderInvest](https://rangefinderinvest.com/help/rebalancing-page), O [LogicCommons](https://www.logiccommons.com/calculators/tax-aware-rebalancing-calculator)).

## 3. Construction: what survives out of sample

| Finding | Source |
|---|---|
| DeMiguel, Garlappi and Uppal repeated with 20 more years and risk parity added: nothing beats equal weight significantly and systematically after 50 bps costs. Longer windows and longer holding do not change it | P [Gelmini and Uberti, 2024](https://doi.org/10.1016/j.inteco.2024.100525) |
| 21 methods, eight universes, 2008 to 2025, costs and a joint bootstrap test: no method is better than equal weight in a robust way. Optimisers do look better in mixed asset classes than among similar shares | P [Sarmiento-Laya and Fernández-Navarro, 2026](https://doi.org/10.3390/math14213941) |
| Hierarchical methods against older risk methods in the US and Brazil, 2011 to 2025: no evidence that they win, and they trade more. Minimum variance has the lowest risk in both | P [Trucíos, 2026](https://doi.org/10.1007/s00181-026-02900-x) |
| Minimum variance on 100 US shares, 1986 to 2019, annual volatility: equal weight 18.1%, sample 11.9%, linear shrinkage 11.8%, nonlinear shrinkage 11.8%, weighted to recent days 11.4%, that plus shrinkage 11.2%. With 1,000 shares shrinkage matters much more: 9.9% against 6.5% | P [Tan and Zohren, 2023](https://arxiv.org/html/2012.05757v2) |
| Mixing an estimated portfolio with equal weight beats both in most tests | P [Tu and Zhou, 2011](https://guofuzhou.github.io/TZ_JFE_10.pdf), P [Lassance and others, 2023](https://doi.org/10.1080/07350015.2023.2256801) |
| Fat tails make estimated portfolios worse than normal theory says, so hold less of them | P [Kan and Lassance, 2025](https://doi.org/10.1017/s0022109025101622) |

What this means here: equal weight is the benchmark for every method; minimum variance is offered as "lower risk", never as "higher return"; the reader gets a control that pulls any method towards equal weight; and a method is called better only when a test for having tried many says so.

## 4. Rebalancing

- Vanguard, 10,000 simulations of a 60/40 fund: trading only when 2 points off target and then back to 1.75 points costs about a third of quarterly rebalancing and a quarter of monthly, and is worth 5 to 21 bps a year to the holder. P [Vanguard](https://corporate.vanguard.com/content/dam/corp/research/pdf/the_rebalancing_edge_optimizing_target_date_fund_rebalancing_through_threshold_based_strategies.pdf), P [JPM, 2025](https://doi.org/10.3905/jpm.2025.51.9.183)
- ETF portfolios: wide relative bands did best; daily rebalancing did worst because of costs. P [Bányai and others, 2024](https://doi.org/10.3390/jrfm17120533)
- The rebalance day alone moves results. Twice-yearly momentum portfolios differ by about 4.4% a year from the average of all their possible days, low volatility by 1.1%. Splitting the money over the days removes it. P [Hoffstein and others, 2019](https://doi.org/10.3905/jii.2019.1.070), O [Newfound](https://blog.thinknewfound.com/2019/11/the-dumb-timing-luck-of-smart-beta/)

## 5. Risk forecasts and how to test them

- **Bias statistic:** the standard deviation of return divided by forecast volatility. It should be 1, within 1 ± √(2/T). O [Axioma](https://edge.sitecorecloud.io/simcorp1-simcorp-pc2b-5212/media/Project/SimCorp/SimCorpCom/Files/Axioma-Research-papers/How-to-evaluate-a-risk-model-(2019).pdf). MSCI finds a volatility half-life of 21 days best for daily factor risk ([USE4D](https://pdfcoffee.com/barra-predicting-risk-at-short-horizons-pdf-free.html)).
- **VaR:** Kupiec for how many breaches, Christoffersen for whether they cluster. Plain history gets the count right and fails on clustering; simple Cornish-Fisher and RiskMetrics also struggle. P [Happersberger and others, 2020](https://doi.org/10.1111/eufm.12256)
- **Expected shortfall:** Acerbi and Székely's second test, Z₂ = Σ Xₜ·Iₜ / (T·α·ESₜ) + 1, expected 0 and negative when risk was too low. P [MSCI, 2014](https://msci.com/resources/research/articles/2014/Research_Insight_Backtesting_Expected_Shortfall_December_2014.pdf)
- **Correlation in a fall:** condition on the worst days of the market. US and foreign shares: −17% in the best 1% of months, +87% in the worst 1%. P [Page and Panariello, 2018](https://www.tandfonline.com/doi/full/10.2469/faj.v74.n3.3). Short government bonds diversify less since 2020. P [Sakurai and Kurosaki, 2022](https://doi.org/10.1080/14697688.2022.2114930)

## 6. Stress

- The standard is a menu of past crises plus own shocks (PORT, Nitrogen, YCharts). The better new tools also spill one shock over to the other holdings and say how much of a replay is estimated.
- Reverse stress: the most likely set of moves that loses a given amount. For normal returns it has a closed form, already in our engine. Vine copulas and extreme-value versions exist and need far more data. P [2024](https://arxiv.org/html/2404.00109v1), P [Packham and Woebbeking](https://doi.org/10.25673/101749) on correlation stress

## 7. Attribution

- Contribution explains the portfolio's own return; attribution explains the gap to a benchmark. The CFA Institute asks for both to be shown and kept apart. O [guide](https://rpc.cfainstitute.org/sites/default/files/docs/research-reports/guide-for-return-attribution-reporting_online.pdf)
- Period effects do not add up over time. Carino, Menchero and GRAP each fix that; a worked example with numbers is at [portfolio-lab.net](https://portfolio-lab.net/knowledge/multi-period-attribution-linking), used as a test for our engine.
- "What did my own trades add?" compares the portfolio with itself had nothing been traded. Only Capitally offers it to private investors.

## 8. Choosing among many

- PBO and the deflated Sharpe ratio are in our engine. For "is the best of these methods better than equal weight?", White's Reality Check with a stationary bootstrap is the direct test, and is what the 2026 comparison of 21 methods used. P [White, 2000](https://doi.org/10.1111/1468-0262.00152), P [PBO](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)

## 9. Planning

- Chance of success ignores how bad failure is. Show the chance and the size of the cut side by side, not multiplied together. P [Blanchett, 2022](https://doi.org/10.1080/0015198x.2022.2129947), O [Kitces, 2021](https://www.kitces.com/blog/multidimensional-abstraction-to-communicate-monte-carlo-simulation-probability-and-magnitude-of-success/)
- Guardrails: raise spending when the risk of the plan falls to a floor and cut it when it reaches a ceiling, both set by the reader. O [Kitces, 2021](https://www.kitces.com/blog/risk-based-monte-carlo-probability-of-success-guardrails-retirement-distribution-hatchet/)
- FI Calc shows the shares of futures with a large spending drop and with a small end value, free. O [ficalc.app](https://ficalc.app)

## 10. Tax

- Loss harvesting gives most of its benefit early and fades to little after about five years without new money. P [AQR](https://www.aqr.com/-/media/AQR/Documents/Journal-Articles/AQR-The-Tax-Benefits-of-Direct-Indexing.pdf)
- Highest cost first is the usual lot rule in that work. A broker's own "minimum tax" may prefer a large long-term gain to a small short-term one, so the lots should be shown.

## 11. Open source, for formulas and golden numbers

| Library | Licence | Use |
|---|---|---|
| [skfolio](https://skfolio.org/user_guide/optimization.html) | BSD-3 | Development only: golden weights for minimum variance, maximum Sharpe, minimum CVaR, risk budgets, HRP |
| [Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib) | BSD-3 | Second source for the same |
| [Ghostfolio](https://github.com/ghostfolio/ghostfolio), Portfolio Performance | Copyleft, not checked again | Ideas and their bug reports only; no code |

## 12. How the best ones look

- Sumble, the target picture in [product-design-rules](https://github.com/smmd999/product-design-rules): one table that fills the page, a filter bar above it, a panel on the right for the chosen row, no outlines round cards, no small capitals, one accent.
- PORT puts one question on each tab. The new risk tools lead with a pair of bars for each holding: money and risk.
- MEDGE writes the answer first ("SPY carries 92% of the risk with 60% of the money") and puts the statistics under it.

## 13. Second pass (2026-12-25)

Read to find what the first pass missed: release notes of 2026, fund tools, optimisers, tax and income tools, and requests by users. Letters as at the top. Prices are as shown on the day. "Not seen" in the tracker means not seen in what is listed here.

### What it says

1. **The gap is control, not analysis.** Our pages answer more than most paid ones. What people pay for beyond them is their own measures, pages, filters, saved views, limits and assumptions.
2. **Practical limits separate a real optimiser from a demo.** Number of holdings, smallest trade, limits that bend and an explanation when nothing fits are standard at Axioma and Barra. No private-investor tool read here has all of them.
3. **Fund managers pay for sizing.** Price targets with chances, the size they imply, and what the held sizes did against that. No private-investor tool read here offers it.
4. **A target is not a plan.** The newest tax tools show several routes to it (now, slowly, with new money, within a gain limit), with the cost of each.
5. **One scenario figure is out of date.** Newer stress tools give a range, and let the reader set swings, correlation and length.
6. **Tools now say when a result rests on luck of dates**, but not when it rests on having tried many. That stays our opening.
7. **How often you rebalance matters more than which risk measure you pick**, in one 2026 comparison on US sector funds. More risk measures are offered for control, not as a promise.

### Products read

| Product | Price | What the first pass missed | Read |
|---|---|---|---|
| testfolio | Free; Pro $12.50, Pro+ $25, Max $80 a month, yearly | Rule grids, buying on falls, money streams, year quilt, own metrics tab, own factors, changed symbols, portfolio as a symbol, matching factors | O [changelog](https://testfol.io/changelog), [pricing](https://testfol.io/pricing) |
| portfolio-lab.net | Beta, with a Pro plan; price not read | Own rules drawn as edited, own signal file, fixed loan with margin call, index copied with few names, entry timing, hedging with several instruments | O [what's new](https://portfolio-lab.net/whats-new) |
| ArthaPilot | Free with limits; Pro, price not read | Four routes to a target, account placement, six kinds of monitor, decision record, sale planner, chance one beats another, limits on results | O [changelog](https://www.arthapilot.com/docs/changelog) |
| Capitally | $7, $13, $27 a month (first pass) | Filters and views, ten benchmarks, discounted returns, command box, import that guesses columns, lots kept through moves, look inside funds, risk report | O [changelog](https://www.mycapitally.com/changelog) |
| Portfolio Performance | Free, open source | 48 kinds of widget, dashboards by the reader | O [manual](https://help.portfolio-performance.info/en/reference/view/reports/performance/dashboard/), T [Capitally](https://www.mycapitally.com/blog/best-private-portfolio-tracker) for the count |
| Koyfin | Premium $79 a month, yearly | Own formulas, linked widgets, saved table views | O [dashboards](https://www.koyfin.com/help/mydashboards-myd/), T [review](https://tradingview-alternatives.com/koyfin-review/) |
| PortfoliosLab | Max $75 a month, yearly | Nested clusters and Schur only in the dearest plan | O [subscription](https://portfolioslab.com/subscription) |
| Alpha Theory | By quote | Sizes from targets and chances; held against suggested | O [post](https://alphatheory.com/blog/built-for-sizing-rebuilt-for-what-comes-next) |
| SEI Novus, FactSet | By quote | Skill by decision, sizing and trading; trying changes at every level | O [Novus](https://www.novus.com/solutions/hedge-funds), O [PM Hub](https://www.factset.com/marketplace/catalog/product/factset-pm-hub) |
| Venn | By quote | Limits on exposures, locked holdings, a saved policy, own forecasts | O [Portfolio Lab](https://help.venn.twosigma.com/en/articles/2350645-feature-overview-optimization-and-portfolio-lab) |
| Axioma, Barra Optimizer | By quote | Limits that bend, order of limits, whole lots, names count, what each limit did to each weight | O [Axioma guide, 2020](https://studylib.net/doc/27675412/axiomaportfoliooptimizer-apiguide-2020.2.0), O [Barra](https://www.msci.com/documents/10199/7bcc8d27-1780-4385-85dd-19fad2667435) |
| Clearwater Factor Risk Lens | By quote | Effect of an order on factor risk before it is placed | O [page](https://cwan.com/solutions/factor-risk-lens/) |
| MantaRisk | Not read | All portfolios on one page, those near a limit first; most return for a set tail risk | O [release notes](https://www.mantarisk.com/docs/release-notes) |
| Komaris | $19.99, $34.99 a month | Scenario by severity, correlation and length | O [site](https://komaris.io/) |
| Orion Risk Intelligence | $275 a month | Over 100 scenarios | O [page](https://orion.com/advisor-tech/risk-intelligence) |
| Frec, Vise, Quorus, Parametric, Orion | Frec from 0.09% a year; AssetMark from 0.50% | Own index, tilts and exclusions, limits on gains, large holdings unwound over years | O [Frec](https://frec.com/direct-indexing), [Vise](https://vise.com/direct-indexing), [Quorus](https://www.quorus.io/products/direct-indexing), [Orion](https://orion.com/wealth-management/custom-indexing), [AssetMark](https://www.assetmark.com/services/direct-indexing/) |
| Snowball, Simply Safe Dividends, DivTracker | $79.99 to $249.99; $468; $29.99 a year | Income calendar, forecast, safety | O [Snowball](https://snowball-analytics.com/dividend-tracker), T [comparison](https://topdividendtools.com/best-dividend-portfolio-tracker-2026.html) |
| ProjectionLab | $129 a year | Milestones and plans side by side | O [pricing](https://projectionlab.com/pricing) |

### Users

| What they ask for | Where |
|---|---|
| At least this Sharpe, then the most return: several conditions at once | U [r/LETFs](https://reddit.com/r/LETFs/comments/1icly3f/testfolio_now_has_a_portfolio_optimizer_tab_lots) |
| What each limit costs, instead of another optimiser | U [r/quant](https://www.reddit.com/r/quant/comments/1s42h6w/portfolio_optimization_most_used_methods_recently/) |
| One allocation over many accounts | U [Bogleheads](https://bogleheads.org/forum/viewtopic.php?t=472481) |
| The reason for each holding kept beside it | U [r/ValueInvesting](https://reddit.com/r/ValueInvesting/comments/1rjmbnv/an_actually_useful_tool_specifically_for_value) |
| Do my decisions follow my own principles? | U [Ghostfolio 6601](https://github.com/ghostfolio/ghostfolio/issues/6601) |
| Import that copes when a broker changes its file | U [Ghostfolio 6003](https://github.com/ghostfolio/ghostfolio/issues/6003) |

### Methods and evidence

- Lists of risk measures and limits to choose from: [skfolio](https://skfolio.org/user_guide/optimization.html) and [Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib), both BSD-3, so results can be checked against them.
- Trading several steps ahead: P [Boyd and others](https://web.stanford.edu/~boyd/papers/pdf/cvx_portfolio.pdf), with [cvxportfolio](https://github.com/cvxgrp/cvxportfolio). Views of any kind: [fortitudo.tech](https://github.com/fortitudo-tech/fortitudo.tech).
- Rebalancing frequency matters more than the choice of risk measure: P [Shah and others, 2026](https://www.mdpi.com/2227-9091/14/10/229), abstract only.
- Large single holdings and tax: P [Bouchey and others, 2026](https://www.pm-research.com/content/iijwealthmgmt/early/2026/06/12/jwm.2026.009.full.pdf), abstract only.
- Fall limits at multi-manager funds (5%, 7.5%): T [newsletter](https://youngandcalculated.substack.com/p/risk-management-inside-a-pod-how), second-hand.

### How far this went

Release notes were read in full or in large part for testfolio, portfolio-lab.net, ArthaPilot and Capitally; the rest from product pages, manuals and search extracts. Reddit and Bogleheads refused reading, so users are quoted from search extracts. PortfoliosLab's release notes and Venn's report guide could not be opened. Vendors' claims of extra return are their own and were not checked. No product was used by hand.

## How far the first pass went

About 25 pages were opened and read, and the passages that matter from about 70 more. Every area in the brief was covered, but the rule of three searches in a row with nothing new was met only for construction, rebalancing and prices of private-investor tools. Thinner: what Aladdin, Axioma and Barra contain beyond their brochures, currency handling, and glide paths. Reddit blocked two of three pages. Morningstar's own page blocked reading, so its price is second-hand.

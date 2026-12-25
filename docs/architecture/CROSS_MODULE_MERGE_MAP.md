# Cross-module merge map

Status: proposal for owner review, 2026-11-06; section 0 and stale paths refreshed 2026-11-08. Branch `main`, read as it stands with the large uncommitted batch. No code, tests or other docs were changed.

Path convention: paths in tables are under `backend/app/` unless they start with `frontend/`, `docs/` or `backend/`.

## 0. Status after cleanup (refreshed 2026-11-08; cleanup commit 7f03b270, frontend removal tag `pre-v2-frontend-removal`)

The legacy services and routes were deleted after this map was written, and the old v2 frontends were removed on 2026-11-06. Paths in the tables were checked against the tree on 2026-11-08. Legacy files and callers that no longer exist were dropped from the "Implementations" and "Callers affected" columns. The "Same maths?" prose still describes some deleted copies; read that as history.

What no longer exists:
- Root `services/` legacy files: `strategy_engine.py`, `portfolio_core.py`, `portfolio_var.py`, `var_engine.py`, `portfolio_optimize.py`, `quantitative_engine.py`, and the pca, regime, factor and volatility "intelligence" modules.
- Legacy routes: `api/labs.py`, `api/portfolio.py`, `api/screener_api.py`, `api/pca_eigenphysics.py`, `api/portfolio_risk_api.py`, `api/research_quantitative.py`, `api/ml_api.py` and the other root routes. Live Screener routes are in `api/screener_v2.py`.
- Frontends: `components/*-v2/`, `customPagePrimitives.jsx`, `registry.js` and the `/labs/*-v2` pages. Only `frontend/src/modules/ml/` and `frontend/src/modules/research/` remain.
- `services/shared/` was never created.

Closed by the deletions: decisions 8 and 15, sequence steps 20 and 21, deletion gates for legacy VaR, `services/ml/`, root pca/regime modules, `components/*-v2/` and `customPagePrimitives.jsx`, and the Cornish-Fisher finding. Row 16 (price simulators) lost its only code. Row 39 (workbench primitives) has no code left to merge; the rebuild uses `LabConfig`. Counts are now MERGE 29, ADAPTER 4, KEEP 6, closed 2.

Still true:
- `frontend/src/charts/RankList.tsx` exists. `Exhibit`, `KpiStrip`, `DataTable v2` and `frontend/src/charts/v2/` do not.
- Row 1 misses a fifth covariance copy: `services/pca_v2/core/cross_asset.py`.
- Studio keeps `services/studio/` and `studio_v2/`, so rows that name them are live.

### Portfolio after its rebuild (2026-12-25)

The rows below still name files of the first Portfolio backend. These are gone: `core/stats.py`, `attribution.py`, `correlation.py`, `performance.py`, `backtest.py`, `allocation.py`, `regimes.py`, `uploads.py`, `common.py` and every `feature_*.py`. What a later merge should call now:

| Row | Use |
|---|---|
| 1 Covariance | `portfolio_v2/core/covariance.py` (`covariance`, `expected`, `implied`, `black_litterman`), golden values against skfolio |
| 2 Loss limits | `core/risk.py` (`loss_now`, `loss_record`) |
| 7 Attribution | `pages/performance.py` (`by_group`), `core/risk.py` (`shares`, `drivers`) |
| 9 Trees | `core/construction.py` (`tree`) |
| 10 Simulation | `core/simulate.py` (compiled) |
| 12 Deflated Sharpe | `core/evidence.py` (`deflated`), with the real count of tries |
| 17, 19, 21 Weights, HRP, risk budgets | `core/construction.py`; Studio's Validate uses it already. HRP takes the linkage as a setting, Ward by default (decision 5) |
| 20 Black-Litterman | `core/covariance.py` |
| 22 Kelly | `core/compare.py` (`bet_size`) |

### Merges the Screener carries

Screener is the first module rebuilt, so it pays for these shared pieces. Later modules (Factors, Volatility, PCA, Portfolio, Studio) bring their own merges.

| Order | Merge | Map steps | Why Screener needs it | Gate |
|---|---|---|---|---|
| 1 | Chart kit and UI: `Exhibit`, `KpiStrip`, `DataTable v2`, shared `RankList` | 18 | Every Screener page is built from them | Visual baselines; ML moved onto the same kit |
| 2 | Validation statistics with golden fixtures first: DSR, PBO, purged CV, Monte Carlo into ML Validate | 0 to 4 | Test page sends returns to Validate; Screener's `cscv_pbo` becomes an adapter | Golden values match before and after |
| 3 | Trial ledger | 15 | Deflated Sharpe needs the true count of screens tried | Decision 4 |
| 4 | Formula adapter on `signal_lang` | 16 | One formula language; needs the data path of step 11 only for what it reads | Screener formula tests and `test_research_v2_signals.py` |
| 5 | Scheduler and alerts | 17 | Monitor page; ML daily refresh reuses it | Decision on delivery (Apprise) |

Not carried by Screener: execution and covariance kernels (steps 5, 6), optimisers and risk (7, 8), HAC and bootstrap (9), regime filter (10), the data, universes, uploads and jobs merges (11 to 14). Screener's cost loop (`core/backtest.py::simulate`) stays until step 5 runs for Factors.

### Decided defaults (section 8)

| Decision | Default |
|---|---|
| 1 PBO convention | ML's form (logit of rank/(N+1)) |
| 4 Trial ledger owner | Research store (`services/research_v2/store/ledger.py`) |
| 6 Deflated Sharpe trial variance | Cross-trial variance, as Research does |
| 5 HRP linkage default | Ward |

## 1. Decided constraints (carried in, not reopened)

- PCA, Factors, Portfolio and Volatility stay modules with their own pages. Only duplicated features merge.
- One formula language: Research `services/research_v2/core/signal_lang.py`. The Screener formula engine becomes an adapter (`docs/reviews/product/SCREENER_V2_PRODUCT_REVIEW.md`, parity row 39 and section 9).
- ML Validate owns Monte Carlo and PBO (`docs/reviews/product/SCREENER_V2_PRODUCT_REVIEW.md`, cut list). Validate also owns purged cross-validation and deflated Sharpe (section 2, "Prove it honestly").
- Shared across modules (section 9): lab workspace, chart kit v2, DataTable v2, treemap, waterfall, RankList, universes and secure uploads (ML `services/ml_v2/core/uploads.py`), verified pages (ML `/ml/verified`), trial ledger (ML A1.6, still open), ticker quick-look drawer (new), scheduler and alerts (Screener SQLite), strategy studio (ML).
- UI targets (`docs/plans/ML_CINEMA_PLAN.md` section 9): one `Exhibit`, `KpiStrip`, `RankList`, `DataTable v2`. Current state: `Exhibit` and `KpiStrip` do not exist, `frontend/src/charts/v2/` does not exist, `frontend/src/charts/RankList.tsx` exists.

## 2. Method and evidence

- codebase-memory: `index_status` reports ready, 17,630 nodes and 66,592 edges. `AGENTS.md` quotes 18,129 and 63,414, so that figure is stale. One `search_graph` query ran ("deflated sharpe"). Caller mapping used `rg` imports and direct reads, not `trace_path`.
- Function bodies were read for: deflated Sharpe, PBO, covariance and shrinkage, HRP, Black-Litterman, bootstrap, VaR and CVaR, backtest cost loops, point-in-time fundamentals, uploads, formula engines, job stores, export helpers.
- Reachability: `backend/main.py` mounts only v2 routers, `routers/studio.py` and a few data routes (`api/markets.py`, `api/prices.py`, `api/options.py`). The root legacy routes that this bullet used to list were deleted.
- Review docs in `docs/reviews/code/` were treated as possibly stale. Example: `docs/reviews/code/ML_V2_REVIEW.md` cites `components/ml-v2/registry.js` (2,361 lines). That file is not in the tree; `frontend/src/components/ml_v2/` holds visual components only.
- Verdict labels: "Same" means both bodies were read and the maths matches. "Same formula, different defaults" means the maths matches but outputs differ. "Look-alike" means the same job with different maths. "Unverified" means not read end to end.

## 3. Module map

| Module | Backend | Mounted routes (`backend/main.py`) | Frontend |
|---|---|---|---|
| ML | `services/ml_v2/` | `api/ml_v2.py` | `frontend/src/modules/ml/`, `/ml` |
| Research | `services/research_v2/` | `api/research_v2.py`, `api/research_v2_reports.py`, `api/research_v2_signals.py`, `api/research_v2_projects.py` | `frontend/src/modules/research/`, `/research` |
| Screener | `services/screener_v2/` | `api/screener_v2.py` | none (removed; rebuild at `/screener`) |
| PCA | `services/pca_v2/` | `api/pca_v2.py` | none (removed) |
| Factors | `services/factors_v2/` | `api/factors_v2.py` | none (removed) |
| Volatility | `services/volatility_v2/` | `api/volatility_v2.py` | none (removed) |
| Portfolio | `services/portfolio_v2/` | `api/portfolio_v2.py` | none (removed) |
| Studio | `services/studio/`, `studio_v2/` | `routers/studio.py`, `studio_v2/router.py` | `components/studio/`, `/studio`, `/labs/studio` |

Frontend chart kit: `frontend/src/charts/` (about 20 chart components, no `v2/`). Frontend tables: `frontend/src/modules/research/outputs/tables.tsx`.

## 4. Capability families

Action key: MERGE = one implementation kept, others removed or made adapters. ADAPTER = one implementation exists and other modules call it through a thin wrapper. KEEP = different maths on purpose, or a different product.

Counts: 41 families. MERGE 29, ADAPTER 4, KEEP 6, closed 2 (rows 16 and 39, after the deletions).

| # | Capability | Implementations (under `backend/app/`) | Same maths? | Owner | Action | Callers affected | Risk | Size |
|---|---|---|---|---|---|---|---|---|
| 1 | Covariance and shrinkage | `services/portfolio_v2/core/covariance.py::covariance_matrix` (LW, OAS, EWMA, factor, Gerber, DCC, eigen); `services/pca_v2/core/pca_math.py::covariance_estimator` (LW, OAS, MCD, EWMA); `services/volatility_v2/core/covariance.py::covariance_estimates` (sample, EWMA, LW, OAS); `services/ml_v2/core/allocation.py::covariance_matrix` (sample, LW, OAS, EWMA, rmt) | LW and OAS: same (sklearn in all four). EWMA: same idea, different parameters (lambda 0.94 vs half-life 63), different centring, and only Volatility applies the reliability correction. Legacy LW: hand-coded constant-correlation target, look-alike, not sklearn's estimator | Portfolio v2 (widest menu) | MERGE into shared kernel; PCA, Vol, ML call it | PCA model, Vol `budget_forecasts`, ML allocation | M | M |
| 2 | Risk: VaR, CVaR, component and stressed VaR | `services/portfolio_v2/core/stats.py::value_at_risk_methods`; `studio_v2/portfolio_risk/var_engine.py::VaREngine.compute` | Univariate historical and normal: same concept, different inputs. Cornish-Fisher: `services/strategy_engine.py:292-296` subtracts 3 from pandas excess kurtosis, while `services/var_engine.py:209` and `services/portfolio_v2/core/stats.py:162` use excess kurtosis directly, so the strategy_engine version double-counts. Component and incremental VaR are duplicated in `var_engine` and `portfolio_var` | Portfolio v2 | MERGE into one risk kernel | `api/portfolio.py:1931` (`strategy_engine`), `studio_v2/portfolio_risk/limits.py` | H (live legacy routes; fix changes numbers) | L |
| 3 | Volatility forecasting (GARCH family, HAR, EWMA forecasts) | `services/volatility_v2/core/garch.py` (GARCH, FIGARCH, realised GARCH via arch); `services/volatility_v2/core/har.py::expanding_forecasts`; `services/volatility_v2/core/midas.py::fit_midas`; `services/ml_v2/core/volatility.py::arch_family_vol_models`, `_gjr_variance`, `_ewma_next_variance`, `run_vol_forecasting` | Both ML and Vol fit GARCH through arch with different specs. Equality of estimates unverified. ML EWMA recursion matches the legacy one (look-alike, lambda 0.94) | Volatility v2 | ADAPTER: ML calls Vol's GARCH and HAR | ML vol feature, Vol features | M | M |
| 4 | Regime kernel: causal HMM forward filter and fitting | `services/ml_v2/core/regimes.py::forward_filter` (diagonal GaussianHMM); `services/factors_v2/features/feature_04.py::forward_filter` (full-covariance GaussianHMM); `services/volatility_v2/core/regimes.py::_emissions`, `_filter`, `_fit_hmm`, `filtered_regimes` | Forward recursion: same in ML, Factors and Vol (log-space filter over past observations; read ML and Factors bodies, Vol body partly). Fitting differs (diagonal vs full covariance, iterations, standardisation) | Volatility v2 (decision 7) | MERGE (kernel only) | ML regimes, Factors feature 04, Vol regimes | M | M |
| 5 | Regime products: labels, rule and macro states | `services/portfolio_v2/core/regimes.py::causal_regimes` (HMM, Hamilton, VIX bins), `regime_allocations`, `regime_conditional_cov`; `services/research_v2/core/regime.py::regime_labels`, `run_regime`; `services/pca_v2/core/regimes.py::rolling_pca_metrics`, `bai_perron_breakpoints` | No. Different state definitions on purpose | Each module | KEEP | Each module's regime feature | L | S |
| 6 | Factor regressions (OLS and panel) | `services/research_v2/core/stats.py::ols` (nonrobust, HAC, cluster); `services/research_v2/core/estimators.py::fama_macbeth`, `panel_regression`; `services/factors_v2/core/stats.py::ols_beta`, `predictive_regression`; `services/portfolio_v2/core/stats.py::newey_west_regression`; `services/volatility_v2/core/performance.py::ols_hac_fast` | Point estimates: same OLS in all, read only at signature level, so line-level equality unverified. Standard errors differ (HAC lags 4, 3 or n^(1/3)) | Research stats | MERGE into shared stats (see row 23 for HAC) | Research estimators, Factors features, Portfolio attribution | M | M |
| 7 | Factor and risk attribution | `services/portfolio_v2/core/attribution.py::brinson_fachler`, `risk_attribution_xsr`, `linked_effects`, `factor_attribution`, `sector_selection_null`; `studio_v2/backtest/attribution.py::factor_attribution`; `services/volatility_v2/core/covariance.py::portfolio_attribution` (Euler); `services/screener_v2/core/macro.py::macro_regime_attribution` | Brinson, Euler risk and regression attribution are different maths. The two `factor_attribution` regressions look alike; not compared line by line | Portfolio v2 | KEEP (products). Compare the two `factor_attribution` functions before any change | Portfolio features, Studio backtest | L | S |
| 8 | PCA: eigen decomposition, Marchenko-Pastur, eigenvalue blending | `services/pca_v2/core/pca_math.py::eig_sorted`, `mp_threshold`, `blend_covariance`; `services/pca_v2/core/model.py`; `services/pca_v2/core/factors.py::hierarchical_pca` | eigh-based decomposition: same maths. Legacy centring and sorting unverified per copy. MP threshold only in PCA v2 | PCA v2 | MERGE into PCA kernel; legacy copies retire | PCA features | M | M |
| 9 | Clustering, correlation networks and hierarchy | `services/portfolio_v2/core/correlation.py::mantegna_mst`, `correlation_hierarchy`, `network_edges`, `leading_eigenvalue_series`; `services/portfolio_v2/core/performance.py::fast_network_edges_from_corr`, `rolling_leading_eigenvalue`; `services/ml_v2/core/allocation.py` (KMeans on correlation, linkage for HRP) | Linkage-based clustering: same concept with different objects (MST vs linkage). KMeans in ML and Factors: same algorithm, different k rule | Portfolio v2 (networks); PCA for eigen | MERGE network and linkage helpers into one shared helper | Portfolio features, ML allocation, Factors labs | L | S |
| 10 | Backtest execution and costs (drifted weights, next-session fills, bps) | `services/ml_v2/core/portfolio.py::execute_portfolio`; `services/factors_v2/core/backtest.py::execute_targets` (adds borrow); `services/screener_v2/core/backtest.py::simulate` (cost by fixed-point iteration); `services/portfolio_v2/core/backtest.py::walk_forward` (rebalance schedule, no cost loop) | Same maths in ML, Factors and Screener. Each solves for the surviving share q with q + fee * sum\|q*target - drift\| = 1 (brentq in ML and Factors; iteration on c = 1 - q in Screener). Differences: borrow (Factors only), solver, error handling | Portfolio v2 with a shared kernel | MERGE | ML backtests, Factors backtest feature, Screener Test (routes through Validate) | M | M |
| 11 | Walk-forward and purged cross-validation | `services/ml_v2/core/validation.py::chronological_purged_split`, `purged_date_folds` (sklearn TimeSeriesSplit gap); `services/ml_v2/core/cpcv.py::purged_complement`, `run_cpcv_engine`; `services/ml_v2/core/validate_signal.py::cpcv_model_paths`, `oos_predictions`; `services/ml_v2/core/validate_engine.py::block_cpcv`; `studio_v2/optimizer/validation.py::TemporalValidationService.run_cpcv`, `run_walk_forward`, `_purged_train_indices`; `studio_v2/optimizer/cross_validation.py::OptimizerCrossValidation`; `services/research_v2/reports.py::run_validation` (purge in days) | Same concept, different purge rules and units. ML cpcv purges both sides in rows (horizon + embargo). ML `purged_date_folds` purges one side (sklearn gap). Studio purges 21 days plus embargo. Research purges holding months * 31 plus embargo days. Portfolio `walk_forward` is a rebalance schedule, not validation | ML Validate (decided) | MERGE into ML Validate; Studio and Research call it | `studio_v2` router, `api/research_v2_reports.py` | H (validation numbers change) | M |
| 12 | Deflated Sharpe and probabilistic Sharpe | `services/ml_v2/core/stats.py::deflated_sharpe_probability`; `services/portfolio_v2/core/stats.py::probabilistic_sharpe`, `deflated_sharpe_ratio`, `min_track_record_length`; `services/studio/advanced_validation.py::sharpe_evidence` (called at `routers/studio.py:1891`); `services/research_v2/core/ledger_math.py::deflated_sharpe_hurdle` | ML, Studio and Research hurdle: same Bailey and Lopez de Prado formula (expected-max term identical). Portfolio: same PSR form, but its default trial variance is 1/(n-1), which is estimator variance, not cross-trial variance. Research ledger uses the cross-trial variance (`services/research_v2/store/ledger.py:27`), so the two modules disagree by default | ML Validate (decided) | MERGE | `routers/studio.py`, Portfolio `feature_02`, Research ledger and projects API, ML features | M | S |
| 13 | Probability of backtest overfitting (CSCV) | `services/ml_v2/core/stats.py::cscv_pbo`; `services/screener_v2/core/backtest.py::cscv_pbo`; `services/portfolio_v2/core/stats.py::pbo_cscv` (sampling cap 5,000 combinations); `services/research_v2/core/ledger_math.py::pbo_cscv` (tie half-count, +1 smoothing); `services/research_v2/reports.py::pbo_cscv` (rank percentile <= 0.5) | ML, Screener and Portfolio: same statistic (logit of relative out-of-sample rank rank/(N+1); share of logits <= 0). Research ledger: same loop, different rank smoothing, so values differ. Research reports: different cut, a different statistic | ML Validate (decided) | MERGE | ML feature 01 and validate, Screener `feature_05` (`cscv_pbo` table), Portfolio `feature_02`, Research ledger (`api/research_v2_projects.py`), Research reports (`api/research_v2_reports.py`) | M (ledger numbers shift) | S |
| 14 | Bootstrap resampling | `services/research_v2/core/stats.py::stationary_bootstrap_means`, `bootstrap_mean_pvalue` (arch); `services/portfolio_v2/core/stress.py::stationary_block_bootstrap_paths` (arch); `services/portfolio_v2/core/stats.py::politis_romano_block` (arch); `services/volatility_v2/core/performance.py::stationary_bootstrap_jit` (numba, own RNG); `services/pca_v2/core/bootstrap.py::block_bootstrap_sample` (circular, fixed 21); `services/ml_v2/core/allocation.py::block_bootstrap` (linear, fixed 10); `services/factors_v2/features/feature_07.py::_stationary_bootstrap_equity`; `studio_v2/backtest/monte_carlo.py::bootstrap_paths` | Research and Portfolio: same (arch StationaryBootstrap). Volatility numba kernel: same family, own RNG, not compared with arch. PCA and ML: fixed-block schemes, circular vs linear; whether intentional is unverified | ML Validate (kernel shared) | MERGE on the arch-based kernel (decision 13 for fixed-block schemes) | Research features, Portfolio stress, Vol features, PCA bootstrap, ML allocation, Factors feature 07, Studio | M | S-M |
| 15 | Monte Carlo path generators (validation) | `services/ml_v2/core/validate_engine.py::block_monte_carlo`; `studio_v2/backtest/monte_carlo.py::bootstrap_paths` | Bootstrap-style return resampling in ML and Studio: same concept. Legacy resampling scheme unverified | ML Validate (decided) | MERGE | ML validate, Studio router | M | M |
| 16 | Model-based price simulators (GBM, Heston, jump diffusion) | none left (`services/quantitative_engine.py` deleted) | Different models on purpose | none | CLOSED, code deleted | none | L | S |
| 17 | Portfolio optimisers (min variance, max Sharpe, constrained, Markowitz) | `services/ml_v2/core/allocation.py::optimize`, `minimum_variance`, `nco_weights`; `services/portfolio_v2/core/construction.py::optimize_portfolios`, `cvar_minimize`, `min_cvar_target`; `services/pca_v2/core/optimization.py::optimize`; `services/pca_v2/core/analytics.py::optimize_portfolio`; `services/studio/portfolio.py::optimize_portfolio` | Max Sharpe and min variance are the same concept; line-level equality unverified. CVaR minimisation is a different objective and stays in Portfolio | Portfolio v2 (construction) | MERGE | ML allocation, PCA optimise, Studio router | H | L |
| 18 | Parameter search and multi-objective (Studio) | `studio_v2/optimizer/multi_objective.py::optimize`, `frontier`; `studio_v2/optimizer/search.py` | Searches over strategy parameters, not portfolio weights | Studio | KEEP | Studio optimiser | L | S |
| 19 | Hierarchical risk parity (HRP) | `services/ml_v2/core/allocation.py::hrp_weights` (ward linkage default); `services/portfolio_v2/core/construction.py::_hrp_weights` (single linkage); `services/ml_v2/core/allocation.py::run_hrp_optimizer` | Same bisection algorithm (both split the ordered leaves in half and allocate by inverse cluster variance; both read). The default linkage differs (ward vs single), so the same universe gives different weights | Portfolio v2 (decision 5) | MERGE, one function with a linkage parameter | ML allocation, Portfolio construction | M | S |
| 20 | Black-Litterman posterior | `services/portfolio_v2/core/construction.py::black_litterman`, `black_litterman_weights`; `services/pca_v2/core/allocation.py::black_litterman_posterior`; `services/factors_v2/features/feature_10.py::_black_litterman_factor`, `_black_litterman_rows` | Portfolio and PCA: same algebra (precision form, prior tau * Sigma, Omega from views); both read. Default Omega differs (Portfolio diag(P tau Sigma P'); PCA tau * row Sigma row / confidence^2). Factors and legacy not compared | Portfolio v2 | MERGE (posterior kernel); views adapter per module | PCA features, Factors feature 10 | M | S |
| 21 | Risk parity and risk budgets | `services/volatility_v2/core/allocation.py::risk_budget_weights` (general budgets, log barrier); `studio_v2/algorithm_lab/portfolio_composer.py::_risk_parity` (body unverified) | Equal-risk-contribution objective in portfolio_core and Vol. Vol generalises to budgets (ERC is budgets = 1/n). Line-level equality unverified | Portfolio v2 | MERGE (Vol's budget function as kernel) | Vol allocation, Studio | M | S |
| 22 | Kelly sizing | `services/portfolio_v2/core/allocation.py::kelly_sizing`, `turnover_optimal_kelly`; `services/volatility_v2/core/budget_forecasts.py::kelly_target` | Unverified line by line; likely the same growth-optimal fraction | Portfolio v2 | MERGE | Portfolio, Vol | L | S |
| 23 | Newey-West HAC covariance | `services/research_v2/core/stats.py::nw_se` (Bartlett, lag 4); `services/pca_v2/core/stats.py::newey_west_se` (statsmodels cov_hac, 3 lags); `services/volatility_v2/core/stats.py::newey_west_lrv` (numba, bandwidth n^(1/3)); `services/volatility_v2/core/performance.py::ols_hac_fast`; `services/portfolio_v2/core/stats.py::newey_west_regression` (4 lags) | Same Bartlett kernel family. Wrappers differ (mean SE, regression SE, long-run variance) and default lags differ, so numbers differ with the same kernel | Research stats | MERGE into shared HAC | Research estimators and reports, PCA features, Vol features, Portfolio attribution | M | S |
| 24 | Multiple-testing haircuts (Bonferroni, Harvey-Liu style) | `services/portfolio_v2/core/stats.py::harvey_liu_correction` (Bonferroni Sharpe test, labelled "not HLZ"); `services/research_v2/core/ledger_math.py::haircut_t` (Bonferroni on t-stat) | Same Bonferroni logic on different units (Sharpe vs t). Look-alike | ML Validate | MERGE (one module, two unit adapters) | Portfolio `feature_02`, Research ledger | L | S |
| 25 | BHY false discovery and literature thresholds | `services/research_v2/reports.py::bhy_adjust`; `services/research_v2/core/zoo.py` (HLZ card, around line 70) | No. BHY is an FDR procedure; the HLZ card is a threshold table | Research | KEEP | Research reports | L | S |
| 26 | VaR backtests (Kupiec, independence) | `services/volatility_v2/core/garch.py::var_backtests`; `services/ml_v2/core/volatility.py::kupiec_pvalue` | Kupiec LR statistic: same formula in Vol and ML (Vol read). `var_engine` and `portfolio_var` unverified line by line | Portfolio v2 risk kernel (row 2) | MERGE | ML and Vol volatility | L | S |
| 27 | Range-based volatility and Corwin-Schultz spread | `services/ml_v2/core/estimators.py::garman_klass_vol`, `yang_zhang_vol`, `corwin_schultz_spread`; `services/research_v2/core/panel.py::_range_volatility` (Garman-Klass, 63-day mean of variance), `_corwin_schultz`; `services/volatility_v2/core/estimators.py::volatility_estimators` (21-day range estimators; the file mentions Garman-Klass, exact set unverified); `services/screener_v2/core/estimators.py` (unverified) | Garman-Klass formula identical in Research (read); ML body not read in full. Corwin-Schultz in Research matches the standard 2012 expression; ML unverified. Windows and averaging differ | Volatility v2 | MERGE | Research panel, ML features, Vol features, Screener features | L | S |
| 28 | Data loading and point-in-time fundamentals | Seven `services/*/core/data_loader.py` (ml_v2, research_v2, screener_v2, pca_v2, factors_v2, volatility_v2, portfolio_v2). PIT: `services/ml_v2/core/data_loader.py::point_in_time_fundamentals` (lag 90, age cap 550, cutoff from `AS_OF_DATE`); `services/research_v2/core/data_loader.py::point_in_time_fundamental` (lag 90, age cap 550); `services/screener_v2/core/fundamentals.py::latest_fundamental_features`; `services/screener_v2/core/data_loader.py::latest_fundamentals`, `fundamental_history` | ML and Research PIT: same rule (filing lag, no backfill, age cap); both read. Screener uses a different rule and blanks vendor snapshot fields. Loaders share parquet readers and symbol normalisation but differ in defaults | Decision 2 (proposed: ML data loader for PIT, plus shared `market_data`) | MERGE into shared market data (plan in `docs/reviews/code/PLATFORM_CODE_10_BY_10_COMPLETE_SPEC.md` section 1; `services/shared/` does not exist yet) | Every module's features and APIs | H | L |
| 29 | Symbol parsing and universes | `parse_symbols` in six `core/data_loader.py` files (defaults 80 or 500; screener rejects dict input); `services/research_v2/universes.py::list_universes`, `select_symbols`; `services/screener_v2/core/state.py::save_universe`, `list_universes`, `get_universe`; `services/screener_v2/core/data_loader.py::store_universe_upload`; `services/ml_v2/core/data_loader.py::universe_label` | Not maths. Same job in about eight places. Silent-fallback differences unverified per copy | Decision 10 (proposed: Research `universes.py` as registry, ML presets stay) | MERGE | All v2 routers, frontend universe pickers | M | M |
| 30 | Uploads | `services/ml_v2/core/uploads.py` (`put_upload`, `parse_csv`, `_reject_formulas`; in memory, 24-hour TTL, 64 items, 10 MB, 250k rows); `services/pca_v2/core/uploads.py::save_upload`, `validate_frame`; `services/factors_v2/core/uploads.py::save_upload`; `services/volatility_v2/core/uploads.py::save_upload` (2 MB, sha256 ids); `services/portfolio_v2/core/uploads.py::save_upload`, `validate_records` (2 MB); `services/research_v2/core/data_loader.py::load_signal_upload`, `load_event_upload`, `load_instrument_upload`, `_safe_user_path`; `services/screener_v2/core/data_loader.py::store_universe_upload` (2 MB) | Not maths. ML rejects formula-leading cells and caps columns, rows and bytes. Others validate less (per module beyond the cited lines unverified) | ML (decided: `services/ml_v2/core/uploads.py`) | MERGE | Upload endpoints in all six modules, frontend upload widgets | M | M |
| 31 | Formula language | `services/research_v2/core/signal_lang.py` (`parse`, `evaluate`, `lookahead_check`, `combine_expr`; PIT, month by ticker); `services/screener_v2/core/formula.py` (`FormulaEngine`, `evaluate_formula`, `formula_templates`) | Both whitelist-parse expressions and overlap on rank, zscore, log, sqrt. Semantics differ: Screener works on a cross-section of snapshots, Research on monthly panels with time-series operators | Research `signal_lang` (decided) | ADAPTER (Screener formula becomes an adapter) | Screener expression bar, `api/research_v2_signals.py`, ML alpha custom features | M | M |
| 32 | Job lifecycle and run queue | `services/studio/jobs.py::JobStore` (JSON file; used by ML, PCA, Factors, Vol, Portfolio, Screener APIs and by Research at `api/research_v2.py:33`); `services/research_v2/store/db.py::Store.save_job`, `get_job` (SQLite jobs table) | Two job stores inside Research: `api/research_v2.py` writes both (lines 33, 69-76, 139-149) | Studio `JobStore` (decision 11) | MERGE | All v2 routers | H (persistence) | L |
| 33 | Domain stores (screens, schedules, projects, protected windows, versioned documents) | `services/screener_v2/core/state.py` (screens, runs, alerts, schedules; SQLite); `services/research_v2/store/db.py` (projects, preregistrations, shares; SQLite); `services/research_v2/core/holdout.py` (JSON protected windows); `studio_v2/shared/persistence.py::SQLiteStore` (generic versioned store) | Different records. `SQLiteStore` overlaps the Screener and Research SQLite tables in intent | Each module | KEEP | Each module | L | S |
| 34 | Trial ledger | `services/research_v2/store/ledger.py::ledger_stats`; `services/research_v2/store/db.py::Store.ledger`. ML says the trial ledger is "shared with Research" (`services/ml_v2/features/validate.py:47`) but has none. Screener records no trial count (no `trial` hits in `services/screener_v2/`) | One implementation exists | Research store (decision 4) | ADAPTER (ML Validate and Screener write trials into it) | Research projects API, future ML and Screener trials | M | M |
| 35 | Scheduler and alerts | `services/screener_v2/core/scheduler.py::ScreenScheduler`; `services/screener_v2/core/state.py::set_schedule`, `claim_due_schedules`, `schedule_result`; `services/screener_v2/core/alerts.py` | Different alert sources. Only the schedule runner is shared in intent | Screener (decided) | ADAPTER (ML daily refresh calls it) | `api/screener_v2.py` (scheduler startup hook) | L | S |
| 36 | Export serialisation (CSV, TSV, JSON, ticker list) | `services/screener_v2/core/exports.py::build_export_payload`; `services/research_v2/reports.py::report_markdown`, `report_tex`; `frontend/src/charts/export.ts::downloadCsv`, `downloadText`, `downloadSvg`, `downloadBase64`; `frontend/src/modules/research/outputs/tables.tsx` (`CsvExport`, `PdfExport`); `frontend/src/components/volatility-v2/` (`ExportModal`); `frontend/src/components/factors-v2/` (`PdfDownload`) | Same serialisation job in backend and frontend. Byte-level equality unverified | Shared export (Screener `exports.py` as base) | MERGE (serialisation only) | All modules' download buttons | L | S |
| 37 | Report composition (research report card, TeX and PDF; Studio recipes) | `services/research_v2/reports.py` (`grade_dimensions`, `referee_checklist`, `run_report_card`, `report_pdf`); `services/studio/reports.py::ReportComposer` (recipes, views, notes) | Different products | Research and Studio | KEEP | Research report and Studio report routes | L | S |
| 38 | Charts and tables | `frontend/src/charts/` (about 20 components incl. `Heatmap.tsx`, `Dendrogram.tsx`, `Waterfall.tsx`, `RankList.tsx`, `Forest.tsx`, `TimeSeries.tsx`, `Treemap.tsx`; no `v2/`); `frontend/src/modules/ml/views.tsx` (`MlWaterfall`, `MlDendrogram`, `LongHeatmap`, `MlBeeswarm`, `MlRankTable`, `CorrMap`); `frontend/src/modules/ml/pageViews.tsx`; `frontend/src/modules/research/outputs/plots.tsx` (`ForestView`, `CorrelationMap`, `DensityView`, `QQView`, `HistogramView`); `frontend/src/modules/research/outputs/tables.tsx::DataTable`; `frontend/src/components/{screener,pca,volatility,factors,portfolio}-v2/customPagePrimitives.jsx` (each redefines Heatmap, DataTable, MetricDeck, Waterfall or TimeSeries) | Heatmap, waterfall, dendrogram, forest and table: same visual forms, separate implementations. Look-alike visuals, same job | ML cinema kit (`docs/ML_CINEMA_PLAN.md` sections 4 and 9) | MERGE into kit v2 (`Exhibit`, `KpiStrip`, `RankList`, `DataTable v2`) | All module pages | M-H (UI regressions; needs visual baselines) | L |
| 39 | Lab workbench primitives and per-module registries | none left (`components/*-v2/` deleted) | Not maths. Per-module tokens, renderers and input contracts repeat the backend manifests (the review docs say the same) | Shared workbench (ML cinema kit) | CLOSED; rebuild on `LabConfig` from backend manifests | none | H | L |
| 40 | API response and JSON-cleaning helpers | `services/ml_v2/core/common.py` (`clean_json`, `number_like`, `response`, `compact_records`, `matrix_records`); `services/research_v2/core/common.py` (`number`, `records`, `response`); `services/screener_v2/core/common.py` (`clean_json`, `number_like`, `response`, `records`, `matrix_records`, `access_meta`); `services/pca_v2/core/common.py`; `services/factors_v2/core/common.py`; `services/volatility_v2/core/common.py`; `services/portfolio_v2/core/common.py` | Same job in seven copies. NaN-to-null and error handling unverified per copy | Shared (`services/shared/`, new) | MERGE | All v2 routers and frontend parsers | L-M | S-M |
| 41 | Summary metrics (Sharpe, drawdown, Sortino, omega, Calmar) | `services/ml_v2/core/performance.py::sharpe`, `max_drawdown`; `services/portfolio_v2/core/stats.py::performance_metrics`, `omega_ratio`, `calmar_ratio`, `ulcer_index`; `studio_v2/backtest/metrics.py::annualized_sharpe`, `PerformanceMetrics.compute_sharpe`; `services/research_v2/reports.py::_sharpe`; `services/screener_v2/core/validation.py::sortino_ratio_spec`; `services/ml_v2/core/validate_signal.py::sharpe_of` | Mean over standard deviation times sqrt(periods) in most. ddof, risk-free and annualisation defaults differ. Per-body equality unverified, so the same returns can give different numbers by module | ML performance (proposed) | MERGE | All modules' output tables | M | M |

## 5. Key findings the table cannot hold

- PBO appears five times. Three (ML, Screener, Portfolio) compute the same statistic. Research ledger and Research reports use different rules (`services/research_v2/core/ledger_math.py`, `services/research_v2/reports.py`). Pick one.
- Deflated Sharpe appears in four places with the same formula. The Portfolio default (`services/portfolio_v2/core/stats.py`, `deflated_sharpe_ratio`) uses estimator variance, not the cross-trial variance that Research uses (`services/research_v2/store/ledger.py:27`).
- Three purged-CV engines exist (row 11). Each uses a different purge unit. Results will not match until one is chosen.
- Three cost loops (row 10) solve the same equation. Merging them should reproduce NAV to floating-point tolerance. This is the safest early merge on the execution side.
- Covariance: Ledoit-Wolf and OAS are sklearn calls in four modules (`services/portfolio_v2/core/covariance.py`, `services/pca_v2/core/pca_math.py`, `services/volatility_v2/core/covariance.py`, `services/ml_v2/core/allocation.py`). The legacy constant-correlation LW is gone.
- Black-Litterman posterior matches between Portfolio and PCA. Only the default Omega differs.
- HRP: same algorithm, but ML uses ward linkage and Portfolio uses single linkage. The same universe gives different weights.
- Cornish-Fisher kurtosis bug: closed. `services/strategy_engine.py` was deleted.
- Job state is split inside Research: `services/studio/jobs.py` JSON store and `services/research_v2/store/db.py` SQLite table (`api/research_v2.py` writes both).
- Uploads: six implementations. ML's is the strongest (formula rejection, caps) and is the decided source.
- Frontend: the seven `customPagePrimitives.jsx` files were deleted with the old v2 frontends. `Exhibit`, `KpiStrip` and `charts/v2` still do not exist.

## 6. Merge sequence

Each step needs its verification before the next starts. Existing tests to run are noted per step; `backend/tests/` contains all of them.

0. Golden fixtures. Record current outputs on fixed inputs for DSR, PBO (all four), LW and EWMA covariance (four modules), HRP weights, Black-Litterman posterior, NAV from the three cost loops, PIT matrices, Newey-West SEs. Run the existing suites first: `test_ml_v2_math.py`, `test_portfolio_v2_math.py`, `test_screener_v2_math.py`, `test_research_v2_projects.py`, `test_studio_advanced_validation.py`, `test_pca_v2_data_and_api.py`, `test_volatility_v2_data_and_api.py`, `test_portfolio_v2_data_and_api.py`, `test_research_v2_data_and_api.py`, `test_studio_jobs.py`, `test_studio_v2_health.py`. Depends on nothing.
1. Create the shared pure-maths package `services/shared/` (none exists): Sharpe and metrics, DSR and PSR, CSCV, HAC, Bonferroni haircuts, arch-based stationary bootstrap, covariance estimators. No caller changes. Verify: golden equality and the Step 0 suites. Depends on 0.
2. PBO convention (decision 1), then ML CSCV becomes the kernel. Screener, Portfolio and the Research ledger become adapters. Research reports change only after the decision. Verify: golden values, `test_research_v2_projects.py` (asserts PBO ordering), Screener CSCV test. Depends on 1.
3. DSR: ML, Studio `sharpe_evidence` and Portfolio `feature_02` use the shared kernel. Fix the Portfolio default trial variance (decision 6). Verify: `test_studio_advanced_validation.py`, `test_portfolio_v2_math.py`. Depends on 1.
4. Purged CV and Monte Carlo into ML Validate (rows 11, 15). Studio optimiser and Research `run_validation` become adapters. Verify: Research validation endpoint, Studio cross-validation endpoint, ML validate smoke run. Depends on 2 and 3.
5. Execution kernel (row 10). ML, Factors and Screener call it. Verify: NAV equality on fixtures within tolerance, `test_screener_v2_math.py`, Factors backtest feature. Depends on 0 only, so it can run in parallel with 1 to 4.
6. Covariance kernel (row 1) from Portfolio into shared. PCA, Vol and ML become adapters. Duplicate DCC copies (`services/volatility_v2/core/dcc.py`, `services/portfolio_v2/core/covariance.py::dcc_garch_cov`, `services/factors_v2/core/covariance.py::dcc_garch_payload`) consolidate under Vol (decision 14). Verify: golden LW and EWMA, PCA and Vol suites. Depends on 1.
7. Risk kernel (rows 2, 26). Merge the remaining parametric, component and stressed VaR (`services/portfolio_v2/core/stats.py`, `studio_v2/portfolio_risk/var_engine.py`, Volatility Kupiec) into one kernel. The legacy Cornish-Fisher fix is moot. Verify: `test_portfolio_v2_math.py`, `studio_v2/portfolio_risk` tests. Not carried by Screener.
8. Optimisers (rows 17, 19, 20, 21, 22): HRP (decision 5), Black-Litterman posterior, risk budgets, min variance and max Sharpe into `services/portfolio_v2/core/construction.py`. Verify: golden weights, `test_ml_v2_math.py`, PCA suite, Portfolio suite. Depends on 6.
9. HAC and bootstrap kernels (rows 14, 23, 24). Verify: golden SEs and p-values. Depends on 1.
10. Regime forward filter kernel (row 4). Depends on decision 7. Verify: ML regime tests, Factors feature 04, Vol regime tests.
11. Data loading and PIT (row 28): shared `market_data` with ML's cutoff-aware PIT. Migrate one module at a time with the golden PIT matrices. Verify: `test_research_v2_data_and_api.py` and the equivalent suite for each module. Depends on 0. Largest blast radius.
12. Universes and `parse_symbols` (row 29). Depends on 11.
13. Uploads (row 30) into ML `core/uploads.py` with a per-module schema. Depends on 12. Verify: each module's upload endpoint, saved upload ids (decision 9).
14. Job lifecycle (row 32) onto `services/studio/jobs.py`. Research keeps its SQLite projects and ledger. Verify: `test_studio_jobs.py`, Research job endpoints. Depends on 0.
15. Trial ledger (row 34): ML Validate and Screener write trials into the Research ledger. Depends on 2, 3, 14.
16. Formula adapter (row 31): Screener formula on `signal_lang`. Depends on 11 (data path). Verify: Screener formula tests, `test_research_v2_signals.py`.
17. Scheduler and alerts (row 35): ML daily refresh hooks into the Screener scheduler. Depends on 15.
18. Chart kit v2 and UI targets (row 38): `Exhibit`, `KpiStrip`, `RankList`, `DataTable v2`. Not blocked by backend steps. `ml-design-v1` exists as a tag (checked). Visual baselines required.
19. Export and response helpers (rows 36, 40, 41): shared, after Step 1. Verify: response envelope tests in each module.
20. Workbench (row 39): closed. The old frontends are gone; each rebuild uses `LabConfig` and the step 18 kit.
21. Legacy route retirement: closed. The legacy routes were deleted in commit 7f03b270.

## 7. Deletion gates

Rows for items already deleted (legacy covariance, VaR, `services/ml/`, root pca/regime modules, `components/*-v2/`) were removed on 2026-11-08. Nothing below is deleted now. Each item needs: a graph trace (`trace_path` or `search_graph`), `rg` for imports, an app route inventory diff against `backend/main.py`, an import smoke test, the suites named for that step, and a frontend smoke test where the item feeds a page.

| Item | Delete only after | Extra verification |
|---|---|---|
| Duplicate PBO bodies in `services/screener_v2/core/backtest.py`, `services/portfolio_v2/core/stats.py`, `services/research_v2/core/ledger_math.py`, `services/research_v2/reports.py` | Step 2 | Golden values; Research ledger numbers will change, so announce it |
| Duplicate DSR and PSR bodies in `services/portfolio_v2/core/stats.py` and `services/studio/advanced_validation.py` | Step 3 | `routers/studio.py:1891` still answers |
| Duplicate purged-CV and Monte Carlo bodies in `studio_v2/optimizer/` and `services/research_v2/reports.py::run_validation` | Step 4 | Studio and Research endpoints |
| Cost loops in `services/factors_v2/core/backtest.py` and `services/screener_v2/core/backtest.py` (keep one kernel) | Step 5 | NAV fixtures |
| Per-module `data_loader.py` copies (7 files) | Step 11, one module at a time | Golden PIT matrices per module |
| `services/volatility_v2/core/performance.py::stationary_bootstrap_jit` | Step 9, only if arch is not slower | Benchmark |
| `services/pca_v2/core/analytics.py.bak` and other `.bak` files | Not part of this map. Backup copies are cleanup for a separate change | `AGENTS.md` rule: no backup copies |
| `frontend/src/charts/` duplicates inside module files | Step 18 | Visual baselines |
| Research `jobs` SQLite table and `research_v2/jobs.json` | Step 14, after data migration | Job endpoint tests |

## 8. Decisions

Decided 2026-11-08 under owner delegation. Golden fixtures still record old values before any change.

| # | Decision | Choice | Why |
|---|---|---|---|
| 1 | PBO convention | ML's logit of rank/(N+1) everywhere | Standard CSCV form; Research ledger and report values will change, so announce it |
| 2 | Shared package | `services/shared/`, owned by the platform, pure maths and `market_data.py` | No module should import another for maths |
| 3 | Covariance owner | Portfolio v2 | Widest estimator menu |
| 4 | Trial ledger owner | Research store | The only ledger that exists |
| 5 | HRP linkage default | Ward | Single linkage chains clusters; users may still choose |
| 6 | DSR trial variance | Cross-trial variance | That is what the statistic deflates by |
| 7 | Regime kernel | Volatility owns it; covariance is a parameter, diagonal by default, full optional | Diagonal is stable on short samples |
| 8 | Legacy routes | Closed, deleted in 7f03b270 | |
| 9 | Upload storage | Disk, with ML's validation and caps | Saved uploads must survive a restart |
| 10 | Universe registry | Research registry; unknown symbols return 422 | A silent fallback hides bad input |
| 11 | Job store | Studio `JobStore` | Already used by every module |
| 12 | Report composition | Research and Studio stay separate | Different products |
| 13 | Bootstrap | Stationary everywhere, through `arch` | One method, one result |
| 14 | GARCH and DCC | Volatility owns them; `volatility_v2/core/dcc.py` is canonical | Volatility is the specialist module; ML calls it |
| 15 | Cornish-Fisher fix | Closed, the legacy route is gone | |
| 16 | Non-US prices | Shared loader adds the per-ticker store to the universe | 335 `.NS` price files and 431 Indian fundamentals are otherwise unreachable; India screening depends on it |

## 9. Unverified

- Line-level equality for: Kelly (row 22), Garman-Klass and Corwin-Schultz in ML (row 27), risk parity in `studio_v2/algorithm_lab/portfolio_composer.py` (row 21), `factor_attribution` pair (row 7), `services/factors_v2/core/covariance.py` (row 1), DCC variants (row 14), `services/screener_v2/core/estimators.py` (row 27), Sharpe ddof and risk-free defaults per module (row 41).
- Cost models inside `studio_v2/backtest/` and `services/research_v2/core/performance.py::vectorized_portfolio_returns` were not read, so they are not in row 10.
- Frontend page-to-component mapping was checked by page file existence, not by rendering. Which `/labs/*` page imports which primitive file is unverified.
- Review docs (`docs/reviews/code/*_V2_REVIEW.md`, `docs/reviews/code/PLATFORM_CODE_10_BY_10_COMPLETE_SPEC.md`) were used only as pointers. Their line numbers and file counts were not rechecked, except where cited above.
- `AGENTS.md` graph size is stale (17,630 nodes now, 18,129 written).

- The "Same maths?" and "Risk" cells were not rewritten after the deletions; some still discuss deleted copies.

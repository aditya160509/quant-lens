# Product line

Decided 2026-11-17 (owner). One job per section; shared engines underneath.

| Section | Job | Who |
|---|---|---|
| Research | Ask a question of the market and get a tested answer | Everyone |
| Screener | Find names | Everyone |
| Factors (includes PCA) | Understand what drives returns | Investors, quants |
| Studio | Build, prove and run a strategy | System builders |
| Portfolio | Manage what you own, strategies included | Every investor |

## One Portfolio

Since 2026-12-25 there is one Portfolio section, at `/portfolio` (owner decision OD-20). It answers "what do I own, how risky is it, what should I change?", and it also combines strategies: a Studio strategy, another portfolio or an own return series is a holding like any other. Studio's own Portfolio page is gone; its address opens the new one, and old runs and saved books open as portfolios.

- **One engine.** Covariance, weights, simulation, risk and stress live in `services/portfolio_v2/core`. Studio's Validate uses the same solver.
- **Links between them:** Home and Compare in Studio open chosen strategies as a portfolio. Risk, Strategies in Portfolio sends the set to Validate. Strategies can be followed on paper from Rebalance.
- What is built is in [FEATURES_PORTFOLIO.md](../plans/FEATURES_PORTFOLIO.md).

## Other decisions on 2026-11-17

- PCA is a section of Factors, not its own lab (`plans/FEATURES_FACTORS.md`).
- Widget workspace: deferred, not cut.
  1. Now: every exhibit in the shared kit gets one contract (inputs, data fetch, min size).
  2. After the data refresh: "Pin" on any exhibit and a Home dashboard of pins, refreshing daily (1–2 weeks).
  3. Later: saved layouts, templates, ticker-linked widgets.
- Chart system: shrink to export and annotations; no per-chart styling panel.
- Order after Studio:
  1. Data refresh and the daily update job
  2. Factors (with PCA)
  3. Volatility: old one dropped, a fresh lab built 2026-12-25 (`plans/FEATURES_VOLATILITY.md`)
  4. Portfolio
  5. Shared kit
  6. Screener and ML leftovers
  7. End-to-end tests and deploy
- Missing and needed: accounts and auth, CI with end-to-end tests, a hosted deploy plan.

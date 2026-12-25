# Portfolio backend

Saved portfolios and the eight pages about them, served at `/api/labs/portfolio/v2` (`app/api/portfolio_v2.py`). What is built and what is not is in [FEATURES_PORTFOLIO.md](../../../../docs/plans/FEATURES_PORTFOLIO.md). [docs/portfolio features.md](docs/portfolio%20features.md) is the first specification, kept as history.

| Where | What |
|---|---|
| `core/store.py` | Saved portfolios, return series and the count of mixes tried, in `data/portfolio_v2/portfolios.sqlite` |
| `core/panel.py` | One table of daily returns for shares, Studio strategies, nested portfolios and own series |
| `core/importer.py`, `core/ledger.py` | Files into holdings or trades; trades into daily value, returns and lots |
| `core/covariance.py`, `core/construction.py` | Estimates and weights. The only solvers in the app for a portfolio |
| `core/simulate.py`, `core/compare.py` | A mix run through time with rules, costs, tax and flows; mixes on unseen years |
| `core/evidence.py` | Better, or luck |
| `core/risk.py`, `core/stress.py`, `core/plan.py`, `core/orders.py` | One page's engine each |
| `pages/` | The pages. A card is one question with its own settings: `@card(page, key, outputs, options)` |
| `service.py` | Edits to a saved portfolio |

To add a card, write one function in the page's file and place its outputs in `frontend/src/modules/portfolio/portfolioLab.ts`. `GET /features` then lists it with its settings and columns, and `POST /ask/{card}` answers it. Every number is tested against something independent in `tests/test_portfolio_v2_math.py`.

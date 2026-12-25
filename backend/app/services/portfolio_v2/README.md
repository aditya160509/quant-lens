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

| `core/inside.py` | What the strategies in a portfolio hold and trade, name by name |

## Routes

Every route is under `/api/labs/portfolio/v2`. The pages use these same ones, with the same names.

| Route | What |
|---|---|
| `GET /features` | Every page with its settings, its outputs, what each column means and the settings of each card |
| `POST /ask/{card}` | One card: `{"page": "risk", "payload": {"portfolio_id": "…"}, "options": {"by": "group"}}`. The quickest way to one answer |
| `POST /feature/pf{page}/jobs`, `GET /jobs/{id}` | A whole page: every card with its starting settings |
| `GET /portfolios`, `GET, PUT, DELETE /portfolios/{id}`, `POST /portfolios` | Saved portfolios. `PUT …?seen=<updated>` refuses to overwrite a newer save. An account alone is `{id}@{key}`, to read only |
| `POST /portfolios/{id}/copy`, `/restore`, `/trades`, `/targets`, `/done`, `GET …/file` | Copy, undelete, add trades (the same ones twice add nothing), set targets, mark orders as done, take away as CSV |
| `POST, DELETE /portfolios/{id}/paper` | Follow on paper from a day on. Only a person can start it (403 for an agent) |
| `POST /import/text`, `/import/file` | How holdings, trades or a return series would be read. Saves nothing |
| `GET /templates`, `GET, POST /series`, `PUT /scenarios`, `DELETE /scenarios/{name}`, `GET /symbols?q=` | Ready-made portfolios, own series, kept scenarios, ticker search |

A holding's `ref` is a ticker, `s:<strategy id>` (`@<version>` to pin one), `p:<portfolio id>` or `x:<series id>`. A question that cannot be answered gives 422 with the reason in `detail`; in a page run the reasons are in `meta.refused`.

## Adding a card

Write one function in the page's file and place its outputs in `frontend/src/modules/portfolio/portfolioLab.ts`. `GET /features` then lists it and `POST /ask/{card}` answers it. A setting with the same key must mean the same kind of thing on every page; a test checks it. Every number is tested against something independent in `tests/test_portfolio_v2_math.py`: a closed form, a case worked by hand, or skfolio, cvxpy, arch and statsmodels.

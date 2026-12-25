# Quant Lens

Quant research platform: Next.js frontend, FastAPI backend, local parquet data.

```bash
scripts/dev.sh
```

Frontend: http://127.0.0.1:3000. Backend: http://127.0.0.1:8000/api/docs.

| Path | Holds |
|---|---|
| `frontend/src/modules` | The labs: Research, Screener, Factors, Portfolio, Volatility, Studio, ML |
| `frontend/src/charts` | Chart kit |
| `frontend/src/workspace` | Lab workspace engine |
| `backend/app/services` | Module engines |
| `backend/data`, `factors/data`, `data` | Local datasets, not in git |
| `docs` | Start at `docs/plans/PLAN.md` |

Backend setup: `cd backend && uv sync`.

"""Screener V2 fundamentals computations."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from typing import Any

import numpy as np
import pandas as pd

from .data_loader import (
    AS_OF,
    MASTER_FUNDAMENTALS,
    close_matrix,
    load_fundamentals,
    _path_version,
    ohlcv_for_symbols,
)
from .stats import _pick, rank_pct

# Yahoo suffix to venue. Bare US tickers stay Unknown: NYSE versus Nasdaq is not in the local data.
_VENUES = {"NS": "NSE", "BO": "BSE", "KS": "KRX", "AX": "ASX", "SR": "Tadawul", "TW": "TWSE", "TA": "TASE", "JK": "IDX", "T": "TSE",
           "HK": "HKEX", "DE": "XETRA", "TO": "TSX", "BK": "SET", "L": "LSE", "SI": "SGX", "ST": "Nasdaq Stockholm", "SA": "B3",
           "NZ": "NZX", "PA": "Euronext Paris", "HE": "Nasdaq Helsinki", "KL": "Bursa Malaysia", "MI": "Borsa Italiana", "SS": "SSE",
           "MX": "BMV", "SW": "SIX", "SZ": "SZSE", "JO": "JSE"}


def _venue(ticker: str) -> str:
    return _VENUES.get(ticker.rsplit("_", 1)[1], "") if "_" in ticker else ""


@lru_cache(maxsize=1)
def _company_names() -> dict[str, str]:
    # shortcut: SEC and NSE lists only (44% of symbols), add a global source for other markets.
    path = MASTER_FUNDAMENTALS.parent / "company_names.parquet"
    if not path.exists():
        return {}
    names = pd.read_parquet(path, columns=["ticker", "company_name"])
    return dict(zip(names.ticker, names.company_name, strict=True))


@dataclass(frozen=True)
class Reports:
    """Reports sorted by name and date, and where each name's begin and end."""

    frame: pd.DataFrame
    when: np.ndarray
    spans: dict[str, tuple[int, int]]

    @staticmethod
    def of(frame: pd.DataFrame) -> Reports:
        names = frame.ticker.to_numpy(dtype=object)
        cuts = np.r_[0, np.flatnonzero(names[1:] != names[:-1]) + 1, len(names)] if len(names) else np.array([0])
        when = frame.reportDate.to_numpy("datetime64[us]") if "reportDate" in frame else np.empty(0, "datetime64[us]")
        spans = {names[a]: (int(a), int(b - np.isnat(when[a:b]).sum())) for a, b in pairwise(cuts)}  # those without a date come last
        return Reports(frame, when, spans)

    def last(self, symbols: list[str], cutoff: pd.Timestamp | None, stale: int | None = None) -> np.ndarray:
        """The row of each name's last report known by `cutoff`, 90 days after it ended and no more than `stale` days, or -1."""
        out = np.full(len(symbols), -1, dtype=np.intp)
        by = None if cutoff is None else np.datetime64(cutoff) - np.timedelta64(90, "D")
        for k, name in enumerate(symbols):
            a, b = self.spans.get(name, (0, 0))
            at = b - 1 if by is None else a + int(np.searchsorted(self.when[a:b], by, side="right")) - 1
            if at >= a and b > a and (stale is None or by is None or self.when[at] >= np.datetime64(cutoff) - np.timedelta64(stale, "D")):
                out[k] = at
        return out


def statement_snapshots(symbols):
    """One stock/flow-consistent row per report date; four complete quarters for flows."""
    frame = _statements(_path_version(MASTER_FUNDAMENTALS)).frame
    return frame[frame.ticker.isin(symbols)].reset_index(drop=True)


@lru_cache(maxsize=1)
def _statements(version: int) -> Reports:
    frame = load_fundamentals()
    if frame.empty or "periodType" not in frame:
        return Reports.of(frame)
    flow_fields = ["Total Revenue", "Gross Profit", "EBIT", "Operating Income", "EBITDA", "Net Income", "Operating Cash Flow", "Free Cash Flow", "Interest Expense", "Interest Expense Non Operating", "Cash Dividends Paid", "Common Stock Dividend Paid", "Repurchase Of Capital Stock", "Issuance Of Capital Stock", "Tax Provision", "Pretax Income"]
    fields = [field for field in flow_fields if field in frame]
    flows = ["ticker", "reportDate", *fields]  # only flow columns are read from these two; base keeps all 364
    annual = frame.loc[frame.periodType.eq("annual"), flows].sort_values(["ticker", "reportDate"]).drop_duplicates(["ticker", "reportDate"], keep="last").set_index(["ticker", "reportDate"])
    quarters = frame.loc[frame.periodType.eq("quarterly"), flows].sort_values(["ticker", "reportDate"]).drop_duplicates(["ticker", "reportDate"], keep="last")
    base = frame.sort_values(["ticker", "reportDate", "periodType"]).drop_duplicates(["ticker", "reportDate"], keep="last").set_index(["ticker", "reportDate"])
    if not quarters.empty:
        rolling = quarters.groupby("ticker")[fields].rolling(4, min_periods=4).sum().reset_index(level=0, drop=True).reindex(quarters.index)
        gaps = quarters.groupby("ticker").reportDate.diff().dt.days
        contiguous = gaps.between(70, 110).groupby(quarters.ticker).rolling(3, min_periods=3).sum().reset_index(level=0, drop=True).reindex(quarters.index).eq(3)
        rolling = rolling.where(contiguous, axis=0)
        rolling.index = pd.MultiIndex.from_frame(quarters[["ticker", "reportDate"]])
    else:
        rolling = pd.DataFrame(index=base.index, columns=fields, dtype=float)
    for field in fields:
        base[field] = rolling[field].reindex(base.index).fillna(annual[field].reindex(base.index))
    return Reports.of(base.reset_index())


def enterprise_claims(frame):
    """Debt must be observed; the vendor omits preferred and minority rows when a company has none."""
    debt = pd.to_numeric(_pick(frame, ["Total Debt"]), errors="coerce")
    preferred = pd.to_numeric(_pick(frame, ["Preferred Stock Equity", "Preferred Stock"]), errors="coerce")
    minority = pd.to_numeric(_pick(frame, ["Minority Interest"]), errors="coerce")
    gross = pd.to_numeric(_pick(frame, ["Total Equity Gross Minority Interest"]), errors="coerce")
    equity = pd.to_numeric(_pick(frame, ["Stockholders Equity"]), errors="coerce")
    minority = minority.fillna(gross - equity)
    return debt + preferred.fillna(0) + minority.fillna(0)


def fundamental_ranks(out: pd.DataFrame) -> pd.DataFrame:
    """Universe-relative scores over exactly the rows given (plan D04); inputs are finite ratios."""
    out["valuation_percentile"] = (
        rank_pct(out["net_income_yield"]) * 0.35
        + rank_pct(out["fcf_yield"]) * 0.25
        + rank_pct(out["pb_ratio"], higher_better=False) * 0.2
        + rank_pct(out["ps_ratio"], higher_better=False) * 0.2
    )
    out["quality_percentile"] = (
        rank_pct(out["roe"]) * 0.3
        + rank_pct(out["gpa"]) * 0.25
        + rank_pct(out["debt_assets"], higher_better=False) * 0.2
        + rank_pct(out["ocf_net_income"]) * 0.15
        + rank_pct(out["gross_margin"].fillna(out["gross_margin_calc"])) * 0.1
    )
    return out


def fundamental_cutoff(symbols: list[str], as_of_date: Any | None = None):
    cutoff = pd.Timestamp(as_of_date) if as_of_date else AS_OF.get()
    if cutoff is None:
        market = ohlcv_for_symbols(symbols, 1)  # only the latest date is read
        cutoff = market.Date.max() if not market.empty else pd.Timestamp.today().normalize()
    return cutoff


def latest_fundamental_features(symbols: list[str], as_of_date: Any | None = None) -> pd.DataFrame:
    return fundamental_ranks(raw_fundamental_features(symbols, as_of_date, fundamental_cutoff(symbols, as_of_date)))


def _div(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    with np.errstate(all="ignore"):
        out = a / np.where(b == 0, np.nan, b)
    return np.where(np.isfinite(out), out, np.nan)


def _positive(x: np.ndarray) -> np.ndarray:
    return np.where(x > 0, x, np.nan)


def _column(frame: pd.DataFrame, at: np.ndarray, names: list[str]) -> np.ndarray:
    """The first of these columns the file has, at these rows; -1 is no report."""
    name = next((n for n in names if n in frame), None)
    if name is None or not len(frame):
        return np.full(len(at), np.nan)
    return np.where(at >= 0, pd.to_numeric(frame[name], errors="coerce").to_numpy(float, na_value=np.nan)[at], np.nan)


def raw_fundamental_features(symbols: list[str], as_of_date: Any, cutoff) -> pd.DataFrame:
    """Ticker-local fundamentals at one cutoff; the two percentile columns are left empty. Vendor ratios are today's, repeated on old rows, so none is used: only statements count."""
    from .currency import instrument_specs, usd_rates

    reports = _statements(_path_version(MASTER_FUNDAMENTALS))
    at = reports.last(symbols, cutoff, 640)
    num = lambda *names: _column(reports.frame, at, list(names))
    text = lambda name: [v if isinstance(v, str) else "Unknown" for v in np.where(at >= 0, reports.frame[name].to_numpy(object)[at], None)] if name in reports.frame and len(reports.frame) else ["Unknown"] * len(symbols)
    revenue, gross_profit, ebit, ebitda, net_income = num("Total Revenue"), num("Gross Profit"), num("EBIT", "Operating Income"), num("EBITDA"), num("Net Income")
    assets, liabilities, current_assets, current_liabilities = num("Total Assets"), num("Total Liabilities Net Minority Interest"), num("Current Assets"), num("Current Liabilities")
    cash, total_debt, operating_cf, free_cf, inventory = num("Cash And Cash Equivalents"), num("Total Debt"), num("Operating Cash Flow"), num("Free Cash Flow"), num("Inventory")
    dividends_paid, repurchase = np.abs(num("Cash Dividends Paid", "Common Stock Dividend Paid", "Dividend Paid Cfo")), np.abs(num("Repurchase Of Capital Stock"))
    avg_shares, equity = num("Diluted Average Shares", "Basic Average Shares", "Ordinary Shares Number"), num("Stockholders Equity", "Common Stock Equity")
    # Recent Indian quarterlies omit the period-end count; the diluted average is the closest reported figure.
    shares = num("Ordinary Shares Number")
    shares = np.where(np.isnan(shares), avg_shares, shares)
    # Each name's own last observed close: a ragged final row (other names trading a later day) must not blank its price.
    prices = close_matrix(symbols, 1)
    price, day = np.full(len(symbols), np.nan), np.full(len(symbols), np.datetime64("NaT"), dtype="datetime64[us]")
    if not prices.empty:
        last = len(prices) - 1 - prices.notna().to_numpy()[::-1].argmax(0)
        to = prices.columns.get_indexer(symbols)
        price = np.where(to >= 0, prices.to_numpy()[last, np.arange(len(last))][to], np.nan)
        day = np.where(to >= 0, prices.index.to_numpy()[last][to], np.datetime64("NaT"))
    specs = instrument_specs(symbols)
    specs = [specs[s] for s in symbols]
    quote, financial = ([spec.get(k) for spec in specs] for k in ("quote_currency", "financial_currency"))
    seen = np.unique(day[~np.isnat(day)])
    rates = usd_rates([*quote, *financial], seen if len(seen) else [cutoff])
    at_day = np.searchsorted(seen, day) if len(seen) else np.zeros(len(symbols), dtype=np.intp)

    def rate(currencies: list) -> np.ndarray:
        out = np.full(len(symbols), np.nan)
        for currency in set(currencies) & set(rates.columns):
            its = np.array([c == currency for c in currencies]) & ~np.isnat(day)
            out[its] = rates[currency].to_numpy(float)[at_day[its]]
        return out

    with np.errstate(all="ignore"):
        cap_usd = price * shares * np.array([np.nan if (u := spec.get("quoted_units_per_ordinary_share")) is None else u for spec in specs], dtype=float) * rate(quote)
        fx = rate(financial)
        cap = cap_usd / fx
        # Debt must be observed; the vendor omits preferred and minority rows when a company has none.
        preferred, minority = num("Preferred Stock Equity", "Preferred Stock"), num("Minority Interest")
        minority = np.where(np.isnan(minority), num("Total Equity Gross Minority Interest") - num("Stockholders Equity"), minority)
        enterprise = cap + (total_debt + np.nan_to_num(preferred) + np.nan_to_num(minority)) - cash
        tax_rate = np.clip(_div(num("Tax Provision"), num("Pretax Income")), 0, 0.5)
        invested = (assets - liabilities if np.isnan(equity).all() else equity) + total_debt - cash
    nothing = np.full(len(symbols), np.nan)
    exchange = [_venue(str(s)) or "Unknown" for s in symbols]
    margin = _div(gross_profit, revenue)
    working = _div(current_assets - current_liabilities, assets)
    out = pd.DataFrame({
        "ticker": symbols, "company_name": pd.Series(symbols, dtype=object).map(_company_names()).fillna("Unknown"), "exchange": exchange, "sector": text("sector"), "industry": text("industry"),
        "market_cap": cap_usd, "enterprise_value": enterprise * fx, "trailing_pe": _div(cap, _positive(net_income)), "forward_pe": nothing, "pb_ratio": _div(cap, _positive(equity)), "ps_ratio": _div(cap, _positive(revenue)),
        "ev_ebitda": _div(enterprise, _positive(ebitda)), "ev_revenue": _div(enterprise, _positive(revenue)), "dividend_yield": _div(dividends_paid, cap),
        "gross_margin": margin, "operating_margin": _div(ebit, revenue), "net_margin": _div(net_income, revenue), "roe": _div(net_income, equity), "roa": _div(net_income, assets),
        "debt_equity": _div(total_debt, equity), "current_ratio": _div(current_assets, current_liabilities), "quick_ratio": _div(current_assets - inventory, current_liabilities), "shares_outstanding": shares,
        "float_percent": nothing,  # no point-in-time float dataset
        "market_cap_observation_date": np.where(np.isnan(price), np.datetime64("NaT"), day).astype("datetime64[us]"),
        "market_cap_basis": "observed quote times lagged statement ordinary shares times declared quote-unit multiplier, converted using observed FX; not a current vendor capitalization snapshot",
        "market_cap_statement_currency": cap, "financial_currency": financial, "quote_currency": quote,
        "currency_units_unavailable_reason": np.where(np.isnan(cap), "missing reported ordinary shares, verified financial/quote currency, quote share units, or exact-date FX", None),
        "enterprise_value_basis": "observed market cap + debt + preferred equity + noncontrolling interests - cash; missing debt remains unknown, unreported preferred and noncontrolling claims count as zero",
        "total_equity": equity, "gross_margin_calc": margin, "current_assets": current_assets, "current_liabilities": current_liabilities, "cash": cash, "ebit": ebit, "net_ppe": num("Net PPE"), "total_liabilities": liabilities,
        "ebitda_margin": _div(ebitda, revenue), "operating_margin_calc": _div(ebit, revenue), "net_margin_calc": _div(net_income, revenue), "roa_calc": _div(net_income, assets),
        "roic": _div(ebit * (1.0 - tax_rate), invested), "asset_turnover": _div(revenue, assets), "gpa": _div(gross_profit, assets), "debt_assets": _div(total_debt, assets), "working_capital_assets": working,
        "retained_earnings_assets": _div(num("Retained Earnings"), assets), "ebit_assets": _div(ebit, assets), "sales_assets": _div(revenue, assets),
        "book_value_liabilities": _div(equity, liabilities), "market_value_liabilities": _div(cap, liabilities), "ocf_net_income": _div(operating_cf, net_income), "fcf_yield": _div(free_cf, cap),
        "p_cf": _div(cap, _positive(operating_cf)), "cash_debt": _div(cash, total_debt), "ev_ebit": _div(enterprise, ebit), "interest_coverage": _div(ebit, np.abs(num("Interest Expense", "Interest Expense Non Operating"))),
        "debt_ebitda": _div(total_debt, ebitda), "payout_ratio": _div(dividends_paid, _positive(net_income)), "net_payout_yield": _div(dividends_paid + repurchase - num("Issuance Of Capital Stock"), cap),
        "accruals_assets": _div(net_income - operating_cf, assets), "inventory_assets": _div(inventory, assets), "shares_from_statements": avg_shares,
        "earnings_yield": _div(ebit, _positive(enterprise)), "net_income_yield": _div(net_income, cap),
        "fundamental_basis": "four complete consecutive quarters or matching fiscal annual report; 90-day availability lag",
        **_fundamental_growth_metrics(symbols, as_of_date),
        "valuation_score_definition": "35% net-income yield + 25% free-cash-flow yield + 20% inverse P/B + 20% inverse P/S cross-sectional percentiles; all inputs required",
        "valuation_percentile": nothing, "quality_percentile": nothing, "market_value_currency": "USD",
    })
    return out.replace([np.inf, -np.inf], np.nan)


@lru_cache(maxsize=1)
def _growth(version: int) -> tuple[Reports, dict[str, tuple[np.ndarray, np.ndarray]]]:
    """Growth of revenue and earnings at every annual report, with whether it can be said. It looks only backwards, so it is worked out once."""
    hist = load_fundamentals()
    if "periodType" in hist:
        hist = hist[hist.periodType == "annual"]
    hist = hist.sort_values(["ticker", "reportDate"], kind="stable").reset_index(drop=True)
    revenue, eps = (pd.to_numeric(_pick(hist, names), errors="coerce") for names in (["Total Revenue", "totalRevenue", "revenue"], ["Diluted EPS", "Basic EPS"]))
    lag = lambda series, n: series.groupby(hist.ticker, sort=False).shift(n)
    annual = pd.to_datetime(hist.reportDate).groupby(hist.ticker, sort=False).diff().dt.days.between(320, 410)
    three = annual & lag(annual, 1).eq(True) & lag(annual, 2).eq(True)
    was, eps_was, start = lag(revenue, 1), lag(eps, 1), lag(revenue, 3)
    said = {
        "revenue_growth_yoy": (annual & (was > 0) & revenue.notna(), revenue / was - 1),
        "eps_growth_yoy": (annual & eps.notna() & eps_was.notna() & eps_was.ne(0), (eps - eps_was) / eps_was.abs()),
        "revenue_growth_3y_cagr": (three, ((revenue / start) ** (1 / 3) - 1).where((start > 0) & (revenue > 0))),
    }
    return Reports.of(hist), {k: (mask.to_numpy(bool), value.to_numpy(float)) for k, (mask, value) in said.items()}


def _fundamental_growth_metrics(symbols: list[str], as_of_date: Any | None = None) -> dict[str, np.ndarray]:
    """Each name's growth at its last annual report known by then. A figure nobody has is left out; the others come in the order the names have them."""
    if load_fundamentals().empty:
        return {}
    reports, said = _growth(_path_version(MASTER_FUNDAMENTALS))
    known = [t for t in (AS_OF.get(), pd.to_datetime(as_of_date, errors="coerce") if as_of_date else None) if t is not None and pd.notna(t)]
    at = reports.last(symbols, pd.Timestamp(min(known)) if known else None)
    found = {k: (at >= 0) & mask[at] for k, (mask, _) in said.items()} if len(reports.when) else {}
    order = sorted((k for k in found if found[k].any()), key=lambda k: (int(found[k].argmax()), list(said).index(k)))
    return {k: np.where(found[k], said[k][1][at], np.nan) for k in order}

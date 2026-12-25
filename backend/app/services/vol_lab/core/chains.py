"""Options of one name on one day: the strikes, a smooth smile for each maturity, and figures of constant age through time."""

from __future__ import annotations

import io
import json
import math
import re
import uuid
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from . import files, implied, smiles

UPLOADS = files.KEPT / "uploads"
COINS = {"BTC": "Bitcoin", "ETH": "Ether"}
LONG = {"NIFTY": "NIFTY 50", "BANKNIFTY": "Bank NIFTY", "FINNIFTY": "Financial NIFTY", "MIDCPNIFTY": "Midcap NIFTY", "NIFTYNXT50": "NIFTY Next 50"}


def listing() -> list[dict[str, str]]:
    """Every name with options here."""
    out = []
    if files.path("india").exists():
        t = files.table("india")
        t = t[t["date"] == t["date"].max()]
        many = t.groupby("name", observed=True)["volume"].sum().sort_values(ascending=False)
        out += [{"key": n, "name": LONG.get(n, n), "group": "India, NSE"} for n in [*(k for k in LONG if k in many.index), *(n for n in many.index if n not in LONG)]]
    if files.path("crypto").exists():
        out += [{"key": k, "name": v, "group": "Crypto, Deribit"} for k, v in COINS.items()]
    return out + [{"key": f"mine:{p.stem}", "name": json.loads(p.read_text())["name"], "group": "Yours"} for p in sorted(UPLOADS.glob("*.json"))]


def label(key: str) -> str:
    if key.startswith("mine:"):
        path = UPLOADS / f"{key[5:]}.json"
        if not re.fullmatch(r"[a-f0-9]{12}", key[5:]) or not path.exists():
            raise ValueError("That file is not kept any more")
        return json.loads(path.read_text())["name"]
    return LONG.get(key) or COINS.get(key) or key


def _points(key: str) -> pd.DataFrame:
    if key in COINS:
        t = files.table("crypto")
        t = t[(t["name"] == key) & (t["vol"] > 0.01) & (t["years"] > 0.5 / 365)].copy()
        t["k"] = np.log(t["strike"] / t["forward"])
        t = t[(t["call"] == (t["k"] > 0)) & (t["k"].abs() / (t["vol"] * np.sqrt(t["years"])) < 4)]
        return t[(t["open"] > 0) | t["bid"].notna()]
    if key.startswith("mine:"):
        label(key)
        return pd.read_parquet(UPLOADS / f"{key[5:]}.parquet")
    t = files.table("india_points")
    return t[t["name"] == key]


def days(key: str) -> pd.DatetimeIndex:
    """Days for which every strike is kept."""
    d = pd.DatetimeIndex(_points(key)["date"].unique()).sort_values()
    if not len(d):
        raise ValueError(f"There are no options on {label(key)} here")
    return d


@dataclass(frozen=True)
class Slice:
    expiry: pd.Timestamp
    years: float
    forward: float
    k: np.ndarray
    vol: np.ndarray
    volume: np.ndarray
    open: np.ndarray
    p: np.ndarray  # the five numbers of the smile

    @property
    def atm(self) -> float:
        return float(implied.smile(np.zeros(1), self.p, self.years)[0])

    @property
    def miss(self) -> float:
        """How far the smile passes from the strikes, in volatility, on average."""
        return float(np.sqrt(np.mean((implied.smile(self.k, self.p, self.years) - self.vol) ** 2)))

    @property
    def clean(self) -> bool:
        """No butterfly costs less than nothing between the lowest and the highest strike."""
        return bool(implied.bends(np.linspace(self.k[0], self.k[-1], 201), self.p).min() >= -1e-6)

    @property
    def tilt(self) -> float:
        """What a strike a tenth lower adds to volatility at the forward, times the root of the months left. Tilts fade like one over that root, so this is about the same for every maturity."""
        a, b = implied.smile(np.array([-0.005, 0.005]), self.p, self.years)
        return float((a - b) * 10 * math.sqrt(self.years * 12))

    def at(self, delta: float, call: bool) -> float:
        return implied.at_delta(self.p, self.years, delta, call)[1]

    @property
    def free(self) -> float:
        """From all strikes together, without a model, along the fitted smile."""
        wide = 4 * self.atm * math.sqrt(self.years)
        k = np.linspace(max(-wide * 1.5, self.k[0] * 1.15), min(wide, self.k[-1] * 1.15), 400)  # not far past the last strike: there the smile is a guess
        return implied.free(k, implied.smile(k, self.p, self.years), self.years)


@lru_cache(maxsize=128)
def _fits(key: str, day: str, stamp: tuple) -> tuple[Slice, ...]:
    t = _points(key)
    t = t[t["date"] == pd.Timestamp(day)]
    out = []
    for e, g in t.groupby("expiry"):
        g = g.sort_values("k").drop_duplicates("k")
        k, v, w = g["k"].to_numpy(float), g["vol"].to_numpy(float), np.sqrt(np.nan_to_num(g["volume"].to_numpy(float)) + 1)
        if len(k) < smiles.LEAST or k[0] > -0.005 or k[-1] < 0.005:
            continue
        y = float(g["years"].iloc[0])
        near = np.abs(k) <= 3.5 * float(np.interp(0, k, v)) * math.sqrt(y)  # further out a price is the smallest tick, not a view
        if near.sum() >= smiles.LEAST:
            k, v, w, g = k[near], v[near], w[near], g[near]
        p = implied.fitted(k, v, y, w)
        # one strike with an old price should not bend the smile: far misses are left out once
        miss = np.abs(implied.smile(k, p, y) - v)
        keep = miss < max(4 * np.median(miss), 0.01)
        if keep.sum() >= smiles.LEAST and not keep.all():
            k, v, w, g = k[keep], v[keep], w[keep], g[keep]
            p = implied.fitted(k, v, y, w)
        if np.isfinite(p).all():
            out.append(Slice(pd.Timestamp(e), y, float(g["forward"].iloc[0]), k, v, g["volume"].to_numpy(float), g["open"].to_numpy(float), p))
    return tuple(out)


def fits(key: str, day: pd.Timestamp | None = None) -> tuple[Slice, ...]:
    """The smile of every maturity on a day, the last one if none is given."""
    d = days(key)
    day = d[-1] if day is None else d[max(int(np.searchsorted(d, day, side="right")) - 1, 0)]
    got = _fits(key, str(day.date()), files.stamp("india_points", "crypto"))
    if not got:
        raise ValueError(f"Too few strikes of {label(key)} traded on {day:%-d %b %Y} for a smile")
    return got


def surface(s: tuple[Slice, ...]) -> tuple[np.ndarray, float, float, float] | None:
    """One surface through all maturities that cannot be arbitraged (Gatheral and Jacquier 2014): the middle variance of each maturity, made to rise, and rho, eta and gamma for all."""
    if len(s) < 2:
        return None
    theta = np.maximum.accumulate(np.array([x.atm**2 * x.years for x in s]))
    k = np.concatenate([x.k for x in s])
    w = np.concatenate([x.vol**2 * x.years for x in s])
    th = np.repeat(theta, [len(x.k) for x in s])
    return theta, *implied.fit_ssvi(k, w, 1 / np.maximum(th, 1e-6) ** 2, th)


def steady(s: tuple[Slice, ...], days_: float, what) -> float:
    """A figure of constant age, between the two maturities around it: total variance is a straight line between them."""
    y = np.array([x.years for x in s])
    v = np.array([what(x) for x in s])
    w = np.interp(days_ / 365, y, v * v * y)
    return math.sqrt(w / min(max(days_ / 365, y[0]), y[-1])) if y[0] <= days_ / 365 <= y[-1] else float(v[0] if days_ / 365 < y[0] else v[-1])


@lru_cache(maxsize=64)
def _history(key: str, stamp: tuple) -> pd.DataFrame:
    if key in COINS or key.startswith("mine:"):
        raise ValueError(f"{label(key)} has no past here: nobody gives it away. It is kept from the first download on")
    t = files.table("india")
    t = t[(t["name"] == key) & (t["years"] > 4 / 365)].sort_values(["date", "years"])
    if t["date"].nunique() < 60:
        raise ValueError(f"{label(key)} has too few days of options")
    y = 30 / 365
    out = {}
    lo, hi = t[t["years"] <= y].groupby("date").last(), t[t["years"] > y].groupby("date").first()
    for c in ("atm", "put25", "call25", "free"):
        a, b = lo[c] ** 2 * lo["years"], hi[c] ** 2 * hi["years"]
        j = pd.concat({"a": a, "ya": lo["years"], "b": b, "yb": hi["years"]}, axis=1)
        both = j["a"] + (j["b"] - j["a"]) * (y - j["ya"]) / (j["yb"] - j["ya"])
        out[c] = np.sqrt((both / y).fillna(j["b"] / j["yb"]).fillna(j["a"] / j["ya"]).clip(lower=1e-6))
    f = t.groupby("date").first()
    return pd.DataFrame(out).assign(forward=f["forward"], spot=f["spot"].fillna(f["forward"]))


def history(key: str) -> pd.DataFrame:
    """By day, 30 days ahead: the middle, 25 delta puts and calls, all strikes together, and the price."""
    return _history(key, files.stamp("india"))


NAMES = {
    "expiry": ("expiry", "expiration", "expirationdate", "expirydate", "exp", "maturity", "xprydt", "expirdate"), "strike": ("strike", "strikeprice", "strikepric", "strkpric", "k"),
    "type": ("type", "optiontype", "optntp", "right", "putcall", "callput", "cp", "cpflag", "side"), "bid": ("bid", "bidprice", "bestbid"), "ask": ("ask", "askprice", "offer", "bestoffer", "bestask"),
    "price": ("price", "mid", "last", "lastprice", "close", "settle", "mark", "premium"), "vol": ("iv", "impliedvolatility", "impliedvol", "vol", "volatility", "markiv", "midiv"),
    "spot": ("spot", "underlying", "underlyingprice", "undrlygpric", "stockprice", "underlyinglast", "s"), "volume": ("volume", "vol.", "tradedvolume", "totalvolume"), "open": ("openinterest", "oi", "open_interest", "openint"), "date": ("date", "quotedate", "tradedate", "asof", "timestamp"),
}


def bring(raw: bytes, name: str) -> dict:
    """Keeps a chain from a file: CSV or Excel with an expiry, a strike, call or put, and a price or a volatility on each row. Columns are found by their names."""
    try:
        t = pd.read_excel(io.BytesIO(raw)) if raw[:2] == b"PK" else pd.read_csv(io.BytesIO(raw), sep=None, engine="python")
    except (ValueError, UnicodeDecodeError, pd.errors.ParserError) as e:
        raise ValueError(f"The file could not be read: {e}") from e
    plain = {re.sub(r"[^a-z.]", "", str(c).lower()): c for c in t.columns}
    found = {k: plain[w] for k, ways in NAMES.items() for w in ways if w in plain}
    found |= {k: next(plain[w] for w in ways if w in plain) for k, ways in NAMES.items() if any(w in plain for w in ways)}
    need = [k for k in ("expiry", "strike", "type") if k not in found]
    if need or not ({"vol", "price", "bid"} & set(found)):
        raise ValueError(f"No column for {', '.join(need) if need else 'a price or a volatility'} was found. The columns are {', '.join(map(str, t.columns[:12]))}")
    n = lambda k: pd.to_numeric(t[found[k]].astype(str).str.replace(r"[%$,]", "", regex=True), errors="coerce") if k in found else pd.Series(np.nan, t.index)
    mid = (n("bid") + n("ask")) / 2
    d = pd.DataFrame({"expiry": pd.to_datetime(t[found["expiry"]].astype(str), errors="coerce"), "strike": n("strike"), "call": t[found["type"]].astype(str).str.strip().str.upper().str[0].map({"C": True, "P": False}), "price": mid.where(n("bid") > 0).fillna(n("price")), "vol": n("vol"), "spot": n("spot"), "volume": n("volume").fillna(0), "open": n("open").fillna(0)})
    day = pd.to_datetime(t[found["date"]].astype(str), errors="coerce").dropna().max() if "date" in found else pd.Timestamp.today()
    day = pd.Timestamp(day).normalize()
    problems = []
    for why, bad in (("no expiry", d["expiry"].isna()), ("no strike", ~(d["strike"] > 0)), ("neither call nor put", d["call"].isna()), ("already ended", d["expiry"] <= day), ("no price or volatility", ~((d["price"] > 0) | (d["vol"] > 0)))):
        problems += [{"row": int(i) + 2, "why": why} for i in d.index[bad.fillna(True)][:50]]
    d = d[d["expiry"].notna() & (d["strike"] > 0) & d["call"].notna() & (d["expiry"] > day) & ((d["price"] > 0) | (d["vol"] > 0))]
    d["call"] = d["call"].astype(bool)
    d["name"] = "x"
    if d["vol"].notna().mean() > 0.8:
        vol = d["vol"] / (100 if d["vol"].median() > 3 else 1)
        d["years"] = (d["expiry"] - day).dt.days / 365
        f = smiles.forwards(d[d["price"] > 0]) if (d["price"] > 0).sum() > 20 else pd.DataFrame(columns=["name", "expiry", "forward"])
        d = d.assign(vol=vol).merge(f[["name", "expiry", "forward"]], on=["name", "expiry"], how="left")
        d["forward"] = d["forward"].fillna(d["spot"])
        if d["forward"].isna().all():
            raise ValueError("The file needs the price of the underlying, or prices of calls and puts to find it from")
        d["k"] = np.log(d["strike"] / d["forward"])
        p = d[(d["call"] == (d["k"] > 0)) & d["vol"].between(0.02, 4)].dropna(subset=["k"])
    else:
        p = smiles.points(d, day, 0.04)
    p = p.assign(date=day).sort_values(["expiry", "k"])
    if p.groupby("expiry").size().max() < smiles.LEAST if len(p) else True:
        raise ValueError("No maturity has five strikes that can be used")
    key = uuid.uuid4().hex[:12]
    UPLOADS.mkdir(parents=True, exist_ok=True)
    p[["name", "expiry", "years", "forward", "k", "vol", "strike", "price", "volume", "open", "date"]].to_parquet(UPLOADS / f"{key}.parquet", index=False)
    (UPLOADS / f"{key}.json").write_text(json.dumps({"name": re.sub(r"\.[^.]+$", "", name)[:60] or "My options"}))
    return {"key": f"mine:{key}", "rows": len(t), "used": len(p), "expiries": int(p["expiry"].nunique()), "problems": problems[:50], "problem_count": len(problems)}


def drop(key: str) -> None:
    label(key)
    for end in ("parquet", "json"):
        (UPLOADS / f"{key[5:]}.{end}").unlink(missing_ok=True)

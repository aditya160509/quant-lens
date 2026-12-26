"""HTTP and MCP access to Studio v3. Every result is computed here; the browser never posts one back (PLAN §3.5)."""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import difflib
import io
import json
import re
import time
import zipfile
from functools import lru_cache
from threading import Thread
from typing import Annotated, Any, Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, ValidationError

from app.services.screener_v2.core.data_loader import BACKEND_DATA, normalize_symbol
from app.services.shared.formula import SignalError
from app.services.studio.jobs import JobStore
from app.services.studio_v3.core import (
    analyse,
    backtest,
    book,
    data,
    editor,
    finder,
    formula,
    honest,
    imports,
    levers,
    limits,
    live,
    optimise,
    plain,
    pycode,
    qc_import,
    repo,
    sessions,
    store,
    strategy_tests,
    ta,
    templates,
    validate,
    validations,
    workspace,
)
from app.services.studio_v3.core import compile as compiler
from app.services.studio_v3.core import (
    home as home_rules,
)
from app.services.studio_v3.core import library as lib
from app.services.studio_v3.core import runs as runs_table
from app.services.studio_v3.core.spec import Settings, Strategy
from app.services.studio_v3.core.tree import Tree
from app.services.studio_v3.core.tree import to_python as tree_code
from app.services.studio_v3.features.inputs import COST_PROFILES
from app.services.studio_v3.features.inputs import parse as parse_payload
from app.services.studio_v3.registry import feature_manifest, get_feature, run_feature

PAUSED: set[str] = set()  # sweeps told to wait
RESULTS_DIR = BACKEND_DATA / "studio_v3" / "results"
JOBS = JobStore(path=BACKEND_DATA / "studio_v3" / "jobs.json")

router = APIRouter(prefix="/studio-v3")


class FeatureRequest(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)


class SpecRequest(BaseModel):
    spec: dict[str, Any]
    folder: str = ""
    base_version: int | None = Field(default=None, ge=1)  # the latest version the client saw; a newer one means 409


def _actor(header: str | None) -> str:
    """human, ai_helper or agent:<name>. Anything else is treated as an agent, never silently as a human."""
    a = (header or "human").strip().lower()
    return a if a in {"human", "ai_helper"} or a.startswith("agent") else f"agent:{a}"


def _spec(raw: dict[str, Any]) -> Strategy:
    try:
        return Strategy(**raw)
    except ValidationError as exc:
        raise HTTPException(422, "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())) from exc


# --- manifest, limits, bars ----------------------------------------------------


@router.get("/manifest")
@router.get("/features")
def manifest() -> dict[str, Any]:
    return {"features": feature_manifest(), "cost_profiles": COST_PROFILES, "formula": formula.catalogue()}


@router.get("/limits")
def get_limits() -> dict[str, Any]:
    a = limits.audit()
    return {"freshness": limits.freshness(), "data": {k: v for k, v in a.items() if k != "by_year"}}


@router.get("/data-audit")
def data_audit() -> dict[str, Any]:
    return {"freshness": limits.freshness(), **limits.audit()}


_RULE = {"1w": "W-FRI", "1mo": "ME"}


@router.get("/bars")
def bars(symbols: str, tf: str = "1d", start: str | None = Query(None, alias="from"), end: str | None = Query(None, alias="to"), sealed: bool = False) -> dict[str, Any]:
    """The one price source for every page: daily bars, 1h where held, weekly and monthly resampled. `sealed` stops at the hold-out, for charts a strategy is tuned on."""
    names = [normalize_symbol(s) for s in symbols.replace(",", " ").split() if s][:8]
    if tf not in {"1d", "1w", "1mo"} or not names:
        raise HTTPException(422, "tf must be 1d, 1w or 1mo, with at least one symbol")
    out: dict[str, Any] = {}
    if sealed:
        try:
            last = str(backtest.prepare(Settings(symbols=names[:1], benchmark="")).panel.dates[-1].date())
        except backtest.Refusal:
            return {"tf": tf, "bars": {}, "missing": names}
        end = min(end or last, last)
    p = data.panel(names, start, end)
    for i, s in enumerate(p.symbols):
        df = pd.DataFrame({f: getattr(p, f)[:, i] for f in data.FIELDS}, index=p.dates).dropna(subset=["close"])
        if tf in _RULE:
            df = df.resample(_RULE[tf]).agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna(subset=["close"])
        out[s] = [{"time": str(d.date()), "open": r.open, "high": r.high, "low": r.low, "close": r.close, "volume": 0.0 if np.isnan(r.volume) else r.volume} for d, r in zip(df.index, df.itertuples(), strict=True)]
    return {"tf": tf, "bars": out, "missing": [s for s in names if s not in out]}


@router.get("/bars/seal")
def bars_seal(symbol: str) -> dict[str, Any]:
    """The last day a chart may show of a name a strategy is tuned on: the one before its hold-out. Null when the name is not held."""
    try:
        return {"last": str(backtest.prepare(Settings(symbols=[normalize_symbol(symbol)], benchmark="")).panel.dates[-1].date())}
    except backtest.Refusal:
        return {"last": None}


@router.get("/bars/rank")
def bars_rank(symbol: str, sealed: bool = False) -> dict[str, Any]:
    """Where a name's 12-month momentum (last month skipped) stands against every name held, 0 to 100, on each bar."""
    name = normalize_symbol(symbol)
    if sealed:
        try:
            end = str(backtest.prepare(Settings(symbols=[name], benchmark="")).panel.dates[-1].date())
        except backtest.Refusal:
            return {"points": [], "names": 0}
    else:
        end = None
    p = _momentum_rank(end, data.data_version())
    if name not in p.columns:
        raise HTTPException(404, f"No bars for {name}")
    return {"points": [{"date": str(d.date()), "value": round(float(v) * 100, 1)} for d, v in p[name].dropna().items()], "names": p.shape[1]}


@lru_cache(maxsize=4)
def _momentum_rank(end: str | None, _version: str) -> pd.DataFrame:
    from app.services.studio_v3.core import data_browser

    p = data.panel(data_browser.symbols(), "2004-01-01", end)  # 20 years of ranks; thousands of names over all history would not fit in memory
    close = pd.DataFrame(p.close, index=p.dates, columns=list(p.symbols))
    return (close.shift(21) / close.shift(252) - 1).rank(axis=1, pct=True)


# --- compile and strategies ------------------------------------------------------


@router.post("/compile")
def compile_strategy(request: SpecRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    spec = _spec(request.spec)
    out = compiler.compile_spec(spec)
    schedule = sessions.schedule_of(spec.code) if spec.code.strip() else spec.frequency
    return {**out, "ms": round((time.perf_counter() - t0) * 1000, 2), "next_sessions": sessions.upcoming(schedule, pd.Timestamp.now(tz="America/New_York").tz_localize(None))}


class PlainRequest(BaseModel):
    text: str


@router.post("/plain-english")
def plain_english(request: PlainRequest) -> dict[str, Any]:
    """Sentence -> rule fields for review; nothing is saved or run."""
    try:
        return plain.to_spec(request.text)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/to-python")
def to_python(request: SpecRequest) -> dict[str, str]:
    """Formula -> Python, one way (the formulas stay); a blank spec gets the starter."""
    spec = _spec(request.spec)
    return {"code": pycode.from_formulas(spec) if spec.entry_long.strip() or spec.entry_short.strip() else pycode.TEMPLATE}


@router.post("/build/tree")
def tree_python(tree: Tree) -> dict[str, str]:
    """The Python an allocation tree runs as."""
    return {"code": tree_code(tree)}


class CodeRequest(BaseModel):
    code: str


@router.post("/format-python")
def format_python(request: CodeRequest) -> dict[str, str]:
    """ruff format; code that does not parse comes back unchanged."""
    import subprocess
    import sys
    from pathlib import Path

    ruff = Path(sys.executable).with_name("ruff")
    p = subprocess.run([str(ruff), "format", "--line-length", "110", "-"], check=False, input=request.code, capture_output=True, text=True, timeout=10)
    return {"code": p.stdout if p.returncode == 0 and p.stdout else request.code}


class BuildProjectDocument(BaseModel):
    code: str = Field(max_length=200_000)
    file: str = Field(default="main.py", max_length=128)
    files: dict[str, str] = Field(default_factory=dict, max_length=50)


def _editor_project(request: BuildProjectDocument) -> Strategy:
    sources = {**request.files, request.file: request.code}
    main = sources.pop("main.py", "")
    if not request.file.endswith(".py"):
        raise HTTPException(422, "Select a Python file.")
    return _spec({"code": main, "files": sources})


class BuildTestRequest(BaseModel):
    code: str = Field(default="", max_length=200_000)  # main.py
    files: dict[str, str] = Field(default_factory=dict, max_length=50)
    file: str | None = Field(default=None, max_length=128)  # run one test file
    name: str | None = Field(default=None, max_length=128)  # run one test


@router.post("/build/test")
def run_strategy_tests(request: BuildTestRequest) -> dict[str, Any]:
    """Runs def test_* from the project's test_*.py files in the sandbox child; `from studio.testing import bars` is the fixture."""
    return strategy_tests.run({**request.files, "main.py": request.code}, request.file, request.name)


class BuildCellsRequest(BaseModel):
    code: str = Field(default="", max_length=200_000)
    files: dict[str, str] = Field(default_factory=dict)
    file: str = Field(default="main.py", max_length=128)
    upto: int = Field(default=0, ge=0)
    only: bool = True  # True: Run cell; False: Run above and this cell
    symbols: list[str] = Field(default_factory=lambda: ["SPY"], max_length=5)


class KernelRequest(BaseModel):
    key: str = Field(pattern=r"^[\w:.-]{1,80}$")  # one live namespace per key (a notebook file or a Console session)
    code: str = Field(default="", max_length=200_000)
    files: dict[str, str] = Field(default_factory=dict)
    file: str = Field(default="main.py", max_length=128)
    cells: list[int] = Field(default_factory=list, max_length=500)
    symbols: list[str] = Field(default_factory=lambda: ["SPY"], max_length=5)


@router.post("/build/kernel")
def run_kernel(request: KernelRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Runs the chosen cells in a live namespace kept between calls; `restarted` says it started fresh (re-run earlier cells)."""
    try:
        return strategy_tests.kernel_run(f"{_actor(x_studio_actor)}:{request.key}", {**request.files, "main.py": request.code}, request.file, request.cells,
                                         [normalize_symbol(s) for s in request.symbols])
    except KeyError as e:
        raise HTTPException(404, str(e)) from e


@router.delete("/build/kernel/{key}")
def reset_kernel(key: str, x_studio_actor: str | None = Header(None)) -> dict[str, bool]:
    strategy_tests.kernel_reset(f"{_actor(x_studio_actor)}:{key}")
    return {"reset": True}


@router.post("/build/cells")
def run_cells(request: BuildCellsRequest) -> dict[str, Any]:
    """Runs the `# %%` cells of one file up to `upto` in the sandbox child; `from studio.research import load` returns a symbol's bars as a DataFrame."""
    try:
        return strategy_tests.run_cells({**request.files, "main.py": request.code}, request.file, request.upto, request.only, [normalize_symbol(s) for s in request.symbols])
    except KeyError as e:
        raise HTTPException(404, str(e)) from e


class BuildCheckRequest(BuildProjectDocument):
    params: dict[str, float] = Field(default_factory=dict)
    strictness: Literal["basic", "strict"] = "basic"  # strict adds unused imports and the studio-api header
    severity: dict[str, Literal["error", "warning", "info", "off"]] = Field(default_factory=dict)  # per problem code


class BuildProblem(BaseModel):
    severity: str
    file: str = "main.py"
    line: int
    column: int
    end_column: int
    code: str
    message: str
    fix: dict[str, Any] | None = None  # {title, edits[{line, column, end_line, end_column, text}]}


class BuildCheckResult(BaseModel):
    problems: list[BuildProblem]


@router.post("/build/check", response_model=BuildCheckResult)
def check_python(request: BuildCheckRequest) -> BuildCheckResult:
    project = _editor_project(request)
    modules = {name[:-3] for name in project.files if name.endswith(".py")}
    return BuildCheckResult(problems=pycode.lint(request.code, request.params, file=request.file, modules=modules, strictness=request.strictness, severity=request.severity))


@router.post("/build/typecheck", response_model=BuildCheckResult)
def typecheck_python(request: BuildCheckRequest) -> BuildCheckResult:
    """Type errors from ty over the project files (B-33). Names the linter already reports are left to it."""
    project = _editor_project(request)
    return BuildCheckResult(problems=pycode.typecheck({"main.py": project.code, **project.files}, request.file))


class BuildCompleteRequest(BaseModel):
    scope: str = Field(max_length=40)
    code: str = Field(default="", max_length=200_000)
    prefix: str = Field(default="", max_length=100)
    params: list[str] = Field(default_factory=list, max_length=1000)
    symbols: list[str] = Field(default_factory=list, max_length=5000)


class BuildMember(BaseModel):
    name: str
    kind: str
    signature: str | None
    documentation: str | None
    insert_text: str | None = None


class BuildSignatureRequest(BuildCompleteRequest):
    name: str = Field(min_length=1, max_length=100)


@router.post("/build/complete", response_model=list[BuildMember])
def complete_python(request: BuildCompleteRequest) -> list[dict]:
    return pycode.editor_members(request.scope, request.code, request.prefix, params=request.params, symbols=request.symbols)


@router.post("/build/signature", response_model=BuildMember | None)
def signature_python(request: BuildSignatureRequest) -> dict | None:
    return next((item for item in pycode.editor_members(request.scope, request.code, request.name)
                 if item["name"] == request.name and item["signature"]), None)


class BuildDefinitionRequest(BuildProjectDocument):
    line: int = Field(ge=1)
    column: int = Field(ge=1)


class BuildDefinition(BaseModel):
    file: str
    name: str
    line: int
    column: int


def _navigate_python(request: BuildDefinitionRequest, *, references=False, new_name=None):
    project = _editor_project(request)
    try:
        return pycode.navigate(request.code, request.line, request.column, file=request.file,
                               files=project.project_files(), references=references, new_name=new_name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/build/definition", response_model=list[BuildDefinition])
def define_python(request: BuildDefinitionRequest):
    return _navigate_python(request)


@router.post("/build/references", response_model=list[BuildDefinition])
def reference_python(request: BuildDefinitionRequest):
    return _navigate_python(request, references=True)


class BuildRenameRequest(BuildDefinitionRequest):
    new_name: str = Field(min_length=1, max_length=100)


@router.post("/build/rename", response_model=dict[str, str])
def rename_python(request: BuildRenameRequest):
    return _navigate_python(request, new_name=request.new_name)


class BuildOutlineRequest(BaseModel):
    code: str = Field(max_length=200_000)


class BuildSymbol(BaseModel):
    name: str
    kind: Literal["class", "method", "function", "indicator"]
    line: int
    column: int
    end_line: int
    end_column: int
    children: list[BuildSymbol]


@router.post("/build/outline", response_model=list[BuildSymbol])
def outline_python(request: BuildOutlineRequest) -> list[dict]:
    return pycode.outline(request.code)


class BuildChecksRequest(BaseModel):
    spec: dict[str, Any]
    settings: Settings | None = None


class BuildDataUse(BaseModel):
    role: str
    fields: list[str]
    windows: list[int]


class BuildChecksResult(BaseModel):
    warmup_bars: int
    warmup_share: float | None = None
    warnings: list[str] = Field(default_factory=list)
    first_eligible_date: str | None
    data_used: list[BuildDataUse]
    period: list[str]
    universe: dict[str, Any]
    survivorship: dict[str, Any]
    parameters: dict[str, float]


@router.post("/build/checks", response_model=BuildChecksResult)
def build_checks(request: BuildChecksRequest) -> dict[str, Any]:
    """Warm-up bars, the data each rule reads and survivorship exposure for the Build checks card (B-119)."""
    try:
        return backtest.checks(_spec(request.spec), request.settings or Settings(symbols=[], benchmark="SPY"))
    except backtest.Refusal as exc:
        raise HTTPException(422, str(exc)) from exc


class QuantConnectImportRequest(BaseModel):
    source: str = Field(min_length=1, max_length=400_000)


class QuantConnectRewrite(BaseModel):
    line: int
    before: str
    after: str
    reason: str | None = None


class QuantConnectLeftover(BaseModel):
    line: int
    source: str
    reason: str


class QuantConnectImportResult(BaseModel):
    ok: bool
    code: str
    symbols: list[str]
    settings: dict[str, Any]
    warmup: int | None = None
    converted: list[QuantConnectRewrite]
    unconverted: list[QuantConnectLeftover]
    problems: list[BuildProblem]


@router.post("/build/import-quantconnect", response_model=QuantConnectImportResult)
def import_quantconnect(request: QuantConnectImportRequest) -> dict[str, Any]:
    """Keep the user's QuantConnect algorithm, rewrite the calls Studio can run, list every line left behind (B-163)."""
    return qc_import.convert(request.source)


class Logpoint(BaseModel):
    file: str = Field(max_length=200)
    line: int = Field(ge=1)
    message: str = Field(min_length=1, max_length=500)


class PreviewRequest(BaseModel):
    spec: dict
    symbol: str = "SPY"
    symbols: list[str] | None = Field(default=None, max_length=50)  # default: Strategy.universe, else `symbol`
    years: float = Field(default=2.0, ge=0.5, le=10)
    repaint: bool = True  # False: skip the look-ahead replay for a fast typing preview
    logpoints: list[Logpoint] = Field(default_factory=list, max_length=50)
    coverage: bool = False  # record which strategy lines ran (the coverage gutter); slows the preview


class ConditionRequest(PreviewRequest):
    expression: str = Field(min_length=1, max_length=8192)


class ConditionResult(BaseModel):
    symbol: str
    observations: int
    true_count: int
    true_rate: float | None
    last_true_date: str | None
    fired_dates: list[str]
    constant: bool | None


def _condition_stats(expression: str, params: dict[str, float], symbol: str, years: float = 2.0) -> ConditionResult:
    try:
        formula.parse(expression, params)
        prepared = backtest.prepare(Settings(symbols=[symbol], benchmark=""))
        panel = prepared.panel
        dates = panel.dates
        values = formula.evaluate(expression, prepared.sig_bars, dates, params)[:, 0]
    except SignalError as exc:
        raise HTTPException(422, {"message": exc.message, "start": exc.start, "end": exc.end,
                                  "hint": "Correct the condition before inspecting it."}) from exc
    except backtest.Refusal as exc:
        raise HTTPException(422, str(exc)) from exc

    visible = dates >= dates[-1] - pd.DateOffset(days=round(365.25 * years))
    observed = visible & np.isfinite(panel.close[:, 0]) & np.isfinite(values)
    fired = observed & (values > 0)
    fired_dates = dates[fired].strftime("%Y-%m-%d").tolist()
    count, observations = len(fired_dates), int(observed.sum())
    return ConditionResult(
        symbol=panel.symbols[0], observations=observations, true_count=count,
        true_rate=count / observations if observations else None,
        last_true_date=fired_dates[-1] if fired_dates else None, fired_dates=fired_dates,
        constant=(count == observations) if observations and count in (0, observations) else None,
    )


@router.post("/build/condition", response_model=ConditionResult)
def inspect_condition(request: ConditionRequest) -> ConditionResult:
    return _condition_stats(request.expression, _spec(request.spec).values(), request.symbol, request.years)


class TraceRequest(BaseModel):
    spec: dict
    symbol: str = "SPY"
    years: float = Field(default=2.0, ge=0.5, le=10)
    expressions: list[Annotated[str, Field(min_length=1, max_length=8192)]] = Field(min_length=1, max_length=60)


class TraceResult(BaseModel):
    symbol: str
    dates: list[str]
    values: dict[str, list[float | None]]  # expression -> one value a bar, None before its window is full
    errors: dict[str, str]


@router.post("/build/trace", response_model=TraceResult)
def trace_expressions(request: TraceRequest) -> TraceResult:
    """Every operand and condition of a rule, bar by bar on one name, so the page can show why the rule was true or false."""
    params = _spec(request.spec).values()
    try:
        prepared = backtest.prepare(Settings(symbols=[request.symbol], benchmark=""))
    except backtest.Refusal as exc:
        raise HTTPException(422, str(exc)) from exc
    panel = prepared.panel
    seen = (panel.dates >= panel.dates[-1] - pd.DateOffset(days=round(365.25 * request.years))) & np.isfinite(panel.close[:, 0])
    values, errors = {}, {}
    for text in dict.fromkeys(request.expressions):
        try:
            formula.parse(text, params)
            column = formula.evaluate(text, prepared.sig_bars, panel.dates, params)[:, 0][seen].astype(float)
        except SignalError as exc:
            errors[text] = exc.message
            continue
        values[text] = [float(f"{v:.6g}") if np.isfinite(v) else None for v in column]
    return TraceResult(symbol=panel.symbols[0], dates=panel.dates[seen].strftime("%Y-%m-%d").tolist(), values=values, errors=errors)


class EditorPosition(BaseModel):
    code: str = Field(max_length=200_000)
    line: int = Field(ge=1)
    column: int = Field(ge=1)
    params: dict[str, dict[str, Any]] = Field(default_factory=dict)  # name -> {value, min, max, step}
    last_values: dict[str, float] = Field(default_factory=dict)  # formula text -> value from the last preview


class HoverResult(BaseModel):
    contents: str
    lookback_bars: int | None
    last_value: float | None
    range: dict[str, int]


@router.post("/build/hover", response_model=HoverResult | None)
def hover_python(request: EditorPosition) -> dict | None:
    """Markdown docs for the symbol at the cursor, with lookback bars for a formula and the parameter range for a parameter."""
    return editor.hover(request.code, request.line, request.column, request.params, request.last_values)


class InlayRequest(BaseModel):
    code: str = Field(max_length=200_000)
    params: dict[str, float] = Field(default_factory=dict)
    last_values: dict[str, float] = Field(default_factory=dict)


@router.post("/build/inlay-hints")
def inlay_python(request: InlayRequest) -> list[dict[str, Any]]:
    return editor.inlay_hints(request.code, request.params, request.last_values)


class LensRequest(BaseModel):
    code: str = Field(max_length=200_000)
    symbol: str = "SPY"
    params: dict[str, float] = Field(default_factory=dict)
    debug_from: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.post("/build/codelens")
def codelens_python(request: LensRequest) -> list[dict[str, Any]]:
    """Run and debug lenses above on_bar and on_data, and the true-rate of each literal ctx.rule on the symbol's last 2 years."""
    symbol = normalize_symbol(request.symbol)
    rates = {}
    for _, expression in editor.formula_literals(request.code):
        try:
            rates[expression] = _condition_stats(expression, request.params, symbol).model_dump()
        except HTTPException:
            continue  # a rule that does not parse is lint's job
    return editor.code_lens(request.code, symbol, rates, request.debug_from)


class CodeActionRequest(BaseModel):
    code: str = Field(max_length=200_000)
    line: int = Field(ge=1)
    column: int = Field(ge=1)
    end_line: int | None = Field(default=None, ge=1)
    end_column: int | None = Field(default=None, ge=1)


@router.post("/build/code-actions")
def code_actions_python(request: CodeActionRequest) -> list[dict[str, Any]]:
    return editor.code_actions(request.code, request.line, request.column, request.end_line, request.end_column)


class RefactorRequest(BuildProjectDocument):
    op: Literal["inline", "move", "signature"]
    line: int = Field(default=1, ge=1)
    column: int = Field(default=1, ge=1)
    symbol: str = Field(default="", max_length=128)
    target: str = Field(default="", max_length=128)
    params: list[dict[str, Any]] = Field(default_factory=list, max_length=50)  # signature: the new parameter list [{name, default?}]


@router.post("/build/refactor")
def refactor_python(request: RefactorRequest) -> dict[str, str]:
    """Returns only the files that change (like /build/rename); an unsafe refactoring is a 422 with the reason."""
    try:
        return editor.refactor({**request.files, request.file: request.code}, request.file, request.op, line=request.line, column=request.column,
                               symbol=request.symbol, target=request.target, params=request.params)
    except editor.RefactorError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/build/organise-imports")
def organise_imports_python(request: CodeRequest) -> dict[str, str]:
    return {"code": editor.organise_imports(request.code)}


class FormatRangeRequest(CodeRequest):
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)


@router.post("/build/format-range")
def format_range_python(request: FormatRangeRequest) -> dict[str, str]:
    return {"code": editor.format_range(request.code, request.start_line, request.end_line)}


@router.post("/build/migrate")
def migrate_python(request: CodeRequest) -> dict[str, Any]:
    """Bring code to the current `# studio-api` version; returns the new code and what changed."""
    return editor.migrate(request.code)


class PreviewLog(BaseModel):
    date: str
    symbol: str | None
    line: int
    text: str
    level: str
    fields: dict[str, Any] | None = None


class PreviewPlotPoint(BaseModel):
    date: str
    symbol: str | None
    value: float | None


class StrategyFrame(BaseModel):
    file: str
    line: int
    column: int
    function: str


class StrategyProblem(BaseModel):
    file: str | None = None
    line: int | None = None
    column: int | None = None
    exception_type: str | None = None
    traceback: list[StrategyFrame] | None = None
    locals: dict[str, Any] | None = None  # at the failing bar: symbol, date, bar_index, variables of the failing frame, self attributes (state)


class PreviewWarmup(BaseModel):
    inferred_bars: int | None = None  # longest window the rules need; the first date with every value is inferred_start_date
    inferred_start_date: str | None = None
    bars: int
    first_eligible_date: str | None
    first_eligible_by_symbol: dict[str, str | None]


class PreviewMark(BaseModel):
    date: str
    symbol: str
    label: str


class PreviewTableRow(BaseModel):
    date: str
    symbol: str | None
    cells: dict[str, str | bool | int | float | None]


class PreviewResult(BaseModel):
    status: str
    reason: str | None = None
    line: int | None = None
    problem: StrategyProblem | None = None
    symbol: str | None = None
    symbols: list[str] | None = None
    symbol_stats: list[dict[str, Any]] | None = None
    regimes: list[dict[str, Any]] | None = None
    regime_pnl: list[dict[str, Any]] | None = None
    bars_by_symbol: dict[str, list[dict[str, Any]]] | None = None
    window: dict[str, str] | None = None
    bars: list[dict[str, Any]]
    trades: list[dict[str, Any]]
    total_return: float | None = None
    equity: list[dict[str, Any]] | None = None  # the account over the window, starting at 1
    repaint: dict[str, Any] | None = None
    logs: list[PreviewLog] | None = None
    plots: dict[str, list[PreviewPlotPoint]] | None = None
    plot_charts: dict[str, str] | None = None
    draw: dict | None = None
    marks: list[PreviewMark] | None = None
    tables: dict[str, list[PreviewTableRow]] | None = None
    warmup: PreviewWarmup | None = None
    risk_events: list[dict[str, Any]] | None = None
    settings_overrides: dict[str, Any] | None = None
    usage: dict[str, float] | None = None  # seconds and memory_mb of the strategy process, with their limits
    order_lines: list[dict[str, Any]] | None = None  # {file, line, count, dates[<=5]}: strategy lines that placed orders
    profile: dict[str, Any] | None = None  # only from POST /build/profile
    coverage: dict[str, Any] | None = None  # {file: {hit, lines}} when the request asked for coverage
    invariants: dict[str, Any] | None = None  # {count, rows[{date, symbol, file, line, text}]}; present only when an assert_invariant failed


class DebugBreakpointRequest(BaseModel):
    file: str = Field(default="main.py", max_length=128)
    line: int = Field(ge=1)
    condition: str | None = Field(default=None, max_length=500)
    hit: int | None = Field(default=None, ge=1)  # stop on the Nth condition-true hit of the run
    trigger: dict[str, Any] | None = None  # {file, line}: the breakpoint is live only after this line ran
    exceptions: bool = False  # stop where any exception is raised, even one the code catches
    watch: str | None = Field(default=None, max_length=64, pattern=r"^(self\.)?[A-Za-z_]\w*$")  # data breakpoint: stop where this value changes


class BuildDebugRequest(PreviewRequest):
    date: dt.date
    step: Literal[-1, 0, 1] = 0
    event: Literal["order", "fill", "equity"] | None = None
    loss_fraction: float | None = Field(default=None, gt=0, le=1)
    breakpoint: DebugBreakpointRequest | None = None
    step_line: bool | Literal["into", "over", "out"] = False  # with `breakpoint` naming the paused line: stop at the next line on the same bar; true means "into"
    settings: Settings | None = None


class WatchRequest(PreviewRequest):
    date: dt.date
    expressions: list[str] = Field(min_length=1, max_length=20)
    history: int = Field(default=20, ge=1, le=500)


@router.post("/build/watch")
def watch_expressions(request: WatchRequest) -> list[dict[str, Any]]:
    """Formula watches at a paused bar with their recent history. A formula that does not parse comes back on its own row with an error."""
    try:
        return backtest.watch(_spec(request.spec), normalize_symbol(request.symbol), request.date.isoformat(), request.expressions, request.history)
    except backtest.Refusal as exc:
        raise HTTPException(422, str(exc)) from exc


class DebugOrder(BaseModel):
    symbol: str
    quantity_or_direction: float
    exit_side: int
    limit: float | None
    stop: float | None
    canceled: bool


class DebugFill(BaseModel):
    symbol: str
    side: str
    quantity: float
    price: float
    fee: float


class DebugBreakpointHit(BaseModel):
    file: str
    line: int
    hit_count: int
    locals: dict[str, Any]
    watch: dict[str, Any] | None = None  # data breakpoint: {name, before, after}
    stack: list[dict[str, Any]] = []  # the strategy's frames, innermost first: {file, line, function}
    exception: str | None = None


class BuildDebugResult(BaseModel):
    date: str
    symbol: str
    bar_index: int
    state: dict[str, Any]
    context: dict[str, float | None]
    orders: list[DebugOrder]
    fills: list[DebugFill]
    events: list[dict[str, Any]] = []  # this bar's order events in the order they happened
    previous_date: str | None
    next_date: str | None
    breakpoint: DebugBreakpointHit | None = None
    equity_change: float | None = None


@router.post("/build/debug", response_model=BuildDebugResult, response_model_exclude_unset=True)
def debug_python(request: BuildDebugRequest) -> dict:
    symbol, settings, spec = normalize_symbol(request.symbol), request.settings, _spec(request.spec)
    if settings is None:  # the preview's universe, so a paused bar shows the trades the preview shows
        names = backtest.resolve_universe(pycode.universe_attribute(spec.code), [symbol])
        symbol = symbol if symbol in names else names[0]
        settings = Settings(symbols=names, benchmark="")
    if request.step_line and (not request.breakpoint or request.step or request.event):
        raise HTTPException(422, "Step a line from a paused file and line: send `breakpoint` with step_line and no step or event.")
    if sum(bool(item) for item in (request.step, request.event, request.breakpoint)) > 1:
        raise HTTPException(422, "Choose a session step, event jump or breakpoint.")
    if (request.event == "equity") != (request.loss_fraction is not None):
        raise HTTPException(422, "Set loss_fraction only for an equity event.")
    breakpoint = None
    if request.breakpoint:
        source = spec.project_files().get(request.breakpoint.file)
        if source is None or not request.breakpoint.file.endswith(".py") or request.breakpoint.line > len(source.splitlines()):
            raise HTTPException(422, "Choose an existing line in a Python project file.")
        try:
            condition = pycode.breakpoint_condition(request.breakpoint.condition)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        trigger = request.breakpoint.trigger
        if trigger is not None:
            tsource = spec.project_files().get(str(trigger.get("file")))
            if tsource is None or not isinstance(trigger.get("line"), int) or not 1 <= trigger["line"] <= len(tsource.splitlines()):
                raise HTTPException(422, "The trigger must be an existing line in a Python project file.")
            trigger = {"file": trigger["file"], "line": trigger["line"]}
        breakpoint = {"file": request.breakpoint.file, "line": request.breakpoint.line, "condition": condition, "step": "into" if request.step_line is True else request.step_line,
                      "hit": request.breakpoint.hit, "trigger": trigger, "watch": request.breakpoint.watch, "exceptions": request.breakpoint.exceptions}
    try:
        return backtest.debug_bar(spec, settings, symbol, request.date.isoformat(), request.step,
                                  "breakpoint" if breakpoint else request.event, breakpoint, request.loss_fraction)
    except backtest.Refusal as exc:
        raise HTTPException(422, str(exc)) from exc
    except pycode.CodeError as exc:
        raise HTTPException(422, {"message": exc.message, **exc.problem}) from exc


@router.post("/preview", response_model=PreviewResult, response_model_exclude_unset=True)
def preview(request: PreviewRequest) -> dict[str, Any]:
    try:
        return backtest.preview(_spec(request.spec), request.symbol, request.years, symbols=[normalize_symbol(s) for s in request.symbols] if request.symbols else None, repaint=request.repaint,
                                logpoints=[p.model_dump() for p in request.logpoints], coverage=request.coverage)
    except backtest.Refusal as exc:
        return {"status": "skipped", "reason": exc.reason, "bars": [], "trades": []}
    except pycode.CodeError as exc:
        return {"status": "error", "reason": exc.message, "line": exc.line, "problem": exc.problem, "bars": [], "trades": []}


@router.post("/build/profile", response_model=PreviewResult, response_model_exclude_unset=True)
def profile_python(request: PreviewRequest) -> dict[str, Any]:
    """The preview run with the profiler on: `profile.lines` are the 10 slowest strategy lines and `profile.functions` the time per function. Slower than a preview."""
    try:
        return backtest.preview(_spec(request.spec), request.symbol, request.years, symbols=[normalize_symbol(s) for s in request.symbols] if request.symbols else None, profile=True)
    except backtest.Refusal as exc:
        return {"status": "skipped", "reason": exc.reason, "bars": [], "trades": []}
    except pycode.CodeError as exc:
        return {"status": "error", "reason": exc.message, "line": exc.line, "problem": exc.problem, "bars": [], "trades": []}


@router.get("/strategies/{sid}/holdout")
def holdout_log(sid: str) -> dict[str, Any]:
    _known(store.get, sid)
    looks = validate.holdout_looks(sid)
    return {"looks": looks, "questions": honest.QUESTIONS, "left": max(0, honest.QUESTIONS - sum(bool(x.get("asked")) for x in looks)), "agent_budget": honest.FOR_AGENTS}


class HoldoutAsk(BaseModel):
    payload: dict[str, Any] = {}
    metric: str = "expected"
    at: float = 0.0


@router.post("/strategies/{sid}/holdout/ask")
def ask_holdout(sid: str, request: HoldoutAsk, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """A yes or no about the sealed days; the numbers stay sealed."""
    spec, settings, sid, version = parse_payload({**request.payload, "strategy_id": sid})
    try:
        return honest.ask(spec, settings, sid, version, _actor(x_studio_actor), request.metric, request.at)
    except backtest.Refusal as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/strategies/{sid}/holdout/open")
def open_holdout(sid: str, request: HoldoutAsk, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """The numbers of the sealed days, for a person. From then on they count as seen."""
    spec, settings, sid, version = parse_payload({**request.payload, "strategy_id": sid})
    actor = _actor(x_studio_actor)
    if actor.startswith("agent"):
        raise HTTPException(403, "Agents can ask the hold-out for a pass or a fail, not for its numbers")
    prep = backtest.prepare(settings)
    if not prep.holdout_from:
        raise HTTPException(422, "No days were held back")
    hold, line = validate.reveal(spec, settings, prep, validate._daily(backtest.simulate(spec, prep, settings).equity), sid, version, actor)
    return backtest._clean({"holdout": hold, "line": line})


class IdeaRequest(BaseModel):
    text: str = Field(max_length=2000)
    metric: str = "sharpe"
    op: str = "below"
    value: float = 0.0


@router.get("/strategies/{sid}/ideas")
def list_ideas(sid: str) -> dict[str, Any]:
    _known(store.get, sid)
    return {"ideas": honest.ideas(sid), "tries": store.ledger(sid, detail=False)["raw"]}


@router.post("/strategies/{sid}/ideas")
def write_idea(sid: str, request: IdeaRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    _known(store.get, sid)
    try:
        return {"ideas": honest.write_idea(sid, request.text, request.metric, request.op, request.value, _actor(x_studio_actor)), "tries": store.ledger(sid, detail=False)["raw"]}
    except backtest.Refusal as exc:
        raise HTTPException(422, str(exc)) from exc


class FreezeRequest(BaseModel):
    version: int | None = None
    why: str = ""  # typed when the version is below the grade the reader asks for
    as_of: str | None = None


@router.post("/strategies/{sid}/freeze")
def freeze_paper(sid: str, request: FreezeRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Freeze a version to paper. Agents cannot freeze: it needs a human click (PAGES §10.5)."""
    actor = _actor(x_studio_actor)
    if actor.startswith("agent"):
        raise HTTPException(403, "Freezing to paper needs a human click")
    s = _known(store.get, sid, request.version)
    if (stop := validations.may_go_live(sid, s["version"])) and len(request.why.strip()) < 10:
        raise HTTPException(409, f"{stop}. Write why it should start anyway.")
    if stop:
        store.log(actor, "override_grade", sid, {"version": s["version"], "stopped_by": stop, "why": request.why.strip()})
    return live.freeze(sid, s["version"], request.as_of, actor)


@router.post("/strategies/{sid}/paper/stop")
def stop_paper(sid: str, request: FreezeRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Stop and flatten a version's paper record. Like freezing, it needs a human click."""
    actor = _actor(x_studio_actor)
    if actor.startswith("agent"):
        raise HTTPException(403, "Stopping paper needs a human click")
    s = _known(store.get, sid, request.version)
    return _guarded(live.stop, sid, s["version"], actor)


@router.get("/strategies/{sid}/paper")
def paper_status(sid: str) -> dict[str, Any]:
    """Paper segments and the latest Live run's summary (return, today's P&L, time), for the Build status strip."""
    _known(store.get, sid)
    return {"segments": live.segments(sid), "last": home_rules._last_live(sid), "freshness": limits.freshness()}


class ChannelsRequest(BaseModel):
    urls: list[str]
    quiet: str = ""


@router.put("/strategies/{sid}/channels")
def put_channels(sid: str, request: ChannelsRequest) -> dict[str, Any]:
    _known(store.get, sid)
    return {"channels": [{"kind": c["url"].split("://")[0], "quiet": c["quiet"]} for c in live.set_channels(sid, request.urls, request.quiet)]}


@router.post("/strategies/{sid}/test-alert")
def test_alert(sid: str) -> dict[str, Any]:
    _known(store.get, sid)
    return {"sent": live.deliver(sid, "Studio test alert", "This is a test alert from Studio.")}


@router.get("/templates/stats")
def template_stats() -> dict[str, Any]:
    """Each starter's backtest on its default universe; "computing" until the background pass finishes."""
    return templates.stats()


@router.get("/templates")
def get_templates() -> dict[str, Any]:
    return {"templates": templates.list_templates(), "python_templates": templates.list_python_templates(), "results_pages": templates.RESULTS_PAGES}


@router.get("/indicators")
def get_indicators() -> dict[str, Any]:
    """Ready indicators for `self.use(ta.X)`: name, title, overlay or own pane, inputs as (default, min, max, step), plotted outputs."""
    return {"indicators": ta.catalogue()}


@router.get("/strategies")
def list_strategies(archived: bool = False) -> dict[str, Any]:
    return {"strategies": store.list_strategies(archived)}


@router.post("/strategies")
def create_strategy(request: SpecRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    return store.create(_spec(request.spec), _actor(x_studio_actor), request.folder)


@router.post("/strategies/import")
def import_strategy(request: SpecRequest, save: bool = False, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Recompile an imported JSON spec and show the findings before anything is saved (H-4)."""
    spec = _spec(request.spec)
    found = compiler.compile_spec(spec)
    saved = store.create(spec, _actor(x_studio_actor), request.folder) if save and found["ok"] else None
    return {"compile": found, "spec": spec.model_dump(), "saved": saved}


def _known(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc


def _guarded(fn, *args, **kwargs):
    """Workspace calls: a refusal becomes a 4xx whose detail names the fix; an unknown id a 404."""
    try:
        return fn(*args, **kwargs)
    except workspace.Refused as exc:
        raise HTTPException(exc.status, {"message": str(exc), **exc.extra}) from exc
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc


@router.get("/strategies/{sid}")
def get_strategy(sid: str, version: int | None = None) -> dict[str, Any]:
    return _known(store.get, sid, version)


@router.put("/strategies/{sid}")
def save_version(sid: str, request: SpecRequest, x_studio_actor: str | None = Header(None), x_studio_session: str | None = Header(None)) -> dict[str, Any]:
    _guarded(workspace.check_writer, sid, x_studio_session)
    try:
        made = _known(store.save_version, sid, _spec(request.spec), _actor(x_studio_actor), base_version=request.base_version)
        Thread(target=repo.saved, args=(sid,), daemon=True).start()
        return made
    except store.VersionLocked as exc:
        raise HTTPException(423, str(exc)) from exc
    except store.VersionConflict as exc:
        raise HTTPException(409, str(exc)) from exc


class ProjectFileUpdate(BaseModel):
    operation: Literal["create", "save", "rename", "delete"]
    name: str = Field(min_length=1, max_length=128)
    source: str | None = Field(default=None, max_length=200_000)
    new_name: str | None = Field(default=None, max_length=128)
    base_version: int = Field(ge=1)


@router.get("/strategies/{sid}/files")
def get_project_files(sid: str, version: int | None = None, base_version: int | None = None) -> dict[str, Any]:
    saved = _known(store.get, sid, version)
    files = _spec(saved["spec"]).project_files()
    result: dict[str, Any] = {"version": saved["version"], "files": files}
    if base_version is not None:
        base = _spec(_known(store.get, sid, base_version)["spec"]).project_files()
        result["diffs"] = {
            name: "".join(difflib.unified_diff(base.get(name, "").splitlines(keepends=True), files.get(name, "").splitlines(keepends=True),
                                               fromfile=name if name in base else "/dev/null", tofile=name if name in files else "/dev/null"))
            for name in sorted(set(base) | set(files)) if base.get(name) != files.get(name)
        }
    return result


@router.patch("/strategies/{sid}/files")
def update_project_file(sid: str, request: ProjectFileUpdate, x_studio_actor: str | None = Header(None), x_studio_session: str | None = Header(None)) -> dict[str, Any]:
    _guarded(workspace.check_writer, sid, x_studio_session)
    saved = _known(store.get, sid)
    if saved["version"] != request.base_version:
        raise HTTPException(409, f"Strategy is at version {saved['version']}. Reload before saving.")
    spec = _spec(saved["spec"])
    files = spec.project_files()
    name, operation = request.name, request.operation
    if operation == "create":
        if name in files:
            raise HTTPException(409, "That filename already exists.")
        files[name] = request.source or ""
    elif name not in files:
        raise HTTPException(404, "File not found.")
    elif operation == "save":
        if request.source is None:
            raise HTTPException(422, "Include source to save this file.")
        files[name] = request.source
    elif name == "main.py":
        raise HTTPException(422, "main.py is the project entry point.")
    elif operation == "delete":
        del files[name]
    else:
        new_name = request.new_name
        if not new_name:
            raise HTTPException(422, "Provide a new filename.")
        if new_name in files:
            raise HTTPException(409, "That filename already exists.")
        files[new_name] = files.pop(name)
    code = files.pop("main.py")
    if len(code.encode("utf-8")) > 200_000:
        raise HTTPException(422, "main.py exceeds 200 KB.")
    updated = _spec({**spec.model_dump(), "code": code, "files": files})
    try:
        versioned = _known(store.save_version, sid, updated, _actor(x_studio_actor), base_version=request.base_version)
    except store.VersionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except store.VersionLocked as exc:
        raise HTTPException(423, str(exc)) from exc
    return {"version": versioned["version"], "files": _spec(versioned["spec"]).project_files()}


@router.post("/strategies/{sid}/versions/{version}/restore")
def restore_version(sid: str, version: int, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Copy an old version to a new latest one; nothing is deleted."""
    return _known(store.restore, sid, version, _actor(x_studio_actor))


@router.post("/strategies/{sid}/versions/{version}/branch")
def branch_version(sid: str, version: int, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Start a new strategy from an old version."""
    return _known(store.branch, sid, version, _actor(x_studio_actor))


@router.get("/strategies/{sid}/blame")
def blame_file(sid: str, file: str = "main.py") -> list[dict[str, Any]]:
    """Each line of the latest file with the version that last changed it."""
    return _known(store.blame, sid, file)


class VersionLabel(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    tags: list[str] | None = Field(default=None, max_length=10)


class VersionLock(BaseModel):
    version: int | None = Field(default=None, ge=1)  # null unlocks


@router.get("/strategies/{sid}/timeline")
def version_timeline(sid: str) -> list[dict[str, Any]]:
    """Every version with its name, tags, lock state and latest backtest summary."""
    return _guarded(workspace.timeline, sid)


@router.put("/strategies/{sid}/versions/{version}/label")
def label_version(sid: str, version: int, request: VersionLabel) -> dict[str, Any]:
    return _guarded(workspace.label_version, sid, version, request.name, request.tags)


@router.put("/strategies/{sid}/lock")
def lock_version(sid: str, request: VersionLock) -> dict[str, Any]:
    """Lock the live version: saving over it answers 423 until it is unlocked."""
    return _guarded(workspace.set_lock, sid, request.version)


class MergeRequest(BaseModel):
    source: str
    resolution: Literal["ours", "theirs"] | None = None


@router.get("/strategies/{sid}/compare/{other}")
def compare_strategies(sid: str, other: str) -> dict[str, Any]:
    """File diffs and latest run summaries of two strategies, for comparing branches."""
    return _guarded(workspace.compare, sid, other)


@router.post("/strategies/{sid}/merge")
def merge_branch(sid: str, request: MergeRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Merge a branch back into the strategy it was branched from; 409 lists conflicting files."""
    return _guarded(workspace.merge, sid, request.source, request.resolution, _actor(x_studio_actor))


@router.get("/strategies/{sid}/history")
def local_history(sid: str) -> list[dict[str, Any]]:
    """Autosave snapshots from the last 7 days, newest first."""
    _known(store.get, sid)
    return workspace.history(sid)


class CommentBody(BaseModel):
    file: str = Field(default="main.py", max_length=120)
    line: int = Field(default=1, ge=1, le=100_000)
    text: str = Field(min_length=1, max_length=4000)
    author: str = Field(default="you", max_length=60)
    thread_id: str | None = Field(default=None, max_length=16)
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")  # a comment on this chart bar
    symbol: str | None = Field(default=None, max_length=24)  # that bar's symbol


@router.get("/strategies/{sid}/comments")
def list_comments(sid: str) -> list[dict[str, Any]]:
    """Line comment threads, oldest first; a reply shares its thread's file and line."""
    _known(store.get, sid)
    return workspace.comments(sid)


@router.post("/strategies/{sid}/comments")
def add_comment(sid: str, request: CommentBody) -> dict[str, Any]:
    return _guarded(workspace.add_comment, sid, **request.model_dump())


@router.put("/strategies/{sid}/comments/threads/{thread_id}/resolved")
def resolve_comment_thread(sid: str, thread_id: str, resolved: bool = True) -> dict[str, bool]:
    _guarded(workspace.resolve_thread, sid, thread_id, resolved)
    return {"resolved": resolved}


@router.delete("/strategies/{sid}/comments/{comment_id}")
def remove_comment(sid: str, comment_id: str) -> dict[str, bool]:
    _guarded(workspace.delete_comment, sid, comment_id)
    return {"deleted": True}


class SnippetBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    prefix: str = Field(min_length=1, max_length=32)
    body: str = Field(max_length=20_000)
    description: str = Field(default="", max_length=300)
    tags: list[str] = Field(default_factory=list, max_length=8)


@router.get("/snippets")
def list_snippets() -> list[dict[str, Any]]:
    return workspace.snippets()


@router.post("/snippets")
def add_snippet(request: SnippetBody) -> dict[str, Any]:
    return _guarded(workspace.save_snippet, **request.model_dump())


@router.put("/snippets/{snippet_id}")
def update_snippet(snippet_id: str, request: SnippetBody) -> dict[str, Any]:
    return _guarded(workspace.save_snippet, **request.model_dump(), snippet_id=snippet_id)


@router.delete("/snippets/{snippet_id}")
def remove_snippet(snippet_id: str) -> dict[str, bool]:
    _guarded(workspace.delete_snippet, snippet_id)
    return {"deleted": True}


@router.post("/strategies/{sid}/share")
def share_strategy(sid: str, version: int | None = None, job_id: str | None = None) -> dict[str, Any]:
    """A read-only link to one version; anyone with the token can read or fork it. `job_id` pins that run's results to the link."""
    return _guarded(workspace.share, sid, version, job_id)


@router.get("/share/{token}")
def read_shared(token: str) -> dict[str, Any]:
    out = _guarded(workspace.read_share, token)
    try:
        job = job_status(out["job_id"]) if out.get("job_id") else None
    except HTTPException:  # the pinned run was deleted; the code is still shared
        job = None
    return {**out, "run": {k: job[k] for k in ("job_id", "status", "result") if k in job} if job else None}


@router.post("/share/{token}/fork")
def fork_shared(token: str, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    return _guarded(workspace.fork_share, token, _actor(x_studio_actor))


@router.delete("/share/{token}")
def revoke_shared(token: str) -> dict[str, bool]:
    _guarded(workspace.revoke_share, token)
    return {"revoked": True}


class LeaseRequest(BaseModel):
    session: str = Field(min_length=1, max_length=64)
    take_over: bool = False


@router.post("/strategies/{sid}/lease")
def acquire_lease(sid: str, request: LeaseRequest) -> dict[str, Any]:
    """Take or renew the single editing session (60 s; renew while the editor is open). 409 names the holder."""
    return _guarded(workspace.acquire_lease, sid, request.session, request.take_over)


@router.delete("/strategies/{sid}/lease")
def release_lease(sid: str, session: str) -> dict[str, bool]:
    _guarded(workspace.release_lease, sid, session)
    return {"released": True}


class FindReplaceRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    replacement: str | None = Field(default=None, max_length=2000)  # omit to preview matches only
    regex: bool = False
    match_case: bool = False
    whole_word: bool = False
    base_version: int | None = Field(default=None, ge=1)


@router.post("/strategies/{sid}/find-replace")
def find_replace(sid: str, request: FindReplaceRequest, x_studio_actor: str | None = Header(None), x_studio_session: str | None = Header(None)) -> dict[str, Any]:
    """Project-wide matches with line and column; with a replacement it saves one new version."""
    if request.replacement is not None:
        _guarded(workspace.check_writer, sid, x_studio_session)
    try:
        return _guarded(workspace.find_replace, sid, request.query, request.replacement, regex=request.regex, match_case=request.match_case,
                        whole_word=request.whole_word, base_version=request.base_version, actor=_actor(x_studio_actor))
    except store.VersionLocked as exc:
        raise HTTPException(423, str(exc)) from exc


@router.get("/strategies/{sid}/export.zip")
def export_project_zip(sid: str, version: int | None = None) -> Response:
    return Response(_guarded(workspace.export_zip, sid, version), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{sid}.zip"'})


@router.post("/strategies/import-zip")
async def import_project_zip(request: Request, name: str | None = None, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Body is the zip itself (Content-Type application/zip): main.py plus helpers at the top level, 50 files, 200 KB each."""
    return _guarded(workspace.import_zip, await request.body(), name, _actor(x_studio_actor))


@router.put("/strategies/{sid}/draft")
def save_draft(sid: str, request: SpecRequest) -> dict[str, Any]:
    _known(store.get, sid)
    store.save_draft(sid, request.spec or None)
    if request.spec and request.spec.get("code"):
        with contextlib.suppress(ValidationError):  # an invalid draft is still saved above; it just has no snapshot
            workspace.snapshot(sid, request.spec)
    return {"saved": True}


class MetaRequest(BaseModel):
    name: str | None = None
    folder: str | None = None
    tags: list[str] | None = None
    archived: bool | None = None
    pinned: bool | None = None


@router.patch("/strategies/{sid}")
def update_strategy(sid: str, request: MetaRequest) -> dict[str, Any]:
    _known(store.get, sid)
    if request.pinned is not None:
        home_rules.pin(sid, request.pinned)
    out = store.update_meta(sid, **request.model_dump(exclude={"pinned"}))
    return {**out, "pinned": sid in home_rules.prefs_get()["pinned"]}


@router.post("/strategies/{sid}/duplicate")
def duplicate_strategy(sid: str, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    return _known(store.duplicate, sid, _actor(x_studio_actor))


@router.get("/strategies/{sid}/ledger")
def get_ledger(sid: str) -> dict[str, Any]:
    _known(store.get, sid)
    return store.ledger(sid)


@router.get("/runs")
def runs(limit: int = 20) -> dict[str, Any]:
    return {"runs": store.recent_runs(limit)}


@router.get("/actor-log")
def actor_log(strategy_id: str | None = None) -> dict[str, Any]:
    return {"log": store.actor_log(strategy_id)}


def _failed_runs() -> dict[str, float]:
    """Strategy id to the time of its latest failed Studio job."""
    out: dict[str, float] = {}
    for j in list(JOBS._jobs.values()):  # JobStore has no listing; shortcut: reads its in-memory map
        sid = ((j.get("params") or {}).get("payload") or {}).get("strategy_id")
        if sid and j.get("status") == "failed" and str(j.get("type", "")).startswith("studio_v3_"):
            out[sid] = max(out.get(sid, 0), dt.datetime.fromisoformat(j["created_at"]).timestamp())
    return out


@router.get("/home")
def home() -> dict[str, Any]:
    prefs = home_rules.prefs_get()
    cards, fresh = home_rules.pinned_first(store.list_strategies(), prefs["pinned"]), limits.freshness()
    return {"strategies": cards, "prefs": prefs, "attention": home_rules.attention(cards, _failed_runs(), fresh), "recent_runs": store.recent_runs(8), "freshness": fresh, "live": home_rules.live_block(cards)}


def _refuse(fn, *args):
    try:
        return fn(*args)
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(422, {"refused": True, "reason": str(exc)}) from exc


class FiltersRequest(BaseModel):
    filters: list[dict[str, Any]]


@router.get("/home/filters")
def get_filters() -> dict[str, Any]:
    return {"filters": home_rules.filters_get()}


@router.put("/home/filters")
def put_filters(request: FiltersRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    _human_only(x_studio_actor, "Saving filters")
    return {"filters": _refuse(home_rules.filters_put, request.filters)}


@router.get("/build/prefs/{name}")
def get_build_prefs(name: Literal["layouts", "runconfigs", "inspections", "settings", "profiles", "artefacts", "chart", "report", "runs"]) -> dict[str, Any]:
    """Build's saved layouts and run configurations, kept on the server so they follow the user across browsers."""
    return {"value": store.kv_get(f"build:prefs:{name}")}


@router.put("/build/prefs/{name}")
def put_build_prefs(name: Literal["layouts", "runconfigs", "inspections", "settings", "profiles", "artefacts", "chart", "report", "runs"], request: dict[str, Any], x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    _human_only(x_studio_actor, "Saving Build preferences")
    if len(json.dumps(request)) > 200_000:
        raise HTTPException(413, "Preferences are limited to 200 KB")
    store.kv_set(f"build:prefs:{name}", request)
    return {"value": request}


@router.get("/home/prefs")
def get_prefs() -> dict[str, Any]:
    return home_rules.prefs_get()


@router.put("/home/prefs")
def put_prefs(request: dict[str, Any], x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    _human_only(x_studio_actor, "Saving Home preferences")
    return _refuse(home_rules.prefs_put, request)


class CompareRequest(BaseModel):
    ids: list[str]


@router.post("/compare")
def compare(request: CompareRequest) -> dict[str, Any]:
    return _refuse(home_rules.compare, request.ids, RESULTS_DIR)


class SignalsRequest(BaseModel):
    csv: str
    name: str = "Imported signals"


def _save_import(spec: dict, found: dict, save: bool, folder: str, actor: str | None, ok: bool) -> dict[str, Any]:
    found = {**found, "compile": compiler.compile_spec(_spec(spec)) if spec else None}
    found["saved"] = store.create(_spec(spec), _actor(actor), folder) if save and ok and found["compile"]["ok"] else None
    return found


@router.post("/strategies/import/signals")
def import_signals(request: SignalsRequest, save: bool = False, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Validate the CSV against the panel and show findings first; save=true saves a strategy that trades the signals (H-20)."""
    out = imports.signals(request.csv, request.name)
    return _save_import(out["spec"], out, save, "", x_studio_actor, out["ok"])


class BulkRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)


@router.post("/strategies/rerun")
def bulk_rerun(request: BulkRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Queue one backtest per strategy over the same range (H-25). A strategy that cannot start is listed with its reason."""
    jobs, refused = [], []
    for sid in dict.fromkeys(request.ids):
        try:
            jobs.append({"id": sid, **create_job("st01", FeatureRequest(payload={**request.payload, "strategy_id": sid, "spec": None}), x_studio_actor)})
        except HTTPException as exc:
            refused.append({"id": sid, "reason": exc.detail})
    return {"jobs": jobs, "refused": refused}


@router.post("/strategies/export")
def bulk_export(request: BulkRequest) -> Response:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for sid in dict.fromkeys(request.ids):
            s = _known(store.get, sid)
            z.writestr(f"{re.sub(r'[^A-Za-z0-9._-]+', '_', s['name']) or 'strategy'}-{sid}.json", json.dumps({"name": s["name"], "version": s["version"], "spec": s["spec"]}, indent=2))
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="studio-strategies.zip"'})


@router.get("/search")
def search_strategies(q: str = "") -> dict[str, Any]:
    return {"strategies": store.search(q)}


@router.get("/trash")
def trash() -> dict[str, Any]:
    return {"strategies": store.list_trash(), "days": store.TRASH_DAYS}


def _human_only(actor: str | None, what: str) -> str:
    a = _actor(actor)
    if a.startswith("agent"):
        raise HTTPException(403, f"{what} needs a human click")
    return a


@router.post("/strategies/{sid}/trash")
def trash_strategy(sid: str, restore: bool = False, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    _human_only(x_studio_actor, "Moving to trash")
    _known(store.get, sid)
    return store.trash(sid, restore)


@router.delete("/strategies/{sid}")
def delete_strategy(sid: str, confirm: str = "", x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Permanent delete: the typed `confirm` must equal the strategy name (H-10)."""
    actor = _human_only(x_studio_actor, "Deleting")
    _known(store.get, sid)
    try:
        store.hard_delete(sid, confirm, actor)
    except ValueError as exc:
        raise HTTPException(422, {"refused": True, "reason": str(exc)}) from exc
    return {"deleted": sid}


# --- jobs ------------------------------------------------------------------------


def _finish(job_id: str | None, feature_id: str, payload: dict[str, Any], result: dict[str, Any], actor: str) -> dict[str, Any]:
    """Count the trial, log the actor, attach the ledger: the same for UI jobs and agent calls."""
    trial = result.pop("_trial", None)
    many = result.pop("_trials", None)
    meta = result["meta"]
    sid = (meta.get("strategy") or {}).get("id")
    if sid and many:
        store.record_trials(sid, many, actor, "optimise")  # every sweep cell is a try (O-3)
        meta["ledger"] = store.ledger(sid, detail=False)
    elif sid and trial is not None:
        store.record_trial(sid, meta["run_hash"], actor, payload.get("trial_kind") or "backtest", trial["sharpe"], trial["returns"])
        meta["ledger"] = store.ledger(sid, detail=False)
    elif sid:  # a run that is not a new try (Validate) still shows the strategy's ledger
        meta["ledger"] = store.ledger(sid, detail=False)
    else:
        meta["ledger"] = {"raw": 1, "effective": 1.0, "by_actor": {}, "unsaved": True}
    meta["actor"], meta["made_with"] = actor, runs_table.made_with()
    if feature_id in ("st01", "st03") and meta.get("period"):
        m = meta["metrics"]
        days = len(pd.bdate_range(*meta["period"]))
        meta["evidence"] = honest.evidence(sid, m.get("sharpe"), days, meta["ledger"], {"sharpe": m.get("sharpe"), "return": m.get("total_return", meta.get("total_return")), "drawdown": m.get("max_drawdown")})
    if job_id:
        eq = result["charts"].get("equity_curve", [])
        step = max(1, len(eq) // 60)
        fwd = result["charts"].get("forward") or []
        paper_day = fwd[-1]["paper"] / fwd[-2]["paper"] - 1 if len(fwd) > 1 else None
        store.record_run(job_id, sid, (meta.get("strategy") or {}).get("version"), feature_id, meta["run_hash"], meta["result_hash"],
                         {"headline": meta["headline"], "total_return": meta["total_return"], "sharpe": meta["metrics"].get("sharpe"), "trades": meta["metrics"].get("trades"),
                          "spark": [round(r["strategy"], 2) for r in eq[::step]],
                          **({"drift": bool((meta.get("forward") or {}).get("drift")), "paper_day": paper_day} if feature_id == "st05" else {})})
        if feature_id == "st03":
            validations.remember(job_id, meta)
    store.log(actor, feature_id, sid, {"run_hash": meta["run_hash"], "job_id": job_id})
    return result


def _execute(job_id: str, feature_id: str, payload: dict[str, Any], actor: str) -> dict[str, Any]:
    last: dict[str, Any] = {}

    def progress(name: str, pct: float, partial: Any = None) -> None:
        if partial is not None:
            last["partial"] = partial  # kept across the updates in between
        JOBS.update(job_id, progress={"percent": pct, "message": name, **last})

    progress.paused = lambda: job_id in PAUSED  # type: ignore[attr-defined]
    progress.cancelled = lambda: (JOBS.get(job_id) or {}).get("status") == "cancelled"  # type: ignore[attr-defined]
    result = run_feature(feature_id, payload, progress)
    result = _finish(job_id, feature_id, payload, result, actor)
    result["meta"]["run"] = {"id": job_id, "feature_id": feature_id, "payload": payload}
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{job_id}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, allow_nan=False))
    tmp.replace(path)
    return {"result_file": path.name}


@router.post("/feature/{feature_id}/jobs")
def create_job(feature_id: str, request: FeatureRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    try:
        feature = get_feature(feature_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    try:
        parse_payload(request.payload)  # a run that cannot start is refused here, not as a failed job
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    job = JOBS.create(job_type=f"studio_v3_{feature.FEATURE_ID}", params={"feature_id": feature.FEATURE_ID, "payload": request.payload, "data_version": data.data_version()})
    if job["status"] == "queued":
        JOBS.submit(job["job_id"], _execute, job["job_id"], feature.FEATURE_ID, {**request.payload, "_actor": _actor(x_studio_actor)}, _actor(x_studio_actor))
    return {"job_id": job["job_id"], "status": job["status"], "feature_id": feature.FEATURE_ID}


class FindRequest(BaseModel):
    spec: dict[str, Any] = Field(default_factory=dict)
    strategy_id: str | None = None  # its trial ledger counts every rule tried
    settings: dict[str, Any] = Field(default_factory=dict)  # Settings fields: symbols, top_n, start, end, seed ...
    n: int = Field(default=200, ge=10, le=1000)
    families: list[str] | None = None
    keep: Literal["entry", "exit"] | None = None
    min_trades: int = Field(default=20, ge=1, le=10_000)


@router.get("/build/find")
def find_options() -> dict[str, list[str]]:
    return {"families": list(finder.ENTRIES)}


@router.post("/build/find")
def find_rules(request: FindRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Try entry, filter and exit combinations; rank on the first 70% of the period and show the rest as unseen. Stops after 25 seconds with what it has."""
    try:
        out = finder.find(_spec(request.spec), Settings(**request.settings), request.n, families=request.families, keep=request.keep, min_trades=request.min_trades)
    except backtest.Refusal as exc:
        raise HTTPException(422, str(exc)) from exc
    trials = out.pop("_trials")
    if request.strategy_id:
        for trial in trials:
            store.record_trial(request.strategy_id, trial["hash"], _actor(x_studio_actor), "find", trial["sharpe"], trial["returns"])
        out["ledger"] = store.ledger(request.strategy_id, detail=False)
    return backtest._clean(out)


class BuildRunRequest(BaseModel):
    level: Literal["quick", "full"] = "quick"
    spec: dict[str, Any] | None = None
    strategy_id: str | None = None
    version: int | None = Field(default=None, ge=1)
    settings: dict[str, Any] = Field(default_factory=dict)  # the same flat keys as /feature/st01/jobs: symbols, fill, cost_profile, start, end ...


class EstimateRequest(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)  # the same payload as a sweep


def _sweep_spec(p: dict[str, Any]):
    try:
        return parse_payload(p)
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/optimise/levers")
def sweep_levers(request: EstimateRequest) -> list[dict[str, Any]]:
    """What a sweep of this strategy can move besides its own parameters."""
    return [{"key": k, "label": v.label, "group": v.group, "stage": v.stage, "value": v.value, "choices": list(v.choices), **(dict(zip(("min", "max", "step"), v.range, strict=True)) if v.range else {})}
            for k, v in levers.available(_sweep_spec(request.payload)[0]).items()]


@router.post("/optimise/apply")
def sweep_apply(request: EstimateRequest) -> dict[str, Any]:
    """The strategy with one setting written into it, ready to save as a version."""
    return {"spec": _sweep_spec(request.payload)[0].model_dump()}


class SweepManyRequest(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)  # the sweep to repeat
    strategies: list[str] = Field(default_factory=list, max_length=60)
    places: list[dict[str, Any]] = Field(default_factory=list, max_length=20)  # [{name, symbols} or {name, top_n} or {name, start, end}]


@router.post("/optimise/many")
def sweep_many(request: SweepManyRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """The same sweep for every strategy given, or in every place given. Each is a sweep of its own, queued, and can be opened."""
    base = {k: v for k, v in request.payload.items() if k not in ("spec", "from_run")}
    sheet = {**base, "space": None, "link": ""}  # ranges belong to one strategy
    asked = [({**sheet, "strategy_id": sid, "version": None}, store.get(sid)["name"]) for sid in request.strategies] if request.strategies else [({**request.payload, **{k: v for k, v in p.items() if k != "name"}, "place": str(p.get("name") or "")}, str(p.get("name") or "")) for p in request.places]
    if not asked:
        raise HTTPException(422, "Choose strategies or places")
    out = []
    for payload, name in asked:
        try:
            out.append({"name": name, **create_job("st02", FeatureRequest(payload=payload), x_studio_actor)})
        except HTTPException as exc:
            out.append({"name": name, "status": "refused", "reason": str(exc.detail)})
    return {"sweeps": out}


@router.get("/optimise/many")
def sweep_many_status(ids: str) -> list[dict[str, Any]]:
    """What each sweep of a batch found, or how far it is."""
    out = []
    for job_id in ids.split(",")[:80]:
        job = JOBS.get(job_id) if re.fullmatch(r"[A-Za-z0-9_-]+", job_id) else None
        path = RESULTS_DIR / f"{job_id}.json"
        if job and job["status"] in ("queued", "running", "failed", "cancelled") and not path.is_file():
            out.append({"job_id": job_id, "status": job["status"], "progress": (job.get("progress") or {}).get("percent"), "reason": job.get("error")})
            continue
        if not job or not path.is_file():
            out.append({"job_id": job_id, "status": "missing"})
            continue
        m = json.loads(path.read_text())["meta"]
        c = m["choice"]
        pick = next((p for p in c.get("picks", []) if p["key"] == "plateau"), None)
        out.append({"job_id": job_id, "status": "completed", "strategy": m["strategy"], "setting": pick and pick["setting"], "sharpe": pick and pick["sharpe"], "unseen_sharpe": pick and pick["unseen_sharpe"], "expect": (c.get("expect") or {}).get("sharpe"),
                    "pbo": c.get("pbo"), "verdict": (c.get("verdict") or {}).get("text") or c.get("reason"), "state": (c.get("verdict") or {}).get("state"), "grade": m["grades"][0]["grade"] if m.get("grades") else None})
    return out


@router.get("/queue")
def queue() -> list[dict[str, Any]]:
    """Runs under way, then those waiting in the order they will be done."""
    line = {j: i for i, j in enumerate(JOBS.waiting())}
    rows = [j for j in list(JOBS._jobs.values()) if j.get("status") == "running" or j["job_id"] in line and j.get("status") == "queued"]
    out = []
    for j in sorted(rows, key=lambda j: line.get(j["job_id"], -1)):
        params, now = j.get("params") or {}, j.get("progress") or {}
        sid = (params.get("payload") or {}).get("strategy_id")
        try:
            name = store.get(sid)["name"] if sid else "Unsaved strategy"
        except KeyError:
            name = "Deleted strategy"
        if place := (params.get("payload") or {}).get("place"):
            name = f"{name}, {place}"
        out.append({"job_id": j["job_id"], "status": j["status"], "feature_id": params.get("feature_id"), "name": name, "progress": now.get("percent") if j["status"] == "running" else None, "paused": j["job_id"] in PAUSED})
    return out


@router.post("/queue/{job_id}/first")
def queue_first(job_id: str) -> dict[str, Any]:
    if not JOBS.run_first(job_id):
        raise HTTPException(404, "That run is not waiting")
    return {"job_id": job_id}


class GroupRequest(BaseModel):
    strategy_id: str
    settings: list[dict[str, float]] = Field(min_length=2, max_length=30)
    name: str = Field("", max_length=120)


@router.post("/optimise/group")
def sweep_group(request: GroupRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Several settings held together in equal parts (O-96): a strategy with one version for each, and a book over them, ready for Portfolio and paper."""
    actor = _actor(x_studio_actor)
    spec = Strategy(**_known(store.get, request.strategy_id)["spec"])
    name = request.name.strip() or f"{spec.name}, group of {len(request.settings)}"
    try:
        specs = list({w.hash(): w for w in (levers.written(spec, p).model_copy(update={"name": name}) for p in request.settings)}.values())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if len(specs) < 2:
        raise HTTPException(422, "These settings are all the same strategy")
    sid = store.create(specs[0], actor)["id"]
    members = [{"strategy_id": sid, "version": 1, "weight": 1.0}] + [{"strategy_id": sid, "version": store.save_version(sid, w, actor)["version"], "weight": 1.0} for w in specs[1:]]
    return {"strategy_id": sid, "book": book.freeze(members, name, None, actor)}


@router.post("/optimise/try-goal")
def try_goal(request: EstimateRequest) -> dict[str, Any]:
    """What a goal, formula or objective.py gives for the strategy as it is, before a whole sweep is spent on it."""
    spec, settings, *_ = _sweep_spec(request.payload)
    p = request.payload
    try:
        return optimise.try_goal(spec, settings, str(p.get("objective") or "sharpe"), str(p.get("custom") or ""), str(p.get("limits") or ""))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/optimise/estimate")
def estimate_sweep(request: EstimateRequest) -> dict[str, Any]:
    """Settings, time and the luck hurdle of a sweep, measured by running a few of its settings."""
    p = request.payload
    try:
        spec, settings, sid, _ = parse_payload(p)
        tried = store.ledger(sid, detail=False)["effective"] if sid else 0
        return backtest._clean(optimise.estimate(spec, settings, str(p.get("method") or "auto"), int(p.get("max_cells") or 200), p.get("space") if isinstance(p.get("space"), dict) else None, str(p.get("link") or ""), tried, p.get("tests") or [], int(p.get("copies") or 20), str(p.get("objective") or "sharpe")))
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/build/run")
def build_run(request: BuildRunRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Quick run: the top 50 names by liquidity over the last 5 years, never entered in the trial ledger.
    Full run: a saved version over the whole period, recorded in the ledger. Poll GET /build/run/{job_id}; cancel with DELETE /jobs/{job_id}."""
    payload = dict(request.settings)
    if request.level == "full":
        if not request.strategy_id:
            raise HTTPException(422, "A full run needs a saved strategy. Save a version, then pass strategy_id.")
        payload.update(strategy_id=request.strategy_id, **({"version": request.version} if request.version else {}))
        label = request.strategy_id
    else:
        spec = request.spec
        if spec is None and request.strategy_id:
            spec = _known(store.get, request.strategy_id, request.version)["spec"]
        if spec is None:
            raise HTTPException(422, "A quick run needs a spec or a strategy_id.")
        label = request.strategy_id or f"draft:{spec.get('name', '')}"
        if not payload.get("symbols"):
            payload.setdefault("top_n", 50)
        if not payload.get("start"):
            panel = data.panel(["SPY"], None, None)
            if len(panel.dates):
                payload["start"] = str((panel.dates[-1] - pd.DateOffset(years=5)).date())
        payload["spec"] = spec
    job = create_job("st01", FeatureRequest(payload=payload), x_studio_actor)
    key = f"lastrun:{request.level}:{label}"
    previous = store.kv_get(key)
    store.kv_set(key, job["job_id"])
    store.kv_set(f"previous:{job['job_id']}", previous)
    return {**job, "level": request.level, "previous_job_id": previous, "budget_seconds": pycode.TIMEOUT_S}


def _run_summary(job_id: str | None) -> dict[str, Any] | None:
    path = RESULTS_DIR / f"{job_id}.json" if job_id else None
    if path is None or not path.is_file():
        return None
    meta = json.loads(path.read_text())["meta"]
    return {"total_return": meta.get("total_return"), "sharpe": (meta.get("metrics") or {}).get("sharpe"), "trades": (meta.get("metrics") or {}).get("trades")}


@router.get("/build/run/{job_id}")
def build_run_status(job_id: str) -> dict[str, Any]:
    """Job status with progress ({percent, message, partial: {symbols, bars, elapsed_seconds, budget_seconds}}) and, when done, the change since the previous run of the same level."""
    out = job_status(job_id)
    if out["status"] == "completed":
        current, previous = _run_summary(job_id), _run_summary(store.kv_get(f"previous:{job_id}"))
        out["delta"] = None if previous is None or current is None else {
            "previous_job_id": store.kv_get(f"previous:{job_id}"),
            **{k: (None if current[k] is None or previous[k] is None else current[k] - previous[k]) for k in ("total_return", "sharpe", "trades")}}
    return out


@router.get("/jobs/{job_id}")
def job_status(job_id: str, summary: bool = False) -> dict[str, Any]:
    """The job and its result. `summary` gives only the statistics and a thinned curve, for tables of many runs."""
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    out = {k: job[k] for k in ("job_id", "status", "progress", "error")}
    if job["status"] == "completed" and job.get("result"):
        path = RESULTS_DIR / job["result"]["result_file"]
        if not path.is_file():
            raise HTTPException(503, "Completed job result is missing from storage")
        if summary:
            stored = analyse.load(path)
            curve, m = stored["charts"].get("equity_curve", []), stored["meta"]
            out["summary"] = {"metrics": m.get("metrics", {}), "total_return": m.get("total_return"), "period": m.get("period"),
                              "curve": [{"date": r["date"], "value": r["strategy"]} for r in curve[:: max(1, len(curve) // 300)]]}
        else:
            out["result"] = json.loads(path.read_text())
    return out


def _stored(job_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id) or not (path := RESULTS_DIR / f"{job_id}.json").is_file():
        raise HTTPException(404, "Unknown run")
    return analyse.load(path)


def _asked(answer, *args) -> Any:
    try:
        return backtest._clean(answer(*args))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/jobs/{job_id}/stats")
def run_stats(job_id: str, start: str | None = None, end: str | None = None, side: Literal["all", "long", "short"] = "all") -> dict[str, Any]:
    """Every statistic of a finished run between two dates, for all trades or one side."""
    return _asked(analyse.slice_stats, _stored(job_id), start, end, side)


class WhatIfRequest(BaseModel):
    stop: float | None = Field(default=None, gt=0, lt=1)
    target: float | None = Field(default=None, gt=0, le=10)
    max_bars: int | None = Field(default=None, ge=1)


@router.post("/jobs/{job_id}/what-if")
def run_what_if(job_id: str, request: WhatIfRequest) -> dict[str, Any]:
    """The run's trades with a tighter stop, target or time limit. Approximate: sizes and later entries stay as they were."""
    return _asked(analyse.what_if, _stored(job_id), request.stop, request.target, request.max_bars)


@router.get("/jobs/{job_id}/monte-carlo")
def run_monte_carlo(job_id: str, method: Literal["shuffle", "resample", "blocks", "skip"] = "shuffle", runs: int = Query(1000, ge=100, le=5000)) -> dict[str, Any]:
    return _asked(analyse.monte_carlo, _stored(job_id), method, runs)


@router.get("/jobs/{job_id}/drivers")
def run_drivers(job_id: str) -> dict[str, Any]:
    """How much of the return known factors and sectors explain."""
    return _asked(analyse.drivers, _stored(job_id))


@router.get("/jobs/{job_id}/trades.parquet")
def run_trades_file(job_id: str) -> Response:
    return Response(analyse.parquet(_stored(job_id)), media_type="application/vnd.apache.parquet", headers={"Content-Disposition": f'attachment; filename="trades-{job_id[:8]}.parquet"'})


@router.get("/jobs/{job_id}/trades/{number}")
def run_trade(job_id: str, number: int) -> dict[str, Any]:
    """One trade: the bars around it and what its rules read on the signal day."""
    return _asked(analyse.trade, _stored(job_id), number)


@router.post("/jobs/{job_id}/reproduce")
def reproduce(job_id: str) -> dict[str, Any]:
    """Certificate: re-run a stored job from its own payload on the server and compare hashes (V-3, X-4). Nothing from the browser is trusted."""
    path = RESULTS_DIR / f"{job_id}.json"
    if not path.is_file():
        raise HTTPException(404, "Unknown run")
    stored = json.loads(path.read_text())
    run = stored["meta"].get("run") or {}
    payload = {k: v for k, v in (run.get("payload") or {}).items() if k not in ("show_holdout", "_actor")}
    fresh = run_feature(run["feature_id"], payload)
    fresh.pop("_trial", None)
    fresh.pop("_trials", None)
    a, b, now = stored["meta"], fresh["meta"], runs_table.made_with()
    moved = [{"what": k, "then": v, "now": now[k]} for k, v in {**{x: a[y] for x, y in (("engine", "engine_version"), ("data", "data_version")) if a.get(y)}, **(a.get("made_with") or {})}.items() if now.get(k) not in (None, v)]
    return {"job_id": job_id, "feature_id": run["feature_id"], "run_hash": a["run_hash"], "result_hash": a["result_hash"], "reproduced_hash": b["result_hash"],
            "match": a["result_hash"] == b["result_hash"], "moved": moved, "data_version": data.data_version(), "at": time.time(),
            "grade": (b.get("grade") or {}).get("grade"), "headline": b.get("headline")}


@router.post("/jobs/{job_id}/resume")
def resume_job(job_id: str) -> dict[str, Any]:
    PAUSED.discard(job_id)
    return {"job_id": job_id, "paused": False}


@router.post("/jobs/{job_id}/pause")
def pause_job(job_id: str) -> dict[str, Any]:
    """A running sweep waits after the settings it has started, and goes on when told to."""
    job = JOBS.get(job_id)
    if not job or job["status"] not in ("queued", "running"):
        raise HTTPException(404, "That run is not in progress")
    PAUSED.add(job_id)
    return {"job_id": job_id, "paused": True}


@router.post("/jobs/{job_id}/cancel")
@router.delete("/jobs/{job_id}")
def cancel_job(job_id: str) -> dict[str, Any]:
    job = JOBS.cancel(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    return {"job_id": job_id, "status": job["status"]}


# --- agent API: REST and MCP over the same functions (PAGES §10.5) --------------


def _agent_backtest(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """Synchronous backtest: typed spec, plain-text verdict, limits and trial ledger in the response."""
    result = _finish(None, "st01", payload, run_feature("st01", payload), actor)
    m = result["meta"]
    return {"headline": m["headline"], "verdict": "not validated", "metrics": m["metrics"], "my_limits": result["tables"]["my_limits"], "cost_ladder": result["charts"]["cost_ladder"],
            "limits": result["tables"]["limits"], "ledger": m["ledger"], "run_hash": m["run_hash"], "result_hash": m["result_hash"], "few_trades": m["few_trades"], "costs_off": m["costs_off"],
            "holdout_from": m["holdout_from"], "spec": m["spec"], "settings": m["settings"], "trades": len(result["tables"]["trades"])}


def _refusal(exc: Exception) -> HTTPException:
    if isinstance(exc, backtest.Refusal):
        return HTTPException(422, {"refused": True, "reason": exc.reason, "causes": exc.causes})
    return HTTPException(404 if isinstance(exc, KeyError) else 422, str(exc))


@router.post("/backtest")
async def agent_backtest(request: FeatureRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    try:
        return await asyncio.to_thread(_agent_backtest, request.payload, _actor(x_studio_actor or "agent"))
    except (backtest.Refusal, KeyError, ValueError, TypeError) as exc:
        raise _refusal(exc) from exc


def _tool_compile(args: dict, actor: str) -> dict:
    return compiler.compile_spec(Strategy(**args["spec"]))


def _tool_ledger(args: dict, actor: str) -> dict:
    return store.ledger(args["strategy_id"])


def _tool_optimise(args: dict, actor: str) -> dict:
    payload = dict(args.get("payload", args))
    payload["max_cells"] = min(int(payload.get("max_cells") or 200), 1_000)  # every setting is a try on the person's ledger
    payload["budget_s"] = min(float(payload.get("budget_s") or 120), 120)
    result = _finish(None, "st02", payload, run_feature("st02", payload), actor)
    m = result["meta"]
    choice, other = m["choice"], m["pasts"] or {}
    return {"is_tuning_worth_it": (choice.get("verdict") or {}).get("text") or choice.get("reason"), "sharpe_to_expect": choice.get("expect"), "chance_overfit": choice.get("pbo"), "ways_to_pick": choice.get("picks"),
            "other_pasts": {"tests": other.get("tests"), "best_rows": (other.get("rows") or [])[:5], "luck": other.get("luck")} if other else None, "doubts": result["tables"]["warnings"], "headline": m["headline"], "plateau": m["plateau"], "top_sets": result["tables"]["top_sets"], "importance": result["tables"]["importance"], "ledger": m["ledger"],
            "note": "every cell was counted as a trial; pick the plateau centre, not the best cell"}


def _tool_validate(args: dict, actor: str) -> dict:
    payload = {k: v for k, v in args.get("payload", args).items() if k != "show_holdout"}  # agents open the hold-out only through open_holdout
    result = _finish(None, "st03", {**payload, "_actor": actor}, run_feature("st03", {**payload, "_actor": actor}), actor)
    m = result["meta"]
    return {"grade": m["grade"], "tiles": m["tiles"], "luck": m["luck"], "next_test": m["next_test"], "what_would_change": m["what_would_change"], "ledger": m["ledger"],
            "run_hash": m["run_hash"], "result_hash": m["result_hash"]}


def _tool_open_holdout(args: dict, actor: str) -> dict:
    spec, settings, sid, version = parse_payload(args.get("payload", args))
    return honest.ask(spec, settings, sid, version, actor, str(args.get("metric") or "expected"), float(args.get("at") or 0))


TOOLS: dict[str, tuple[str, dict, Any]] = {
    "list_templates": ("Twenty starter strategies as full specs.", {}, lambda a, actor: {"templates": templates.list_templates()}),
    "compile": ("Compile a strategy spec: findings with line, token and message; look-ahead is refused.", {"spec": {"type": "object"}}, _tool_compile),
    "backtest": ("Backtest a saved strategy or a spec on the development period. Returns metrics, limits and the trial ledger; every call counts as a trial.",
                 {"payload": {"type": "object", "description": "strategy_id or spec, plus run settings (symbols, top_n, start, end, costs)"}}, lambda a, actor: _agent_backtest(a.get("payload", a), actor)),
    "get_ledger": ("Raw and effective trial counts for a strategy, by actor.", {"strategy_id": {"type": "string"}}, _tool_ledger),
    "optimise": ("Sweep a saved strategy's parameter ranges (method: auto). Returns whether tuning paid, the plateau and what to expect, not just the best cell; every cell counts as a trial. Up to 1,000 settings and two minutes.",
                 {"payload": {"type": "object", "description": "strategy_id, method, objective, max_cells, plus run settings"}}, _tool_optimise),
    "validate": ("Run the validation suite (walk-forward, robustness, luck, overfitting) and return the server-side grade with its reason.",
                 {"payload": {"type": "object", "description": "strategy_id, profile (quick|full), plus run settings"}}, _tool_validate),
    "get_verdict": ("Same as validate; returns only the grade, reason and what would change it.", {"payload": {"type": "object"}},
                    lambda a, actor: {k: v for k, v in _tool_validate(a, actor).items() if k in ("grade", "next_test", "what_would_change")}),
    "open_holdout": ("Ask the sealed hold-out one yes or no question about a saved strategy: `expected` (did it stay in the range the test expected) or a sharpe, return or drawdown `at` a limit. No number is ever returned. Three questions for agents per strategy.",
                     {"payload": {"type": "object"}, "metric": {"type": "string"}, "at": {"type": "number"}}, _tool_open_holdout),
    "get_data_audit": ("What data is held: range, tickers, adjustment, freshness.", {}, lambda a, actor: {"freshness": limits.freshness(), **limits.audit()}),
}


@router.post("/mcp")
async def mcp(request: Request, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Model Context Protocol over stateless HTTP (JSON-RPC 2.0): initialize, tools/list, tools/call."""
    body = await request.json()
    rid, method, params = body.get("id"), body.get("method"), body.get("params") or {}
    actor = _actor(x_studio_actor or "agent:mcp")
    actor = actor if actor.startswith("agent") else f"agent:{actor}"

    def ok(result):
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    if method == "initialize":
        return ok({"protocolVersion": "2025-03-26", "capabilities": {"tools": {}}, "serverInfo": {"name": "studio-v3", "version": "1"}})
    if method == "tools/list":
        return ok({"tools": [{"name": k, "description": d, "inputSchema": {"type": "object", "properties": schema}} for k, (d, schema, _) in TOOLS.items()]})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in TOOLS:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": f"Unknown tool {name}"}}
        try:
            out = await asyncio.to_thread(TOOLS[name][2], args, actor)
            if name not in ("backtest", "optimise", "validate", "get_verdict", "open_holdout"):
                store.log(actor, name, args.get("strategy_id"))
            return ok({"content": [{"type": "text", "text": json.dumps(out, default=str)}], "structuredContent": out, "isError": False})
        except backtest.Refusal as exc:
            return ok({"content": [{"type": "text", "text": str(exc)}], "structuredContent": {"refused": True, "reason": exc.reason, "causes": exc.causes}, "isError": True})
        except (KeyError, ValueError, TypeError, ValidationError) as exc:
            return ok({"content": [{"type": "text", "text": str(exc)}], "isError": True})
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown method {method}"}}


# --- Library (page 9) ---------------------------------------------------------------


class LibraryItem(BaseModel):
    type: lib.ItemType
    name: str = Field(min_length=1, max_length=120)
    body: dict[str, Any]


class LibraryVersion(BaseModel):
    body: dict[str, Any]
    name: str | None = Field(None, max_length=120)


class CostCompare(BaseModel):
    payload: dict[str, Any]  # a st01 payload: strategy_id and version (or spec), symbols, period
    a: dict[str, Any] = Field(examples=[{"item_id": "cost-us-retail", "version": 1}])
    b: dict[str, Any]


class UniversePreview(BaseModel):
    item_id: str | None = None
    version: int | None = None
    body: dict[str, Any] | None = None
    start: str | None = None
    end: str | None = None


class BenchmarkRequest(BaseModel):
    weights: dict[str, float] | None = None
    item_id: str | None = None
    start: str | None = None
    end: str | None = None


class RegimeRequest(BaseModel):
    item_id: str | None = None
    body: dict[str, Any] | None = None
    start: str | None = None
    end: str | None = None


class MetricRequest(BaseModel):
    item_id: str | None = None
    formula: str | None = None
    metrics: dict[str, Any] | None = None  # a finished run's metrics dict
    payload: dict[str, Any] | None = None  # or a st01 payload to run now


def _lib(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0])) from exc
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc


def _lib_body(item_id: str | None, body: dict | None, kind: str, version: int | None = None) -> dict:
    if body is not None:
        return lib._validate(kind, body)
    if not item_id:
        raise ValueError("Give item_id or body")
    it = lib.get(item_id, version)
    if it["type"] != kind:
        raise ValueError(f"{item_id} is a {it['type']}, not a {kind}")
    return it["body"]


@router.get("/library")
def library_list(type: str | None = None, include_archived: bool = False) -> dict[str, Any]:
    return {"items": lib.list_items(type, include_archived)}


@router.post("/library")
def library_create(req: LibraryItem) -> dict[str, Any]:
    return _lib(lib.create, req.type, req.name, req.body)


@router.get("/library/data/audit")
def library_data_audit() -> dict[str, Any]:
    return {"freshness": limits.freshness(), **limits.audit()}


@router.get("/library/data/catalog")
def library_catalog(offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=1000), q: str = "") -> dict[str, Any]:
    return lib.catalog(offset, limit, q)


@router.post("/library/cost-compare")
def library_cost_compare(req: CostCompare) -> dict[str, Any]:
    def run():
        spec, settings, _, _ = parse_payload(req.payload)
        return lib.compare_costs(spec, settings, req.a, req.b)

    try:
        return _lib(run)
    except backtest.Refusal as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/library/universe/preview")
def library_universe_preview(req: UniversePreview) -> dict[str, Any]:
    return _lib(lambda: lib.universe_preview(lib.UniverseBody(**_lib_body(req.item_id, req.body, "universe", req.version)), req.start, req.end))


@router.post("/library/benchmark/series")
def library_benchmark(req: BenchmarkRequest) -> dict[str, Any]:
    return _lib(lambda: lib.benchmark_series(req.weights or _lib_body(req.item_id, None, "benchmark")["weights"], req.start, req.end))


@router.post("/library/regime/evaluate")
def library_regime(req: RegimeRequest) -> dict[str, Any]:
    return _lib(lambda: lib.regime_spans(lib.RegimeBody(**_lib_body(req.item_id, req.body, "regime")), req.start, req.end))


@router.post("/library/metric/evaluate")
def library_metric(req: MetricRequest) -> dict[str, Any]:
    def run():
        expr = req.formula or _lib_body(req.item_id, None, "metric")["formula"]
        lib.MetricBody(formula=expr)
        metrics = req.metrics
        if metrics is None:
            if req.payload is None:
                raise ValueError("Give metrics or payload")
            spec, settings, _, _ = parse_payload(req.payload)
            metrics = backtest.run_backtest(spec, settings)["meta"]["metrics"]
        return {"formula": expr, "value": lib.eval_metric(expr, metrics)}

    try:
        return _lib(run)
    except backtest.Refusal as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/library/profile/import")
def library_profile_import(doc: dict[str, Any]) -> dict[str, Any]:
    return _lib(lib.import_profile, doc)


@router.get("/library/{item_id}/export")
def library_profile_export(item_id: str, version: int | None = None) -> dict[str, Any]:
    return _lib(lib.export_profile, item_id, version)


@router.get("/library/{item_id}")
def library_get(item_id: str, version: int | None = None) -> dict[str, Any]:
    return _lib(lib.get, item_id, version)


@router.post("/library/{item_id}/versions")
def library_version(item_id: str, req: LibraryVersion) -> dict[str, Any]:
    return _lib(lib.add_version, item_id, req.body, req.name)


@router.delete("/library/{item_id}")
def library_archive(item_id: str) -> dict[str, Any]:
    return _lib(lib.archive, item_id)


# Data browser
@router.get("/data/symbols")
def data_symbols(q: str = "", flagged: bool = False, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), own: bool = False) -> dict[str, Any]:
    """`own` puts the reader's saved portfolios first, as symbols, then factors and readings of Volatility."""
    from app.services.factor_lab.core import symbols as factor_symbols
    from app.services.studio_v3.core import data_browser
    from app.services.vol_lab.core import symbols as readings

    out = data_browser.listing(q, flagged, offset, limit)
    if own and not offset:
        w = q.strip().upper()
        out["symbols"] = [{"symbol": s, "name": name} for s, (name, _) in data.own_symbols().items() if w in s or w in name.upper()] + factor_symbols.matching(q) + readings.matching(q) + out["symbols"]
    return out


@router.get("/data/symbols/{symbol}")
def data_symbol(symbol: str) -> dict[str, Any]:
    from app.services.studio_v3.core import data_browser

    out = data_browser.detail(symbol)
    if out is None:
        raise HTTPException(404, f"No data for {symbol}")
    return out



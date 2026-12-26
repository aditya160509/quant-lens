import logging
import logging.handlers
import os
import threading
from os.path import commonpath
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.routing import BaseRoute, Match

# Load environment variables from project root .env
env_path = Path(__file__).parent.parent / '.env'
if env_path.exists():
    load_dotenv(env_path)
else:
    load_dotenv()  # Fallback to default search

from app.api import (
    charts,
    factor_lab,
    ml_v2,
    portfolio_v2,
    research_v2,
    research_v2_projects,
    research_v2_reports,
    research_v2_signals,
    screener_v2,
    studio_agents,
    studio_asks,
    studio_flows,
    studio_outputs,
    studio_runs,
    studio_sweeps,
    studio_tools,
    studio_v3,
    studio_validate,
    vol_lab,
)
from app.middleware.security import SecurityMiddleware
from app.services.studio_v3.core import engine as studio_engine

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.handlers.RotatingFileHandler("backend.log", maxBytes=5_000_000, backupCount=1),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Quant360 API",
    description="Backend for Quant360 Terminal",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json"
)

# Configure CORS - Use specific origins in production
ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:3001",
]

# In production, set CORS_ALLOW_ALL=false
if os.environ.get("CORS_ALLOW_ALL", "true").lower() == "true":
    ALLOWED_ORIGINS = ["*"]

app.add_middleware(SecurityMiddleware)
# About eight times smaller on the wire. Event streams pass through as they are.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=4)

# Added last so it wraps the others: a refusal from the rate limiter still carries CORS headers and the page can read it.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials="*" not in ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=[
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "Retry-After",
        "X-Request-ID",
    ],
)


def _only_under(router: BaseRoute, prefix: str) -> None:
    look = router.matches
    router.matches = lambda scope: look(scope) if scope["path"].startswith(prefix) else (Match.NONE, {})


for module in (research_v2, research_v2_reports, research_v2_signals, research_v2_projects, screener_v2, studio_v3, studio_sweeps, studio_validate, studio_outputs, studio_asks, studio_flows, studio_runs, studio_agents, studio_tools, ml_v2, portfolio_v2, factor_lab, vol_lab, charts):
    app.include_router(module.router, prefix="/api", tags=[module.__name__.rpartition(".")[2]])
    # Every address of a router begins the same way: one look at that, and only its own addresses are gone through.
    _only_under(app.router.routes[-1], f"/api{commonpath([route.path for route in module.router.routes])}")
app.router.on_startup.append(lambda: threading.Thread(target=studio_engine.warm, daemon=True).start())


@app.get("/")
def read_root():
    return {"status": "ok", "message": "Quant360 Backend is running"}

@app.get("/api/health")
def health_check():
    return {"status": "healthy"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

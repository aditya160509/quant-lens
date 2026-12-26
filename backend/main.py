import logging
import os
import threading
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
    studio_v3,
    studio_validate,
    vol_lab,
)
from app.services.studio_v3.core import engine as studio_engine

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("backend.log"),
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

# Security Middleware (OWASP Top 10 Compliant)
# Rate limiting, input validation, security headers, audit logging
try:
    from app.middleware.security import SecurityMiddleware
    app.add_middleware(SecurityMiddleware)
    logger.info("Security middleware enabled: Rate limiting, security headers, audit logging")
except ImportError as e:
    logger.warning(f"Security middleware not loaded: {e}")

# Compress the large JSON results of the ML and Research labs (often 0.5-2 MB, ~8x smaller gzipped).
# Scoped by path so streaming endpoints elsewhere are never buffered.
from starlette.middleware.gzip import GZipMiddleware


class _LabGZip(GZipMiddleware):
    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith(("/api/ml/v2", "/api/labs/research")):
            await super().__call__(scope, receive, send)
        else:
            await self.app(scope, receive, send)

app.add_middleware(_LabGZip, minimum_size=1024)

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


for module in (research_v2, research_v2_reports, research_v2_signals, research_v2_projects, screener_v2, studio_v3, studio_sweeps, studio_validate, studio_outputs, studio_asks, studio_flows, studio_runs, studio_agents, ml_v2, portfolio_v2, factor_lab, vol_lab, charts):
    app.include_router(module.router, prefix="/api", tags=[module.__name__.rpartition(".")[2]])
app.router.on_startup.append(lambda: threading.Thread(target=studio_engine.warm, daemon=True).start())


@app.get("/")
def read_root():
    return {"status": "ok", "message": "Quant360 Backend is running"}

@app.get("/api/health")
def health_check():
    return {"status": "healthy"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

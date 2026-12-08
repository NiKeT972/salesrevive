"""SalesRevive FastAPI application.

Start locally with run.bat / run.sh, or:  cd backend && python -m uvicorn app.main:app --reload
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import REPO_ROOT, get_settings
from .db.seed import ensure_seeded
from .routes import data, recovery

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("salesrevive")
DASHBOARD = REPO_ROOT / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_seeded()  # fresh installs and restarted demo servers always have data
    log.info("SalesRevive %s ready (mode=%s, llm=%s)", __version__, settings.app_mode,
             "groq" if settings.llm_enabled else "templates")
    yield


app = FastAPI(title="SalesRevive API", version=__version__, lifespan=lifespan,
              description="Multi-agent dealer sales recovery for a fictional manufacturer. All data is synthetic.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_methods=["*"], allow_headers=["*"])
app.include_router(data.router)
app.include_router(recovery.router)


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/api/config", tags=["meta"])
def config() -> dict:
    return settings.public()


app.mount("/dashboard-assets", StaticFiles(directory=DASHBOARD), name="dashboard-assets")


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(DASHBOARD / "index.html")

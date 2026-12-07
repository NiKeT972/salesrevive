"""SalesRevive FastAPI application.

Start locally with run.bat / run.sh, or:  cd backend && python -m uvicorn app.main:app --reload
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import REPO_ROOT, get_settings
from .db.seed import ensure_seeded
from .routes import data, recovery

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("salesrevive")
UI_DIST = REPO_ROOT / "frontend" / "dist"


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


if (UI_DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=UI_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        target = UI_DIST / full_path
        return FileResponse(target if full_path and target.is_file() else UI_DIST / "index.html")
else:
    @app.get("/", include_in_schema=False)
    def placeholder() -> HTMLResponse:
        return HTMLResponse(PLACEHOLDER)


PLACEHOLDER = """<!doctype html><html><head><meta charset="utf-8"><title>SalesRevive</title>
<style>body{font-family:system-ui,Segoe UI,sans-serif;background:#0b1f3a;color:#fff;margin:0;
display:flex;min-height:100vh;align-items:center;justify-content:center}
.card{background:#fff;color:#0b1f3a;padding:32px 40px;border-radius:12px;max-width:560px}
a{color:#1d4ed8}code{background:#eef2f7;padding:2px 6px;border-radius:4px}</style></head>
<body><div class="card"><h1>SalesRevive backend is running</h1>
<p>Use the interactive API to review declining dealers, approve drafts and follow recovery cases.</p>
<ul><li><a href="/docs">Dealer recovery and interactive API docs</a></li><li><a href="/api/summary">Data summary</a></li>
<li><a href="/api/dealers?limit=10">First 10 dealers</a></li><li><a href="/api/config">Current mode</a></li></ul>
<p><small>All data is synthetic. Aqualine Industries is a fictional company.</small></p></div></body></html>"""

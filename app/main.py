"""FastAPI app. Run: uvicorn app.main:app --reload, then open http://localhost:8000.

Routes here open coverage.db only. Only the Groups and Import routes (later) may use core.identity (brief 2a).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from core.config import Config, load_config
from core.freshness import read_freshness

APP_DIR = Path(__file__).resolve().parent


def nice_date(day: date) -> str:
    """5 Dec 2026"""
    return f"{day.day} {day:%b %Y}"


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or load_config()
    app = FastAPI(title="Map Coverage", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
    templates = Jinja2Templates(directory=APP_DIR / "templates")
    templates.env.filters["nice_date"] = nice_date

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        freshness = read_freshness(cfg.active_db, cfg.freshness_limit_days)
        return templates.TemplateResponse(
            request,
            "home.html",
            {"freshness": freshness, "demo": cfg.is_demo, "limit_days": cfg.freshness_limit_days},
        )

    @app.get("/health")
    def health():
        return {"ok": True, "mode": cfg.app_mode}

    return app


app = create_app()

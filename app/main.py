"""FastAPI app. Run: uvicorn app.main:app --reload, then open http://127.0.0.1:8000.

Routes here open coverage.db only. Only the Groups and Import routes (later) may use core.identity (brief 2a).
The Vault routes go through core.vault, which copies both databases as sealed bytes and never reads a name.
The passphrase is taken from the form, used, and dropped: never logged, stored or sent back to the page.
"""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from core.config import Config, load_config
from core.freshness import read_freshness
from core.inspector import inspect_paths
from core.vault import CONFLICT, Vault, VaultError
from core.vault_git import publish_vault

APP_DIR = Path(__file__).resolve().parent
VAULT_ACCOUNT = "Map Coverage vault"  # the Bitwarden item's username, so the extension can match the form


def nice_date(day: date) -> str:
    """5 Dec 2026"""
    return f"{day.day} {day:%b %Y}"


def nice_time(moment: datetime) -> str:
    """7 Dec 2026 19:40, in this laptop's time zone"""
    local = moment.astimezone()
    return f"{local.day} {local:%b %Y %H:%M}"


KINDS = {".xlsx": "spreadsheet", ".xlsm": "spreadsheet", ".html": "web page", ".htm": "web page"}


def open_folder(path: Path) -> None:
    """Open a folder in Explorer (this laptop only; the app listens on 127.0.0.1)."""
    os.startfile(path)  # noqa: S606 - Windows only, a fixed folder from config


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or load_config()
    app = FastAPI(title="Map Coverage", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
    templates = Jinja2Templates(directory=APP_DIR / "templates")
    templates.env.filters["nice_date"] = nice_date
    templates.env.filters["nice_time"] = nice_time
    vault = None if cfg.is_demo else Vault.from_config(cfg)

    def inbox_files() -> list[dict]:
        if not cfg.inbox_dir.is_dir():
            return []
        return [
            {"name": f.name, "kb": max(1, f.stat().st_size // 1024), "kind": KINDS.get(f.suffix.lower(), "other")}
            for f in sorted(cfg.inbox_dir.iterdir())
            if f.is_file()
        ]

    def sidebar_freshness():
        return read_freshness(cfg.active_db, cfg.freshness_limit_days)

    def vault_status():
        try:
            return vault.status() if vault else None
        except VaultError:
            return None

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        freshness = read_freshness(cfg.active_db, cfg.freshness_limit_days)
        return templates.TemplateResponse(
            request,
            "home.html",
            {
                "section": "home",
                "freshness": freshness,
                "demo": cfg.is_demo,
                "limit_days": cfg.freshness_limit_days,
                "vault": vault_status(),
                "inbox_count": 0 if cfg.is_demo else len(inbox_files()),
            },
        )

    def vault_page(request: Request, *, message: str | None = None, error: str | None = None):
        status = vault_status()
        if vault is not None and status is None:
            error = error or "The vault file or this laptop's data could not be read."
        return templates.TemplateResponse(
            request,
            "vault.html",
            {
                "section": "vault",
                "freshness": sidebar_freshness(),
                "demo": cfg.is_demo,
                "vault": status,
                "message": message,
                "error": error,
                "vault_account": VAULT_ACCOUNT,
            },
            status_code=400 if error else 200,
        )

    @app.get("/vault", response_class=HTMLResponse)
    def vault_get(request: Request):
        return vault_page(request)

    @app.post("/vault/save", response_class=HTMLResponse)
    def vault_save(
        request: Request,
        passphrase: str = Form(""),
        passphrase_again: str = Form(""),
        replace_anyway: bool = Form(False),
    ):
        if vault is None:
            return vault_page(request, error="Demo mode does not use the vault.")
        status = vault.status()
        if not status.vault_exists and passphrase != passphrase_again:
            return vault_page(request, error="The two passphrases differ. Nothing was saved.")
        try:
            header = vault.save(passphrase, force=replace_anyway and status.state == CONFLICT)
        except VaultError as exc:
            return vault_page(request, error=f"Not saved: {exc}")
        return vault_page(request, message=publish_vault(vault.vault_file, header.saved_at).message)

    @app.post("/vault/open", response_class=HTMLResponse)
    def vault_open(request: Request, passphrase: str = Form(""), replace_anyway: bool = Form(False)):
        if vault is None:
            return vault_page(request, error="Demo mode does not use the vault.")
        try:
            vault.open(passphrase, force=replace_anyway and vault.status().state == CONFLICT)
        except VaultError as exc:
            return vault_page(request, error=f"Not opened: {exc}")
        return vault_page(request, message="Opened. This laptop now has the vault's data.")

    def import_page(request: Request, *, check: str | None = None, error: str | None = None):
        return templates.TemplateResponse(
            request,
            "import.html",
            {
                "section": "import",
                "freshness": sidebar_freshness(),
                "demo": cfg.is_demo,
                "inbox": cfg.inbox_dir,
                "files": [] if cfg.is_demo else inbox_files(),
                "check": check,
                "error": error,
            },
        )

    @app.get("/import", response_class=HTMLResponse)
    def import_get(request: Request):
        return import_page(request)

    @app.post("/import/open-folder")
    def import_open_folder():
        if not cfg.is_demo:
            cfg.inbox_dir.mkdir(parents=True, exist_ok=True)
            open_folder(cfg.inbox_dir)
        return RedirectResponse("/import", status_code=303)

    @app.post("/import/check", response_class=HTMLResponse)
    def import_check(request: Request):
        if cfg.is_demo:
            return import_page(request, error="Demo mode does not read the inbox.")
        if not inbox_files():
            return import_page(request, error="The inbox is empty. Open the folder and save the exports there.")
        return import_page(request, check=inspect_paths([cfg.inbox_dir]))

    @app.get("/health")
    def health():
        return {"ok": True, "mode": cfg.app_mode}

    return app


app = create_app()

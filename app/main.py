"""FastAPI app. Run: uvicorn app.main:app --reload, then open http://127.0.0.1:8000.

Routes here open coverage.db only and never import core.identity (brief 2a). Names to match on the Import screen
go through core.ingest.names, which is allow-listed.
The Vault routes go through core.vault, which copies both databases as sealed bytes and never reads a name.
The passphrase is taken from the form, used, and dropped: never logged, stored or sent back to the page.
"""

from __future__ import annotations

import os
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.import_flow import decide, export_rows, review, stages
from core import edge, pickup, window_layout
from core.config import Config, load_config
from core.freshness import read_freshness
from core.ingest.decisions import load_decisions, prune_name_decisions, save_decisions
from core.ingest.detect import LABELS
from core.ingest.history_checks import folder_problems
from core.ingest.map_names import folder_name_flags
from core.ingest.names import names_to_match, save_choices
from core.ingest.pipeline import apply_import, find_exports, inbox_fingerprint, preview_import
from core.inspector import inspect_paths
from core.settings import AppSettings, SettingsError, check_url, load_settings, save_settings
from core.vault import CONFLICT, LOCAL_CHANGED, Vault, VaultError
from core.vault_git import publish_vault

APP_DIR = Path(__file__).resolve().parent
VAULT_ACCOUNT = "Map Coverage vault"  # the Bitwarden item's username, so the extension can match the form


# While the app is being built: the next build step, shown after an import with a name-free summary to paste to
# Claude. Set to None once the app is finished. Claude updates it as the build moves on.
BUILD_NOTE: str | None = (
    "Import now asks for a decision on each Review card and remembers them. Next: a full review of the Import "
    "page with Claude, then map-name typo cleaning, service day per check-out, and the Campaigns screen."
)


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


def open_deckhand(url: str, profile: str) -> None:
    """Open Deckhand in the chosen Edge profile (patched in tests)."""
    edge.open_in_profile(url, profile)


def arrange_windows(app_side: str) -> None:
    """Put the app and Deckhand side by side once Deckhand's window appears (patched in tests)."""
    window_layout.arrange_in_background(app_side)


def close_windows() -> None:
    """Close the app's and Deckhand's Edge windows (patched in tests)."""
    window_layout.close_app_and_deckhand()


def shut_down_later(app: FastAPI, delay: float = 1.0) -> None:
    """After the goodbye page has reached the browser: close both windows, then stop the app (patched in tests).

    app.state.stop is set by app.launch (the start shortcut). Under `uvicorn --reload` it is None and the app keeps
    running; stop it in its console as usual.
    """

    def run() -> None:
        time.sleep(delay)
        close_windows()
        time.sleep(0.5)
        if app.state.stop:
            app.state.stop()

    threading.Thread(target=run, daemon=True).start()


def create_app(cfg: Config | None = None, edge_user_data: Path | None = None) -> FastAPI:
    cfg = cfg or load_config()
    edge_data = edge_user_data or edge.USER_DATA
    app = FastAPI(title="Map Coverage", docs_url=None, redoc_url=None)
    app.state.stop = None
    app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
    templates = Jinja2Templates(directory=APP_DIR / "templates")
    templates.env.filters["nice_date"] = nice_date
    templates.env.filters["nice_time"] = nice_time
    templates.env.globals["build_note"] = BUILD_NOTE
    # Stylesheet version in its address, so a browser never keeps an old copy after an update.
    templates.env.globals["css_version"] = int((APP_DIR / "static" / "style.css").stat().st_mtime)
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

    def app_settings() -> AppSettings:
        return AppSettings() if cfg.is_demo else load_settings(cfg.private_dir)

    def downloads_dir(settings: AppSettings) -> tuple[Path, str]:
        """The folder to pick up from, and where that choice came from."""
        if settings.downloads_dir:
            return Path(settings.downloads_dir), "set on the Settings page"
        if settings.edge_profile:
            folder = edge.profile_download_dir(settings.edge_profile, edge_data)
            if folder:
                return folder, "the Edge profile's download folder"
        return Path.home() / "Downloads", "the Windows default"

    def page(request: Request, template: str, section: str, status_code: int = 200, **extra):
        settings = app_settings()
        context = {
            "section": section,
            "freshness": sidebar_freshness(),
            "demo": cfg.is_demo,
            "app_settings": settings,
            "deckhand_ready": bool(settings.edge_profile) and not cfg.is_demo,
            **extra,
        }
        return templates.TemplateResponse(request, template, context, status_code=status_code)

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
                "app_settings": app_settings(),
                "deckhand_ready": bool(app_settings().edge_profile) and not cfg.is_demo,
            },
        )

    def vault_page(request: Request, *, message: str | None = None, error: str | None = None, then_close: bool = False):
        status = vault_status()
        if vault is not None and status is None:
            error = error or "The vault file or this laptop's data could not be read."
        return page(
            request,
            "vault.html",
            "vault",
            status_code=400 if error else 200,
            vault=status,
            message=message,
            error=error,
            vault_account=VAULT_ACCOUNT,
            then_close=then_close,
        )

    @app.get("/vault", response_class=HTMLResponse)
    def vault_get(request: Request, then: str = ""):
        return vault_page(request, then_close=then == "close")

    @app.post("/vault/save", response_class=HTMLResponse)
    def vault_save(
        request: Request,
        passphrase: str = Form(""),
        passphrase_again: str = Form(""),
        replace_anyway: bool = Form(False),
        then_close: bool = Form(False),
    ):
        if vault is None:
            return vault_page(request, error="Demo mode does not use the vault.")
        status = vault.status()
        if not status.vault_exists and passphrase != passphrase_again:
            return vault_page(request, error="The two passphrases differ. Nothing was saved.", then_close=then_close)
        try:
            header = vault.save(passphrase, force=replace_anyway and status.state == CONFLICT)
        except VaultError as exc:
            return vault_page(request, error=f"Not saved: {exc}", then_close=then_close)
        message = publish_vault(vault.vault_file, header.saved_at).message
        if then_close:
            return closing(request, message)
        return vault_page(request, message=message)

    @app.post("/vault/open", response_class=HTMLResponse)
    def vault_open(request: Request, passphrase: str = Form(""), replace_anyway: bool = Form(False)):
        if vault is None:
            return vault_page(request, error="Demo mode does not use the vault.")
        try:
            vault.open(passphrase, force=replace_anyway and vault.status().state == CONFLICT)
        except VaultError as exc:
            return vault_page(request, error=f"Not opened: {exc}")
        return vault_page(request, message="Opened. This laptop now has the vault's data.")

    def import_page(
        request: Request,
        *,
        check: str | None = None,
        problems: list | None = None,
        error: str | None = None,
        message: str | None = None,
        preview=None,
        fingerprint: str | None = None,
        use: list[str] | None = None,
        move_plan=None,
    ):
        settings = app_settings()
        folder, folder_source = downloads_dir(settings)
        found = [] if cfg.is_demo else pickup.scan(folder, settings.deckhand_host)
        inbox_rows = [] if cfg.is_demo else pickup.list_inbox(cfg.inbox_dir)
        names = names_to_match(cfg.identity_dir, cfg.app_mode)
        previewing = preview is not None and not preview.applied
        if previewing and problems is None:
            problems = folder_problems(cfg.inbox_dir, use)
        last = {s.source_type: s.data_as_of for s in read_freshness(cfg.coverage_db, cfg.freshness_limit_days).sources}
        return page(
            request,
            "import.html",
            "import",
            inbox=cfg.inbox_dir,
            files=inbox_rows,
            inbox_ticked=set(use) if use is not None else pickup.preticked(inbox_rows),
            inbox_older=pickup.older([f for f in inbox_rows if f.kind]),
            use=use or [],
            move_plan=move_plan,
            check=check,
            problems=problems,
            error=error,
            message=message,
            downloads=folder,
            downloads_source=folder_source,
            downloads_exists=folder.is_dir(),
            downloads_synced=pickup.is_synced(folder),
            found=found,
            ticked=pickup.preticked(found),
            older=pickup.older(found),
            labels=LABELS,
            host=settings.deckhand_host,
            names=names,
            exports=export_rows(LABELS, last, [f for f in inbox_rows if f.kind], date.today()),
            stages=stages(inbox_count=len(inbox_rows), preview=preview),
            review=review(problems, load_decisions(cfg.coverage_db), folder_name_flags(cfg.inbox_dir, use))
            if previewing
            else None,
            max_age=pickup.MAX_AGE_DAYS,
            preview=preview,
            fingerprint=fingerprint,
        )

    @app.post("/import/pickup", response_class=HTMLResponse)
    def import_pickup(request: Request, names: Annotated[list[str] | None, Form()] = None):
        if cfg.is_demo:
            return import_page(request, error="Demo mode does not read the inbox.")
        settings = app_settings()
        folder, _ = downloads_dir(settings)
        plan = pickup.plan_move(folder, names or [], cfg.inbox_dir, settings.deckhand_host)
        if not plan.moves:
            return import_page(request, error="Nothing was moved. Tick the files to move.")
        if plan.needs_confirming:
            return import_page(request, move_plan=plan)
        return finish_move(request, plan.moves, set(), [])

    def finish_move(request: Request, names: list[str], replace: set[str], binned: list[str]):
        settings = app_settings()
        folder, _ = downloads_dir(settings)
        moved = pickup.move_to_inbox(folder, names, cfg.inbox_dir, settings.deckhand_host, replace)
        try:
            deleted = pickup.delete_found(folder, binned, settings.deckhand_host)
        except OSError:
            return import_page(request, error="Moved, but the rest could not be sent to the Recycle Bin.")
        text = f"Moved {len(moved)} file{'' if len(moved) == 1 else 's'} to the inbox."
        if deleted:
            text += f" Sent {len(deleted)} other{'' if len(deleted) == 1 else 's'} to the Recycle Bin."
        return preview_page(request, [], message=text + " Preview below.")  # stage 2 runs by itself

    @app.post("/import/pickup/confirm", response_class=HTMLResponse)
    def import_pickup_confirm(
        request: Request,
        names: Annotated[list[str] | None, Form()] = None,
        replace: Annotated[list[str] | None, Form()] = None,
        binned: Annotated[list[str] | None, Form()] = None,
    ):
        if cfg.is_demo:
            return import_page(request, error="Demo mode does not read the inbox.")
        return finish_move(request, names or [], set(replace or []), binned or [])

    @app.post("/import/delete-found", response_class=HTMLResponse)
    def import_delete_found(request: Request, names: Annotated[list[str] | None, Form()] = None):
        if cfg.is_demo:
            return import_page(request, error="Demo mode does not read the downloads folder.")
        settings = app_settings()
        folder, _ = downloads_dir(settings)
        try:
            deleted = pickup.delete_found(folder, names or [], settings.deckhand_host)
        except OSError as exc:
            return import_page(request, error=f"Nothing was deleted: {exc}.")
        if not deleted:
            return import_page(request, error="Nothing was deleted. Tick the files to delete.")
        n = len(deleted)
        return import_page(request, message=f"Sent {n} file{'' if n == 1 else 's'} to the Recycle Bin.")

    # ---- settings and Deckhand ----------------------------------------------------------------------------------

    def settings_page(request: Request, *, message: str | None = None, error: str | None = None):
        settings = app_settings()
        folder, folder_source = downloads_dir(settings)
        return page(
            request,
            "settings.html",
            "settings",
            status_code=400 if error else 200,
            profiles=edge.list_profiles(edge_data),
            folder=folder,
            folder_source=folder_source,
            folder_exists=folder.is_dir(),
            folder_synced=pickup.is_synced(folder),
            message=message,
            error=error,
        )

    @app.get("/settings", response_class=HTMLResponse)
    def settings_get(request: Request):
        return settings_page(request)

    @app.post("/settings", response_class=HTMLResponse)
    def settings_post(
        request: Request,
        edge_profile: str = Form(""),
        deckhand_url: str = Form(""),
        downloads_dir_override: str = Form(""),
        side_by_side: bool = Form(False),
        app_side: str = Form("left"),
    ):
        if cfg.is_demo:
            return settings_page(request, error="Demo mode does not save settings.")
        folders = {p.folder for p in edge.list_profiles(edge_data)}
        if edge_profile and edge_profile not in folders:
            return settings_page(request, error="That Edge profile was not found on this laptop.")
        override = downloads_dir_override.strip().strip('"') or None
        if override and not Path(override).is_dir():
            return settings_page(request, error="That downloads folder does not exist.")
        try:
            side = app_side if app_side in ("left", "right") else "left"
            settings = AppSettings(edge_profile or None, check_url(deckhand_url), override, side_by_side, side)
            save_settings(cfg.private_dir, settings)
        except SettingsError as exc:
            return settings_page(request, error=str(exc).capitalize())
        return settings_page(request, message="Saved.")

    @app.post("/deckhand/open")
    def deckhand_open(back: str = Form("/import")):
        settings = app_settings()
        # Only back to a page that opens with a plain visit: after a form (e.g. /import/check) that is its section
        # (/import). A form-only address shows an error page, which also hides the app's window title from the layout.
        pages = {r.path for r in app.routes if "GET" in getattr(r, "methods", set())}
        section = "/" + back.lstrip("/").split("/")[0]
        target = back if back in pages else section if section in pages else "/import"
        if cfg.is_demo or not settings.edge_profile:
            return RedirectResponse("/settings", status_code=303)
        try:
            open_deckhand(settings.deckhand_url, settings.edge_profile)
        except edge.EdgeError:
            return RedirectResponse("/settings", status_code=303)
        if settings.side_by_side:
            arrange_windows(settings.app_side)
        return RedirectResponse(target, status_code=303)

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
    def import_check(request: Request, use: Annotated[list[str] | None, Form()] = None):
        if cfg.is_demo:
            return import_page(request, error="Demo mode does not read the inbox.")
        use = use or default_use()
        paths = [cfg.inbox_dir / n for n in use if (cfg.inbox_dir / n).is_file()]
        if not paths:
            return import_page(request, use=[], error="Nothing in the inbox to check.")
        return import_page(request, use=use, check=inspect_paths(paths), problems=folder_problems(cfg.inbox_dir, use))

    @app.post("/import/inbox-delete", response_class=HTMLResponse)
    def import_inbox_delete(request: Request, use: Annotated[list[str] | None, Form()] = None):
        if cfg.is_demo:
            return import_page(request, error="Demo mode does not read the inbox.")
        try:
            gone = pickup.clear_inbox(cfg.inbox_dir, use or None)  # Tools: Delete inbox files = all of them
        except OSError:
            return import_page(request, error="The files could not be sent to the Recycle Bin.")
        return import_page(request, message=f"Sent {len(gone)} item{'' if len(gone) == 1 else 's'} to the Recycle Bin.")

    def run_import(apply: bool, use: list[str]):
        files, blocked, notes = find_exports(cfg.inbox_dir, use)
        if blocked:
            return None, blocked, notes
        run = apply_import if apply else preview_import
        result = run(
            files, cfg.identity_dir, cfg.coverage_db, reliable_from=cfg.group_reliable_from, app_mode=cfg.app_mode
        )
        result.notes = notes + result.notes
        return result, result.blocked, result.notes

    def default_use() -> list[str]:
        """The newest inbox file of each kind (every weekly schedule)."""
        return sorted(pickup.preticked(pickup.list_inbox(cfg.inbox_dir)))

    def preview_page(request: Request, use: list[str], *, message: str | None = None, error: str | None = None):
        use = use or default_use()
        if not use:
            return import_page(request, use=[], message=message, error=error or "Nothing in the inbox to preview.")
        result, blocked, _ = run_import(apply=False, use=use)
        if result is None:
            return import_page(request, use=use, message=message, error=" ".join(blocked))
        return import_page(
            request,
            use=use,
            preview=result,
            fingerprint=inbox_fingerprint(cfg.inbox_dir, use),
            message=message,
            error=error,
        )

    @app.post("/import/preview", response_class=HTMLResponse)
    def import_preview(request: Request, use: Annotated[list[str] | None, Form()] = None):
        if cfg.is_demo:
            return import_page(request, error="Demo mode does not read the inbox.")
        return preview_page(request, use or [])

    @app.post("/import/apply", response_class=HTMLResponse)
    async def import_apply(request: Request):
        if cfg.is_demo:
            return import_page(request, error="Demo mode does not read the inbox.")
        form = await request.form()
        use = [str(v) for v in form.getlist("use")]
        if str(form.get("fingerprint", "")) != inbox_fingerprint(cfg.inbox_dir, use):
            return preview_page(request, use, error="The files changed since the preview. Here is a fresh preview.")
        # Review (decisions log, Import review redesign): every card decided, checked here as well as on the page.
        problems = folder_problems(cfg.inbox_dir, use)
        flags = folder_name_flags(cfg.inbox_dir, use)
        decisions, open_items = decide(problems, load_decisions(cfg.coverage_db), form, flags)
        name_choices = {
            int(k.removeprefix("choice_")): str(v)
            for k, v in form.items()
            if k.startswith("choice_") and k.removeprefix("choice_").isdigit()
        }
        if any(v == "" for v in name_choices.values()):
            open_items.append("Names (2.4): every name needs a choice (Not sure yet is one)")
        if open_items:
            return preview_page(request, use, error="Not imported yet. Still to decide: " + "; ".join(open_items))
        _, name_problems = save_choices(
            cfg.identity_dir, {k: v for k, v in name_choices.items() if v != "unsure"}, cfg.app_mode
        )
        if name_problems:
            return preview_page(request, use, error="Not imported: " + "; ".join(name_problems))
        if decisions:
            save_decisions(cfg.coverage_db, decisions)
        result, blocked, _ = run_import(apply=True, use=use)
        if result is not None and result.applied and flags is not None:
            prune_name_decisions(cfg.coverage_db, flags)  # names no longer flagged need no decision
        if result is None or result.blocked:
            return import_page(request, use=use, error=" ".join(blocked))
        try:  # the inbox is a staging area for one import: clear what was not used (decisions log)
            result.cleared = pickup.clear_inbox(cfg.inbox_dir)
        except OSError:
            result.notes.append("Some inbox files could not be sent to the Recycle Bin; delete them by hand.")
        return import_page(request, preview=result)

    @app.post("/import/names", response_class=HTMLResponse)
    async def import_names(request: Request):
        if cfg.is_demo:
            return import_page(request, error="Demo mode has no names to match.")
        form = await request.form()
        choices = {
            int(k.removeprefix("choice_")): str(v)
            for k, v in form.items()
            if k.startswith("choice_") and k.removeprefix("choice_").isdigit()
        }
        saved, problems = save_choices(cfg.identity_dir, choices, cfg.app_mode)
        use = [str(v) for v in form.getlist("use")]
        error = f"Saved {saved}; not saved: " + "; ".join(problems) if problems else None
        if not saved and not problems:
            error = "Nothing saved. Choose for at least one name."
        message = f"Saved {saved} choice{'' if saved == 1 else 's'}." if saved else None
        if use:  # a preview is in progress: re-run it, so the choices apply to this import
            return preview_page(request, use, message=message and message + " The preview is updated.", error=error)
        return import_page(request, message=message and message + " They apply at the next import.", error=error)

    @app.post("/import/explore-campaigns", response_class=HTMLResponse)
    def import_explore_campaigns(request: Request):
        if cfg.is_demo:
            return import_page(request, error="Demo mode does not read the inbox.")
        from core.explore_campaigns import run as explore_campaigns

        return import_page(request, check=explore_campaigns(cfg.inbox_dir))

    # ---- close: both Edge windows and the app, one click (decisions log) -------------------------------------------

    def closing(request: Request, message: str | None = None):
        shut_down_later(app)
        return templates.TemplateResponse(request, "closed.html", {"message": message})

    @app.post("/close", response_class=HTMLResponse)
    def close(request: Request, anyway: bool = Form(False)):
        status = vault_status()
        if not anyway and status and status.state in (LOCAL_CHANGED, CONFLICT):
            return page(request, "close.html", "", vault=status)
        return closing(request)

    @app.get("/health")
    def health():
        return {"ok": True, "mode": cfg.app_mode}

    return app


app = create_app()

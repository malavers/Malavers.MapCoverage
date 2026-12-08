"""Start the app on this laptop only (127.0.0.1) and open it in its own Edge window. Used by "Start Map Coverage.cmd".

Listening on 127.0.0.1 keeps it off the network: the Groups and Vault screens can show or replace names.
The app gets its own window so the top bar's Close can shut it without touching other tabs (decisions log).
"""

from __future__ import annotations

import threading
import webbrowser

import uvicorn

from app.main import app
from core import edge
from core.config import load_config
from core.settings import load_settings

HOST, PORT = "127.0.0.1", 8000


def chosen_profile() -> str | None:
    """The Edge profile chosen in Settings (the one used for Deckhand), or None before it is chosen."""
    try:
        cfg = load_config()
        return None if cfg.is_demo else load_settings(cfg.private_dir).edge_profile
    except Exception:  # noqa: BLE001 - starting the app must not fail over settings; Edge then picks the profile
        return None


def open_app_window(url: str) -> None:
    """A new, normal Edge window (so Bitwarden works) in the Settings profile; else the default browser."""
    try:
        edge.open_app_window(url, chosen_profile())
    except (edge.EdgeError, OSError):
        webbrowser.open(url)


def main() -> None:
    url = f"http://{HOST}:{PORT}/"
    print(f"Map Coverage is running at {url}  (Close in the app's top bar stops it)")
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, log_level="warning"))
    app.state.stop = lambda: setattr(server, "should_exit", True)
    threading.Timer(1.5, open_app_window, args=(url,)).start()
    server.run()


if __name__ == "__main__":
    main()

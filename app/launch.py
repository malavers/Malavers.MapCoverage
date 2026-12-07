"""Start the app on this laptop only (127.0.0.1) and open it in the browser. Used by "Start Map Coverage.cmd".

Listening on 127.0.0.1 keeps it off the network: the Groups and Vault screens can show or replace names.
"""

from __future__ import annotations

import threading
import webbrowser

import uvicorn

HOST, PORT = "127.0.0.1", 8000


def main() -> None:
    url = f"http://{HOST}:{PORT}/"
    print(f"Map Coverage is running at {url}  (close this window to stop it)")
    threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    uvicorn.run("app.main:app", host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()

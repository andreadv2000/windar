"""Where the UI page comes from: the single-file build, or the Vite dev server with --dev.

One build serves every window. `view` picks what a window shows ("widget", "app",
"details") and carries its parameters.
"""

import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

DEV_URL = "http://localhost:5173/"

View = dict[str, str]


def ui_html(view: View | None = None, settings: dict[str, Any] | None = None) -> str:
    """The built page, with flags telling it that it runs inside the desktop app, what to show and the
    user's settings (so that nothing changes after it is drawn)."""
    candidates = [
        Path(getattr(sys, "_MEIPASS", "")) / "ui" / "index.html",  # PyInstaller bundle
        Path(__file__).resolve().parents[2] / "frontend" / "dist" / "index.html",  # source checkout
    ]
    for path in candidates:
        if path.is_file():
            html = path.read_text(encoding="utf-8")
            flags = "window.__WINCAL_NATIVE__ = true;"
            if view:
                # json.dumps escapes quotes; "</" cannot appear in our own short values.
                flags += f"window.__WINCAL_VIEW__ = {json.dumps(view)};"
            if settings:
                values = json.dumps(settings).replace("<", "\\u003c")  # a calendar id may hold anything
                flags += f"window.__WINDAR_SETTINGS__ = {values};"
            return html.replace("<head>", f"<head><script>{flags}</script>", 1)
    raise FileNotFoundError("UI not built: run `pnpm --dir frontend build`")


def dev_url(view: View | None = None) -> str:
    return f"{DEV_URL}?{urlencode({'native': '1', **(view or {})})}"

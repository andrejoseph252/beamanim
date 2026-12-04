"""Edit-and-see loop: serve the presenter and rebuild on every save.

After each rebuild the open page reloads itself and stays on the same slide.
LaTeX-only edits take a few seconds; editing an animation re-renders just the
scenes that depend on it.
"""
from __future__ import annotations

import functools
import http.server
import os
import threading
import time
import webbrowser
from pathlib import Path

from .build import BuildError, build
from .config import CONFIG_NAME, Project


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # html + version must always be fresh; media/pages are versioned/hashed
        if self.path.split("?")[0] in ("/", "/index.html", "/version.txt"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a):
        pass


def serve(p: Project, port: int, host: str = "127.0.0.1"):
    p.present.mkdir(parents=True, exist_ok=True)
    h = functools.partial(Handler, directory=str(p.present))
    try:
        srv = http.server.ThreadingHTTPServer((host, port), h)
    except OSError as e:
        raise BuildError(f"cannot serve on port {port} ({e.strerror})",
                         "Is another `beamanim watch` running? Use --port, or stop it.") from None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


SKIP_DIRS = {"__pycache__", "node_modules", "media", "site-packages"}


def _walk(top: Path, suffixes, skip: Path):
    """Files under `top` with these suffixes, not descending into hidden
    folders (.venv, .git), the build folder or caches."""
    for d, dirs, files in os.walk(top):
        dirs[:] = [x for x in dirs if not x.startswith(".") and x not in SKIP_DIRS
                   and Path(d, x) != skip]
        for f in files:
            if f.endswith(suffixes):
                yield Path(d, f)


def watched(p: Project):
    yield p.root / CONFIG_NAME
    yield from p.macros
    yield from _walk(p.slides, (".tex", ".sty", ".bib", ".cls"), p.build)
    yield from _walk(p.animations, (".py",), p.build)


def snapshot(p: Project):
    out = {}
    for f in watched(p):
        try:
            out[f] = f.stat().st_mtime
        except OSError:
            pass
    return out


def rebuild(p: Project, quality):
    print(f"[{time.strftime('%H:%M:%S')}] building ...", flush=True)
    try:
        build(p, quality)
        return True
    except BuildError as e:
        print(f"!! {e}", flush=True)
        print("   (fix and save again; the browser keeps the last good build)", flush=True)
        return False


def main(p: Project, quality="l", serve_only=False, open_browser=True, port=None,
         host="127.0.0.1"):
    port = port or p.port
    serve(p, port, host)    # first, so the last build is up at once; it reloads when done
    shown = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{shown}:{port}/index.html"
    if not serve_only:
        rebuild(p, quality)
    print(f"\nPresenter: {url}")
    if not serve_only:
        print(f"Watching {p.slides.name}/ and {p.animations.name}/ -- save a file to rebuild. "
              "Ctrl-C to stop.\n", flush=True)
    if open_browser:
        webbrowser.open(url)
    last = snapshot(p)
    try:
        while True:
            time.sleep(0.4)
            if serve_only:
                continue
            now = snapshot(p)
            if now != last:
                time.sleep(0.25)               # let the editor finish writing
                last = snapshot(p)
                rebuild(p, quality)
    except KeyboardInterrupt:
        print("\nstopped")

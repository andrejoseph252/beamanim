"""beamanim: the command line.

    beamanim init my-talk        start a project (deck, example scene, config)
    beamanim watch               edit loop: serve + rebuild on save, browser reloads
    beamanim build               full-quality build (PDF + presenter)
    beamanim check               verify every animation hands over seamlessly
    ...                          beamanim --help for everything
"""
from __future__ import annotations

import argparse
import shutil
import sys
import zipfile
from pathlib import Path

from . import __version__
from .common import open_path
from .config import CONFIG_NAME, ENGINES, ConfigError, Project, load

TEMPLATE = Path(__file__).resolve().parent / "templates" / "project"
RENAME = {"gitignore": ".gitignore"}


# ------------------------------------------------------------------ commands
def cmd_init(a) -> int:
    dest = Path(a.dir).resolve()
    if (dest / CONFIG_NAME).exists() and not a.force:
        print(f"{dest / CONFIG_NAME} already exists: this is a beamanim project.")
        return 1
    made, kept = [], []
    for src in sorted(TEMPLATE.rglob("*")):
        if src.is_dir() or "__pycache__" in src.parts:
            continue
        rel = src.relative_to(TEMPLATE)
        out = dest / rel.parent / RENAME.get(rel.name, rel.name)
        if out.exists() and not a.force:
            kept.append(out)
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, out)
        made.append(out)
    for f in made:
        print(f"  created {f.relative_to(dest.parent)}")
    for f in kept:
        print(f"  kept    {f.relative_to(dest.parent)} (exists; --force overwrites)")
    where = "" if dest == Path.cwd() else f"cd {Path(a.dir)}\n  "
    print(f"\nNext:\n  {where}beamanim doctor     # is LaTeX, ffmpeg, ... installed?\n"
          "  beamanim watch      # opens the presenter; edit slides/ or animations/ and save")
    return 0


def cmd_build(a, p: Project) -> int:
    from .build import build
    build(p, "l" if a.draft else "h", a.force)
    print(f"PDF:       {p.pdf}\nPresenter: {p.present / 'index.html'}")
    return 0


def cmd_watch(a, p: Project) -> int:
    from .watch import main
    main(p, "h" if a.full else "l", open_browser=not a.no_open, port=a.port, host=a.host)
    return 0


def cmd_present(a, p: Project) -> int:
    from .watch import main
    if not (p.present / "index.html").exists():
        print("Nothing built yet: run `beamanim build` first.")
        return 1
    main(p, serve_only=True, open_browser=not a.no_open, port=a.port, host=a.host)
    return 0


def cmd_check(a, p: Project) -> int:
    from .check import check
    return 1 if check(p, a.verbose) else 0


def cmd_doctor(a) -> int:
    from .doctor import doctor
    return doctor(a.deep, a.engine)


def cmd_preview(a, p: Project) -> int:
    from .preview import preview
    out = preview(p, a.scene, a.steps or ["1"])
    print(out)
    if a.open:
        open_path(out)
    return 0


def cmd_storyboard(a, p: Project) -> int:
    from .sheets import storyboard
    for path in storyboard(p, a.scenes):
        print(f"Storyboard: {path}")
        if not a.no_open:
            open_path(path)
    return 0


def cmd_filmstrip(a, p: Project) -> int:
    from .sheets import built_scenes, filmstrip
    if not a.scene:
        print("Scenes in the last build: " + (", ".join(built_scenes(p)) or "none yet"))
        return 1
    path = filmstrip(p, a.scene, set(a.steps), a.every)
    print(f"Filmstrip: {path}")
    if not a.no_open:
        open_path(path)
    return 0


def cmd_open(a, p: Project) -> int:
    target = p.pdf if a.what == "pdf" else p.present / "index.html"
    if not target.exists():
        print(f"{target} does not exist yet: run `beamanim build`.")
        return 1
    open_path(target)
    return 0


def cmd_export(a, p: Project) -> int:
    """Zip the presenter (and the PDF) to share or present offline."""
    if not (p.present / "index.html").exists():
        print("Nothing built yet: run `beamanim build` first.")
        return 1
    out = Path(a.out).resolve() if a.out else p.build / f"{p.jobname}-presentation.zip"
    keep = {"index.html", "deck.json"}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(p.present.rglob("*")):
            rel = f.relative_to(p.present)
            if f.is_file() and (rel.parts[0] in ("pages", "media") or rel.name in keep):
                # videos and PNGs are already compressed
                kind = zipfile.ZIP_STORED if f.suffix in (".mp4", ".png") else None
                z.write(f, Path(p.jobname) / rel, compress_type=kind)
        if p.pdf.exists():
            z.write(p.pdf, Path(p.jobname) / p.pdf.name)
    print(f"Exported {out}\nUnzip it anywhere and open {p.jobname}/index.html in a browser.")
    return 0


def cmd_clean(a, p: Project) -> int:
    if p.build.exists():
        shutil.rmtree(p.build)
        print(f"removed {p.build}")
    return 0


# ------------------------------------------------------------------ parser
def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="beamanim",
        description="Manim animations inside Beamer slides.",
        epilog="Run inside a project (a folder with beamanim.toml, or below one).")
    ap.add_argument("--version", action="version", version=f"beamanim {__version__}")
    sub = ap.add_subparsers(dest="cmd", metavar="command")

    def add(name, fn, help, project=True):
        s = sub.add_parser(name, help=help, description=help)
        s.set_defaults(fn=fn, project=project)
        if project:
            s.add_argument("--engine", choices=ENGINES, help="LaTeX engine (overrides the config)")
        return s

    s = add("init", cmd_init, "start a project: deck, example scene, beamanim.toml",
            project=False)
    s.add_argument("dir", nargs="?", default=".", help="folder (default: here)")
    s.add_argument("--force", action="store_true", help="overwrite existing files")

    s = add("watch", cmd_watch, "serve the presenter and rebuild on every save (draft quality)")
    s.add_argument("--full", action="store_true", help="full-quality renders")
    s.add_argument("--no-open", action="store_true", help="don't open a browser")
    s.add_argument("--port", type=int, help="default: [present] port, or 8765")
    s.add_argument("--host", default="127.0.0.1",
                   help="address to serve on (0.0.0.0: reachable from other machines/Docker)")

    s = add("build", cmd_build, "build the PDF and the presenter")
    s.add_argument("--draft", action="store_true", help="draft-quality renders (fast)")
    s.add_argument("--force", action="store_true", help="re-render every scene")

    s = add("present", cmd_present, "serve the last build, without rebuilding")
    s.add_argument("--no-open", action="store_true")
    s.add_argument("--port", type=int)
    s.add_argument("--host", default="127.0.0.1")

    s = add("check", cmd_check, "verify every animation hands over seamlessly to its slide")
    s.add_argument("-v", "--verbose", action="store_true")

    s = add("doctor", cmd_doctor, "check LaTeX, ffmpeg, poppler, Python packages", project=False)
    s.add_argument("--deep", action="store_true", help="also compile a formula through Manim")
    s.add_argument("--engine", choices=ENGINES)

    s = add("preview", cmd_preview, "the picture at the end of a step, in seconds (no video)")
    s.add_argument("scene")
    s.add_argument("steps", nargs="*", help="step numbers; 3@0.5 = half way through step 3")
    s.add_argument("--open", action="store_true", help="open the image")

    s = add("storyboard", cmd_storyboard, "draft build + every step's slide on one sheet")
    s.add_argument("scenes", nargs="*")
    s.add_argument("--no-open", action="store_true")

    s = add("filmstrip", cmd_filmstrip, "frames through each step's video (check motion)")
    s.add_argument("scene", nargs="?")
    s.add_argument("steps", nargs="*", type=int)
    s.add_argument("--every", type=float, default=0.4, help="seconds between frames")
    s.add_argument("--no-open", action="store_true")

    s = add("open", cmd_open, "open the last-built PDF or presenter")
    s.add_argument("what", nargs="?", choices=("pdf", "presenter"), default="pdf")

    s = add("export", cmd_export, "zip the presenter + PDF, to present offline or share")
    s.add_argument("out", nargs="?", help="zip file (default: build/<deck>-presentation.zip)")

    add("clean", cmd_clean, "delete the build folder (everything in it is reproducible)")
    return ap


def main(argv=None) -> None:
    ap = parser()
    a = ap.parse_args(argv)
    if not getattr(a, "fn", None):
        ap.print_help()
        sys.exit(0)
    from .build import BuildError
    try:
        if a.project:
            code = a.fn(a, load(engine=getattr(a, "engine", None)))
        else:
            code = a.fn(a)
    except (ConfigError, BuildError) as e:
        what, detail = e.args[0], e.args[1] if len(e.args) > 1 else ""
        print(f"\n!! {what}" + (f"\n{detail}" if detail else ""), file=sys.stderr)
        code = 1
    except KeyboardInterrupt:
        code = 130
    sys.exit(code)

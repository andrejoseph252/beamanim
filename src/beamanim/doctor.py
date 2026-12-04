"""Check that everything a build needs is installed, and say how to fix what isn't."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata

from .config import ConfigError, Project, find_config, from_file

MAC = sys.platform == "darwin"
WIN = os.name == "nt"
OK, BAD, WARN = "ok ", "!! ", " ~ "

# how to install, per platform: (macOS, Debian/Ubuntu, Windows)
HINT = {
    "latex": ("brew install --cask mactex-no-gui   (or BasicTeX + `tlmgr install ...`)",
              "sudo apt install texlive-latex-extra texlive-fonts-recommended "
              "texlive-science dvisvgm",
              "install MiKTeX or TeX Live (https://tug.org/texlive/)"),
    "ffmpeg": ("brew install ffmpeg", "sudo apt install ffmpeg",
               "winget install ffmpeg   (or choco install ffmpeg)"),
    "poppler": ("brew install poppler", "sudo apt install poppler-utils",
                "choco install poppler   (or conda install poppler)"),
    "cairo": ("brew install cairo pango pkgconf",
              "sudo apt install libcairo2-dev libpango1.0-dev pkg-config",
              "pip wheels include cairo on Windows; reinstall pycairo"),
    "python": ("pip install -U beamanim   (reinstalls its dependencies)",) * 3,
}


def hint(key):
    mac, linux, win = HINT[key]
    return mac if MAC else win if WIN else linux


class Report:
    def __init__(self):
        self.failed = 0
        self.warned = 0

    def line(self, mark, what, detail=""):
        print(f"  {mark} {what:<34} {detail}")

    def ok(self, what, detail=""):
        self.line(OK, what, detail)

    def bad(self, what, fix):
        self.failed += 1
        self.line(BAD, what, "MISSING")
        print(f"       -> {fix}")

    def warn(self, what, note):
        self.warned += 1
        self.line(WARN, what, note)


def version_of(cmd, args=("--version",)):
    try:
        out = subprocess.run([cmd, *args], capture_output=True, text=True, timeout=20)
        text = (out.stdout or out.stderr).strip().splitlines()
        return text[0][:60] if text else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def check_python(r: Report):
    print("Python")
    if sys.version_info >= (3, 10):
        r.ok("python", platform.python_version())
    else:
        r.bad(f"python >= 3.10 (have {platform.python_version()})", "use Python 3.10 or newer")
    for pkg in ("beamanim", "manim", "numpy", "pillow"):
        try:
            ver = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            r.bad(pkg, hint("python"))
            continue
        major_minor = tuple(int(x) for x in ver.split(".")[:2] if x.isdigit())
        if pkg == "manim" and major_minor < (0, 18):
            r.bad(f"manim {ver} (need >= 0.18)", "pip install -U manim")
        else:
            r.ok(pkg, ver)
    try:
        import cairo  # noqa: F401
        import manimpango  # noqa: F401
        r.ok("cairo + pango bindings")
    except ImportError as e:
        r.bad(f"cairo/pango bindings ({e.name})", hint("cairo"))


def check_programs(r: Report, engine: str):
    print("Programs")
    need = [(engine, "latex", f"LaTeX engine for the deck ({engine})"),
            ("latex", "latex", "Manim's formulas"),
            ("dvisvgm", "latex", "Manim's formulas -> SVG"),
            ("kpsewhich", "latex", "finding LaTeX packages"),
            ("ffmpeg", "ffmpeg", "stills + video"),
            ("pdftoppm", "poppler", "PDF pages -> images"),
            ("pdfinfo", "poppler", "page count")]
    for cmd, key, why in need:
        if shutil.which(cmd):
            flag = ("-v",) if cmd in ("pdftoppm", "pdfinfo") else ("--version",)
            r.ok(cmd, version_of(cmd, flag))
        else:
            r.bad(f"{cmd}  ({why})", hint(key))


def check_latex_packages(r: Report):
    print("LaTeX packages")
    if not shutil.which("kpsewhich"):
        r.warn("(skipped)", "kpsewhich not found")
        return
    files = ["beamer.cls", "amsmath.sty", "amssymb.sty", "graphicx.sty", "keyval.sty",
             "xcolor.sty", "standalone.cls", "preview.sty", "babel.sty", "fontenc.sty"]
    for f in files:
        out = subprocess.run(["kpsewhich", f], capture_output=True, text=True).stdout.strip()
        if out:
            r.ok(f)
        else:
            name = f.rsplit(".", 1)[0]
            r.bad(f, f"tlmgr install {name}" if not WIN
                  else f"install the '{name}' package (MiKTeX console)")


def check_project(r: Report, p: Project | None):
    print("Project")
    if p is None:
        r.warn("beamanim.toml", "none here (fine outside a project; `beamanim init` makes one)")
        return
    r.ok("beamanim.toml", str(p.root))
    r.ok("deck", str(p.deck.relative_to(p.root)))
    local = p.slides / "manimslide.sty"
    if local.exists():
        r.warn("slides/manimslide.sty", "a local copy; beamanim's own copy is used instead")


def check_deep(r: Report, p: Project | None):
    """Render one formula exactly the way the scenes do (Manim's TeX -> SVG), with the
    project's macros and theme, in a scratch folder."""
    print("Manim LaTeX round trip")
    code = ("import os\n"
            "os.makedirs(os.path.join('media', 'Tex'), exist_ok=True)\n"  # Manim < 0.20
            "import beamanim.scene\n"
            "from manim import MathTex\n"
            "m = MathTex(r'\\int_0^1 x^2\\,dx = \\frac{1}{3}', font_size=40)\n"
            "print('glyphs', len(m.submobjects[0]))\n")
    env = None
    if p is not None:
        from . import theme
        from .build import manim_env, render_context
        env = manim_env(p, render_context(p, {"h_pt": 200.0}, theme.read(p.theme_file)))
    with tempfile.TemporaryDirectory() as tmp:
        try:
            out = subprocess.run([sys.executable, "-c", code], cwd=tmp, env=env,
                                 capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            r.bad("MathTex", "timed out after 180 s")
            return
    what = "MathTex" + (" with the deck's macros" if p and p.macros else "")
    if out.returncode == 0 and "glyphs" in out.stdout:
        r.ok(what, out.stdout.strip().splitlines()[-1])
    else:
        tail = "\n".join((out.stdout + out.stderr).strip().splitlines()[-6:])
        r.bad(what, "see the error below\n" + tail)


def doctor(deep=False, engine=None) -> int:
    print(f"beamanim doctor  ({platform.system()} {platform.machine()})\n")
    r = Report()
    p = None
    cfg = find_config()
    project_error = None
    if cfg is not None:
        try:
            p = from_file(cfg, engine)
        except ConfigError as e:
            project_error = e
    check_python(r)
    check_programs(r, engine or (p.engine if p else "pdflatex"))
    check_latex_packages(r)
    if project_error:
        print("Project")
        r.bad(str(project_error.args[0]), project_error.args[1] or "fix beamanim.toml")
    else:
        check_project(r, p)
    if deep:
        check_deep(r, p)
    print()
    if r.failed:
        print(f"{r.failed} problem(s) found. Fix them, then run `beamanim doctor` again.")
        return 1
    print("All good." + ("" if deep else "  (`beamanim doctor --deep` also test-compiles "
                                          "a formula)"))
    return 0

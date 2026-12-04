"""Build a deck: Beamer PDF + Manim animations -> one presentation.

Outputs (in the project's build folder)
    <deck>.pdf             Beamer PDF; overlay k of an animated frame shows the
                           final picture of step k
    present/index.html     presenter: the PDF's pages, with step k's video played
                           over its box when you advance onto it
    present/deck.json      the same data, for tools (beamanim check)

Pipeline
    1. LaTeX               -> <deck>.manim: scene, step, page, box geometry
                              <deck>.mstheme: the Beamer theme
    2. manim --save_sections, only scenes whose fingerprint changed (content
       hash of the scene file, the local modules it imports, the macros files,
       theme, box, quality, versions); rendered at the box's exact aspect ratio
    3. ffmpeg              -> one still per step + <Scene>.steps
    4. LaTeX again         -> only if 2-3 changed anything
    5. pdftoppm            -> every page as an image
    6. index.html + deck.json + version.txt
A LaTeX-only edit therefore costs one LaTeX run plus rasterising.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from importlib import metadata
from pathlib import Path

from . import __version__
from . import theme as T
from .common import file_lock
from .config import Project

PKG = Path(__file__).resolve().parent
TEX_DIR = PKG / "tex"
SP_PER_PT = 65536
LOOP = "beamanim.loop"


class BuildError(Exception):
    def __init__(self, what, detail=""):
        super().__init__(what, detail)
        self.what, self.detail = what, detail

    def __str__(self):
        return f"{self.what}\n{self.detail}".rstrip()


def run(cmd, cwd=None, env=None):
    try:
        r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env,
                           capture_output=True, text=True, errors="replace")
    except FileNotFoundError:
        raise BuildError(f"{Path(str(cmd[0])).name} not found",
                         "Run `beamanim doctor` to see what is missing and how to install it."
                         ) from None
    if r.returncode != 0:
        raise BuildError(f"{Path(str(cmd[0])).name} failed", r.stdout + r.stderr)
    return r


def render_flags(p: Project) -> list[str]:
    # --disable_caching: Manim's partial-movie cache hashes mobjects, not the
    # code that draws them, so it would replay stale animations of live() pictures
    return ["--disable_caching", "--frame_rate", str(p.fps), "--save_sections"]


# ---------------------------------------------------------------------- LaTeX
def tex_path(path: Path, base: Path) -> str:
    """A path LaTeX can read: relative to `base` if possible, '/' separators."""
    try:
        return Path(os.path.relpath(path, base)).as_posix()
    except ValueError:                 # another drive (Windows)
        return path.as_posix()


def latex_env(p: Project) -> dict:
    # our manimslide.sty first, then the usual search path (trailing separator)
    tail = os.environ.get("TEXINPUTS", "")
    return dict(os.environ, TEXINPUTS=os.pathsep.join([str(TEX_DIR), tail or ""]))


def latex(p: Project):
    p.build.mkdir(parents=True, exist_ok=True)
    stills = tex_path(p.stills, p.slides) + "/"
    try:
        run([p.engine, "-interaction=nonstopmode", "-halt-on-error", "-file-line-error",
             f"-output-directory={p.build}", f"-jobname={p.jobname}",
             rf"\def\manimslidedir{{{stills}}}\input{{{p.deck.name}}}"],
            cwd=p.slides, env=latex_env(p))
    except BuildError as e:
        # show just the LaTeX error(s), not the whole log
        log = e.detail.splitlines()
        hits = [i for i, l in enumerate(log) if re.match(r"^(!|.*:\d+: )", l)]
        msg = "\n".join("\n".join(log[i:i + 4]) for i in hits[:3]) or "\n".join(log[-25:])
        raise BuildError("LaTeX error", msg) from None


def read_markers(p: Project):
    """<deck>.manim -> [dict(scene, step, page, left, top, width, height, ...)]"""
    out = []
    if not p.markers_file.exists():
        return out
    for line in p.markers_file.read_text(errors="replace").splitlines():
        f = line.split()
        if len(f) != 9:
            continue
        try:
            name, step, page, x, y, w, h, pw, ph = f[0], *map(int, f[1:])
        except ValueError:
            continue
        out.append(dict(scene=name, step=step, page=page,
                        left=x / pw, top=1 - (y + h) / ph,
                        width=w / pw, height=h / ph,
                        w_pt=w / SP_PER_PT, h_pt=h / SP_PER_PT))
    return out


# ---------------------------------------------------------------------- Manim
def find_scene_file(p: Project, scene: str) -> Path:
    pat = re.compile(rf"^class\s+{re.escape(scene)}\s*\(", re.M)
    for py in sorted(p.animations.glob("*.py")):
        if pat.search(py.read_text(errors="replace")):
            return py
    raise BuildError(f"no scene class {scene} in {p.animations.name}/*.py",
                     f"\\manimslide{{{scene}}} is used in the deck, but no file defines it.")


def local_modules(anim: Path, py: Path, seen: set | None = None) -> set:
    """`py` and every module in the animations folder it imports, directly or not."""
    seen = set() if seen is None else seen
    if py in seen or not py.exists():
        return seen
    seen.add(py)
    try:
        tree = ast.parse(py.read_text(errors="replace"), filename=str(py))
    except SyntaxError:
        return seen                     # Manim will report it properly
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module]
        for n in names:
            local_modules(anim, anim / f"{n.split('.')[0]}.py", seen)
    return seen


def _versions() -> str:
    out = [f"beamanim={__version__}"]
    for pkg in ("manim",):
        try:
            out.append(f"{pkg}={metadata.version(pkg)}")
        except metadata.PackageNotFoundError:
            pass
    return "|".join(out)


def fingerprint(p: Project, scene, src, quality, w, h, box, theme) -> str:
    """Everything a render depends on, hashed. Content-based, so it is immune to
    clock skew, git checkouts and edits saved while Manim is running."""
    d = hashlib.sha256()
    d.update(f"{scene}|{quality}|{w}x{h}|{box['h_pt']:.3f}|{render_flags(p)}".encode())
    d.update(f"|{_versions()}|{render_context(p, box, theme)}".encode())
    for f in sorted(local_modules(p.animations, src)) + list(p.macros):
        d.update(f"|{f.name}|".encode())
        d.update(f.read_bytes() if f.exists() else b"")
    return d.hexdigest()


def resolution(height, w_pt, h_pt):
    """Pixel size with the box's aspect ratio (even numbers, for the encoder)."""
    width = max(2, round(height * w_pt / h_pt / 2) * 2)
    return width, height


def math_font(p: Project, theme) -> str:
    if p.math != "auto":
        return p.math
    return "sans" if theme.get("math") == "sf" else "serif"


def render_context(p: Project, box, theme, **extra) -> str:
    ctx = {"box_pt": round(box["h_pt"], 3), "theme": theme, "preamble": p.preamble,
           "math": math_font(p, theme),
           "macros": [m.as_posix() for m in p.macros], "upto": 0, "at": 1.0}
    ctx.update(extra)
    return json.dumps(ctx)


def manim_env(p: Project, ctx: str) -> dict:
    path = os.pathsep.join(x for x in (str(p.animations), os.environ.get("PYTHONPATH")) if x)
    # COLUMNS: wide enough that Rich doesn't wrap error messages mid-line
    return dict(latex_env(p), BEAMANIM_RENDER=ctx, PYTHONPATH=path, COLUMNS="160")


_BOX = re.compile(r"[\u2500-\u257f]")        # Rich's box-drawing characters


def manim_error(log: str, anim: Path) -> str:
    """The useful part of a Manim traceback: where in the scene code, and what."""
    lines = [_BOX.sub(" ", l).strip() for l in log.splitlines()]
    lines = [l for l in lines if l]
    where = [l for l in lines if str(anim) in l and re.search(r"\.py:\d+", l)][-2:]
    what = [l for l in lines if re.match(r"^[\w.]*(Error|Exception)\b.*:", l)]
    latex = []
    for i, l in enumerate(lines):                      # Manim's own LaTeX report
        if "LaTeX compilation error:" in l:
            msg = l[l.index("LaTeX compilation error:"):]
            ctx = [x for x in lines[i + 1:i + 4] if x.startswith("->")]
            latex += [re.sub(r"\s+\S+\.py:\d+$", "", msg)] + \
                [re.sub(r"\\special\{dvisvgm:raw[^}]*\}", "", c) for c in ctx[:1]]
    out = where + (latex[:3] if latex else []) + (what[-1:] if what else lines[-3:])
    return "\n".join(f"  {l}" for l in out)


def meta_path(p: Project, scene: str) -> Path:
    return p.manim_work / f"{scene}.json"


def load_meta(p: Project, scene: str) -> dict | None:
    f = meta_path(p, scene)
    try:
        meta = json.loads(f.read_text())
    except (OSError, ValueError):
        return None
    if all((p.manim_work / s["file"]).exists() for s in meta.get("steps", [])):
        return meta
    return None


def render_scene(p: Project, scene, quality, box, theme, force):
    """Render if stale. Returns (meta, rendered_now)."""
    src = find_scene_file(p, scene)
    w, h = resolution(p.height(quality), box["w_pt"], box["h_pt"])
    stamp = fingerprint(p, scene, src, quality, w, h, box, theme)   # taken *before* rendering
    meta = load_meta(p, scene)
    if meta and meta.get("fingerprint") == stamp and not force:
        return meta, False
    print(f"  rendering {scene} at {w}x{h} ...", flush=True)
    t = time.time()
    media = p.manim_work / "media" / scene
    meta_path(p, scene).unlink(missing_ok=True)       # a failed render must not look fresh
    shutil.rmtree(media / "videos", ignore_errors=True)
    media.mkdir(parents=True, exist_ok=True)
    # own media dir per scene: scenes render in parallel, and two Manim runs
    # sharing one LaTeX cache crash each other
    try:
        run([sys.executable, "-m", "manim", "render", "--quality", quality,
             "--resolution", f"{w},{h}", *render_flags(p),
             "--media_dir", media.relative_to(p.manim_work).as_posix(), src, scene],
            cwd=p.manim_work, env=manim_env(p, render_context(p, box, theme)))
    except BuildError as e:
        log = p.manim_work / f"{scene}.log"
        log.write_text(e.detail, errors="replace")
        raise BuildError(f"{scene}: Manim failed", manim_error(e.detail, p.animations)
                         + f"\n(full log: {log})") from None
    index = sorted(media.rglob(f"sections/{scene}.json"), key=lambda f: f.stat().st_mtime)
    if not index:
        raise BuildError(f"{scene}: Manim wrote no sections", "")
    sections = json.loads(index[-1].read_text())
    if not sections:
        raise BuildError(f"{scene}: the scene has no animations", "")
    steps = [{"file": (index[-1].parent / s["video"]).relative_to(p.manim_work).as_posix(),
              "loop": s.get("type") == LOOP,
              "duration": float(s.get("duration") or 0)} for s in sections]
    meta = {"scene": scene, "fingerprint": stamp, "size": [w, h], "steps": steps}
    meta_path(p, scene).write_text(json.dumps(meta, indent=1))
    print(f"  rendered {scene} ({len(steps)} steps) in {time.time() - t:.0f}s", flush=True)
    return meta, True


# ---------------------------------------------------------------------- stills
def make_stills(p: Project, scene, meta, theme):
    """One still per step (= end of each step's video) + the step count for LaTeX."""
    p.stills.mkdir(parents=True, exist_ok=True)
    fix = T.background_fix(theme["background"])
    for k, s in enumerate(meta["steps"], start=1):
        run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.5",
             "-i", p.manim_work / s["file"], "-vf", fix,
             "-update", "1", p.stills / f"{scene}-{k}.png"])
    for old in p.stills.glob(f"{scene}-*.png"):         # steps that no longer exist
        tail = old.stem[len(scene) + 1:]
        if tail.isdigit() and int(tail) > len(meta["steps"]):
            old.unlink()
    (p.stills / f"{scene}.steps").write_text(f"\\manimslidesteps{{{len(meta['steps'])}}}\n")


def stills_ready(p: Project, scene, meta, since):
    """True if this scene's stills exist, are current, and predate `since`
    (so the LaTeX run that just happened already used them)."""
    steps_f = p.stills / f"{scene}.steps"
    if not steps_f.exists() or steps_f.stat().st_mtime < meta_path(p, scene).stat().st_mtime:
        return False
    n = len(meta["steps"])
    return (steps_f.read_text().strip() == f"\\manimslidesteps{{{n}}}"
            and all((p.stills / f"{scene}-{k}.png").exists() for k in range(1, n + 1))
            and steps_f.stat().st_mtime < since)


# ---------------------------------------------------------------------- presenter
def render_pages(p: Project):
    pages = p.present / "pages"
    tmp = p.present / "pages.new"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    info = run(["pdfinfo", p.pdf]).stdout
    n = int(re.search(r"Pages:\s+(\d+)", info).group(1))
    title = re.search(r"^Title:\s*(.+)$", info, re.M)
    # rasterising is the slow part of a LaTeX-only rebuild: split across cores
    jobs = max(1, min(n, os.cpu_count() or 4))
    chunks = [(i * n // jobs + 1, (i + 1) * n // jobs) for i in range(jobs)]
    try:
        procs = [subprocess.Popen(["pdftoppm", "-png", "-f", str(a), "-l", str(b),
                                   "-scale-to-x", str(p.page_width), "-scale-to-y", "-1",
                                   str(p.pdf), str(tmp / "p")])
                 for a, b in chunks if a <= b]
    except FileNotFoundError:
        raise BuildError("pdftoppm not found", "Run `beamanim doctor`.") from None
    if any(pr.wait() for pr in procs):
        raise BuildError("pdftoppm failed", "")
    # pdftoppm zero-pads page numbers by total page count only when it sees all
    # pages; normalise names to p-<n>.png
    for f in tmp.glob("p-*.png"):
        f.rename(tmp / f"p-{int(f.stem.split('-')[1])}.png")
    shutil.rmtree(pages, ignore_errors=True)
    tmp.rename(pages)
    files = sorted(pages.glob("p-*.png"), key=lambda f: int(f.stem.split("-")[1]))
    return [f"pages/{f.name}" for f in files], (title.group(1).strip() if title else "")


def copy_videos(p: Project, scene, meta):
    dst = p.present / "media" / scene
    dst.mkdir(parents=True, exist_ok=True)
    out = []
    for s in meta["steps"]:
        src = p.manim_work / s["file"]
        # name by the bytes, so a browser never shows a stale cached video
        name = hashlib.sha1(src.read_bytes()).hexdigest()[:16] + ".mp4"
        if not (dst / name).exists():
            shutil.copy2(src, dst / name)
        out.append({"src": f"media/{scene}/{name}", "loop": s["loop"]})
    keep = {Path(o["src"]).name for o in out}
    for old in dst.glob("*.mp4"):
        if old.name not in keep:
            old.unlink()
    return out


def write_presenter(p: Project, pages, markers, scenes, theme, title=""):
    version = str(int(time.time() * 1000))
    overlays = {}
    for m in markers:
        overlays.setdefault(m["page"], []).append(
            {k: m[k] for k in ("scene", "step", "left", "top", "width", "height")})
    aspect = 16 / 9
    if markers:
        aspect = markers[0]["w_pt"] / markers[0]["h_pt"] * markers[0]["height"] \
            / markers[0]["width"]
    elif pages:
        from PIL import Image
        with Image.open(p.present / pages[0]) as im:
            aspect = im.width / im.height
    deck = {"version": version, "title": title or p.jobname, "aspect": aspect,
            "background": "#" + theme["background"], "pages": pages,
            "overlays": overlays, "scenes": scenes}
    html = (PKG / "player.html").read_text(encoding="utf-8")
    html = html.replace("/*__DECK__*/null", json.dumps(deck))
    (p.present / "index.html").write_text(html, encoding="utf-8")
    (p.present / "deck.json").write_text(json.dumps(deck, indent=1))
    (p.present / "version.txt").write_text(version)


# ---------------------------------------------------------------------- build
def build(p: Project, quality="h", force=False, log=print):
    """One build at a time per project: watch, storyboard and build share the
    build folder, and two Manim runs writing the same LaTeX cache crash each other."""
    with file_lock(p.build / ".lock"):
        return _build(p, quality, force, log)


def _build(p: Project, quality, force, log):
    t0 = time.time()
    latex(p)
    markers = read_markers(p)
    theme = T.read(p.theme_file)
    boxes = {}
    for m in markers:
        boxes.setdefault(m["scene"], m)          # first use sets the shape

    rerun = False
    metas = {}
    p.manim_work.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=p.jobs) as pool:      # scenes render in parallel
        jobs = {scene: pool.submit(render_scene, p, scene, quality, box, theme, force)
                for scene, box in boxes.items()}
    errors = []
    for scene, job in jobs.items():
        try:
            meta, rendered = job.result()
        except BuildError as e:
            errors.append(e)
            continue
        metas[scene] = meta
        if rendered or not stills_ready(p, scene, meta, since=t0):
            make_stills(p, scene, meta, theme)
            rerun = True
    if errors:
        if len(errors) == 1:
            raise errors[0]
        raise BuildError(f"{len(errors)} scenes failed", "\n\n".join(map(str, errors)))

    if rerun:                                    # PDF must pick up new stills/steps
        latex(p)
        markers = read_markers(p)

    p.present.mkdir(parents=True, exist_ok=True)
    pages, title = render_pages(p)
    scenes = {s: copy_videos(p, s, meta) for s, meta in metas.items()}
    media = p.present / "media"
    if media.exists():
        for d in media.iterdir():
            if d.is_dir() and d.name not in scenes:
                shutil.rmtree(d)
    write_presenter(p, pages, markers, scenes, theme, title)
    log(f"  built {len(pages)} pages in {time.time() - t0:.1f}s")
    return pages

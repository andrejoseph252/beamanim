"""beamanim tests. Fast by default (a few seconds, real LaTeX but no Manim);
`pytest -m slow` (or `make test SLOW=1`) also renders a project end to end."""
from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from beamanim import build as B
from beamanim import check as C
from beamanim import config, theme
from beamanim.cli import main as cli_main
from beamanim.common import file_lock

ENGINES = [e for e in config.ENGINES if shutil.which(e)]
HAVE_LATEX = shutil.which("pdflatex") is not None
HAVE_TOOLCHAIN = HAVE_LATEX and all(shutil.which(t) for t in ("latex", "dvisvgm", "ffmpeg",
                                                                 "pdftoppm", "pdfinfo"))
needs_latex = pytest.mark.skipif(not HAVE_LATEX, reason="no LaTeX installed")
needs_toolchain = pytest.mark.skipif(not HAVE_TOOLCHAIN,
                                     reason="needs LaTeX, dvisvgm, ffmpeg and poppler")


def run_cli(*args, cwd: Path) -> int:
    old = Path.cwd()
    try:
        import os
        os.chdir(cwd)
        cli_main(list(args))
    except SystemExit as e:
        return int(e.code or 0)
    finally:
        os.chdir(old)
    return 0


@pytest.fixture
def project(tmp_path):
    """A fresh `beamanim init` project."""
    assert run_cli("init", "talk", cwd=tmp_path) == 0
    return config.from_file(tmp_path / "talk" / config.CONFIG_NAME)


# ------------------------------------------------------------------ config + init
def test_init_creates_a_working_project(project):
    root = project.root
    for f in ("beamanim.toml", ".gitignore", "slides/deck.tex", "slides/macros.tex",
              "animations/scenes.py"):
        assert (root / f).is_file(), f
    assert project.deck == root / "slides" / "deck.tex"
    assert project.macros == [root / "slides" / "macros.tex"]
    assert project.math == "auto"


def test_init_keeps_existing_files(project, capsys):
    deck = project.root / "slides" / "deck.tex"
    deck.write_text("mine")
    (project.root / config.CONFIG_NAME).rename(project.root / "old.toml")
    assert run_cli("init", ".", cwd=project.root) == 0
    assert deck.read_text() == "mine"
    assert "kept" in capsys.readouterr().out


def test_config_found_from_a_subfolder(project):
    p = config.load(project.animations)
    assert p.root == project.root


def test_config_errors(project):
    cfg = project.root / config.CONFIG_NAME
    text = cfg.read_text()
    cfg.write_text(text + "\ntypo = 1\n")
    with pytest.raises(config.ConfigError, match="unknown setting"):
        config.from_file(cfg)
    cfg.write_text(text.replace('engine = "pdflatex"', 'engine = "context"'))
    with pytest.raises(config.ConfigError, match="engine"):
        config.from_file(cfg)
    cfg.write_text(text.replace("slides/deck.tex", "slides/nope.tex"))
    with pytest.raises(config.ConfigError, match="not found"):
        config.from_file(cfg)


def test_engine_override(project):
    cfg = project.root / config.CONFIG_NAME
    assert config.from_file(cfg, engine="xelatex").engine == "xelatex"


# ------------------------------------------------------------------ markers + sizes
def test_read_markers(project):
    pw, ph = 29834876, 16782118                       # 16:9 Beamer page in sp
    project.build.mkdir()
    project.markers_file.write_text(
        f"Scene 1 7 100 200 3000 2000 {pw} {ph}\n"
        "garbage line\n"
        f"Scene 2 8 100 200 3000 2000 {pw} {ph}\n")
    ms = B.read_markers(project)
    assert [(m["scene"], m["step"], m["page"]) for m in ms] == [("Scene", 1, 7), ("Scene", 2, 8)]
    m = ms[0]
    assert m["left"] == pytest.approx(100 / pw)
    assert m["top"] == pytest.approx(1 - (200 + 2000) / ph)     # TeX y is from the bottom
    assert m["w_pt"] == pytest.approx(3000 / 65536)


def test_resolution_even_and_shaped():
    w, h = B.resolution(480, 300.0, 200.0)
    assert h == 480 and w % 2 == 0 and abs(w / h - 1.5) < 0.01


# ------------------------------------------------------------------ theme
def test_theme_defaults_and_parse(tmp_path):
    assert theme.read(tmp_path / "missing")["structure"] == theme.DEFAULT["structure"]
    f = tmp_path / "t.mstheme"
    f.write_text("text ffffff\nbackground 262626\nfamily rm\nmath rm\nsize 10.95\nbogus 1\n")
    t = theme.read(f)
    assert (t["text"], t["background"], t["family"], t["math"], t["size"]) == \
        ("FFFFFF", "262626", "rm", "rm", "10.95")
    assert "bogus" not in t


def test_background_fix_white_and_dark():
    assert "gte(val,249)" in theme.background_fix("FFFFFF")
    assert "between(val,34,42),38" in theme.background_fix("262626")


# ------------------------------------------------------------------ fingerprints
@pytest.fixture
def anim(project):
    a = project.animations
    (a / "scenes.py").write_text("import numpy as np\nfrom helpers import f\nclass S: pass\n")
    (a / "helpers.py").write_text("import style\ndef f(): return 1\n")
    (a / "style.py").write_text("X = 1\n")
    (a / "unrelated.py").write_text("Y = 2\n")
    return project


BOX = {"h_pt": 200.0, "w_pt": 300.0}


def fp(p, quality="l", w=720, h=480, box=BOX, th=None):
    return B.fingerprint(p, "S", p.animations / "scenes.py", quality, w, h, box,
                         th or dict(theme.DEFAULT))


def test_local_modules_follow_imports(anim):
    names = {f.name for f in B.local_modules(anim.animations, anim.animations / "scenes.py")}
    assert names == {"scenes.py", "helpers.py", "style.py"}       # not numpy, not unrelated


def test_fingerprint_tracks_dependencies(anim):
    a = anim.animations
    base = fp(anim)
    assert fp(anim) == base                                       # deterministic
    (a / "unrelated.py").write_text("Y = 3\n")
    assert fp(anim) == base                                       # not imported: no re-render
    (a / "style.py").write_text("X = 2\n")                        # imported indirectly
    assert fp(anim) != base
    base = fp(anim)
    anim.macros[0].write_text(r"\newcommand{\R}{\mathbf{R}}")
    assert fp(anim) != base


def test_fingerprint_tracks_box_quality_theme_math(anim):
    base = fp(anim)
    assert fp(anim, quality="h") != base
    assert fp(anim, w=722) != base
    assert fp(anim, box={"h_pt": 201.0, "w_pt": 300.0}) != base
    assert fp(anim, th=dict(theme.DEFAULT, alert="CC0000")) != base
    anim.math = "serif"
    assert fp(anim) != base


# ------------------------------------------------------------------ lock + check
def test_file_lock_is_exclusive(tmp_path):
    lock, order = tmp_path / ".lock", []

    def worker(name):
        with file_lock(lock):
            order.append(name + "+")
            time.sleep(0.2)
            order.append(name + "-")

    ts = [threading.Thread(target=worker, args=(n,)) for n in "ab"]
    for t in ts:
        t.start()
        time.sleep(0.05)
    for t in ts:
        t.join()
    assert order in (["a+", "a-", "b+", "b-"], ["b+", "b-", "a+", "a-"])


def _picture(shift=0):
    im = Image.new("RGB", (400, 300), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((100 + shift, 80, 260 + shift, 220), outline=(50, 50, 180), width=4)
    d.line((40 + shift, 150, 360 + shift, 150), fill=(0, 120, 0), width=3)
    return im


def test_check_metric_accepts_same_rejects_moved():
    a = _picture()
    assert C.differing(a, a.copy()) == 0
    assert C.differing(a, a.resize((800, 600)).resize((400, 300))) < C.TOL_PAGE  # resampling
    assert C.differing(a, _picture(shift=8)) > C.TOL_PAGE


# ------------------------------------------------------------------ LaTeX side
@needs_latex
@pytest.mark.parametrize("engine", ENGINES or ["pdflatex"])
def test_latex_records_boxes_and_theme(project, engine):
    if not shutil.which(engine):
        pytest.skip(f"{engine} not installed")
    project.engine = engine
    B.latex(project)
    ms = B.read_markers(project)
    assert {m["scene"] for m in ms} == {"RiemannSum"}
    m = ms[0]
    assert 0 < m["left"] < 1 and 0 < m["top"] < 1 and m["w_pt"] > 0 and m["h_pt"] > 0
    t = theme.read(project.theme_file)
    # Madrid: blue structure, sans text and maths, 11pt (10.95)
    assert t["structure"] in ("3333B2", "3333B3") and t["family"] == "sf" and t["math"] == "sf"
    assert float(t["size"]) == pytest.approx(10.95)


@needs_latex
def test_box_is_the_same_before_and_after_the_still(project):
    """The placeholder and the still must give the identical box, or the first
    build's fingerprint would never match again (and every build re-renders)."""
    B.latex(project)
    before = [(m["w_pt"], m["h_pt"]) for m in B.read_markers(project)]
    project.stills.mkdir(parents=True)
    w, h = B.resolution(480, before[0][0], before[0][1])
    Image.new("RGB", (w, h), "white").save(project.stills / "RiemannSum-1.png")
    B.latex(project)
    after = [(m["w_pt"], m["h_pt"]) for m in B.read_markers(project)]
    assert before[0] == after[0]


@needs_latex
def test_latex_error_is_short(project):
    project.deck.write_text(project.deck.read_text().replace(r"\titlepage", r"\titlepagez"))
    with pytest.raises(B.BuildError) as e:
        B.latex(project)
    assert "Undefined control sequence" in e.value.detail
    assert len(e.value.detail.splitlines()) < 15


def test_manim_error_extract(tmp_path):
    anim = tmp_path / "animations"
    log = (f"│ {anim}/scenes.py:12 in construct │\n"
           "  ERROR    LaTeX compilation error: Undefined control sequence.   "
           "tex_file_writing.py:320\n"
           r"           -> \special{dvisvgm:raw <g id='u'>}\nope x\special{dvisvgm:raw </g>}" "\n"
           "ValueError: latex error converting to dvi.\n")
    out = B.manim_error(log, anim)
    assert "scenes.py:12" in out and "Undefined control sequence" in out
    assert r"-> \nope x" in out and "ValueError" in out


# ------------------------------------------------------------------ end to end
@pytest.mark.slow
@needs_toolchain
def test_build_check_preview_end_to_end(project, capsys):
    root = project.root
    assert run_cli("build", "--draft", cwd=root) == 0
    out = capsys.readouterr().out
    assert "rendered RiemannSum (3 steps)" in out
    assert run_cli("build", "--draft", cwd=root) == 0               # nothing to re-render
    assert "rendering" not in capsys.readouterr().out
    assert run_cli("check", cwd=root) == 0
    assert "all seamless" in capsys.readouterr().out
    assert run_cli("preview", "RiemannSum", "2", cwd=root) == 0
    assert (root / "build" / "preview-RiemannSum-2.png").exists()
    assert run_cli("export", cwd=root) == 0
    assert (root / "build" / "deck-presentation.zip").exists()


@pytest.mark.slow
@needs_toolchain
def test_runs_with_plain_manim_too(project):
    """A scene file also renders with plain `manim` (theme from the last build)."""
    r = subprocess.run([sys.executable, "-m", "manim", "render", "-s", "-ql", "--disable_caching",
                        "animations/scenes.py", "RiemannSum"], cwd=project.root,
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]

"""Preview: the picture at the end of step k of a scene, in seconds (no video).

    beamanim preview Intro 2          -> build/preview-Intro-2.png
    beamanim preview Intro 1 3 5      several steps, side by side
    beamanim preview Intro 3@0.5      half way through step 3 (Shot scenes)

Renders only the last frame (manim -s), stopping the scene after step k, at
the box shape the last LaTeX run recorded for the scene. For iterating on
layout before a build.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from . import theme as T
from .build import (
    BuildError,
    find_scene_file,
    latex,
    manim_env,
    read_markers,
    render_context,
    resolution,
)
from .config import Project


def _box(p: Project, scene: str):
    for attempt in range(2):
        for m in read_markers(p):
            if m["scene"] == scene:
                return m
        if attempt == 0:
            latex(p)                 # never built, or the deck changed: record the boxes
    raise BuildError(f"\\manimslide{{{scene}}} is not used in the deck",
                     "preview renders a scene at the shape of its box on the slide.")


def still(p: Project, scene: str, spec: str, box, theme, tmp: str) -> Path:
    k, _, at = spec.partition("@")
    if not k.isdigit() or int(k) < 1:
        raise BuildError(f"bad step {spec!r}", "use a step number like 3, or 3@0.5")
    w, h = resolution(p.draft_height, box["w_pt"], box["h_pt"])
    ctx = render_context(p, box, theme, upto=int(k), at=float(at or 1))
    name = spec.replace("@", "at").replace(".", "p")     # a '.' would read as an extension
    r = subprocess.run([sys.executable, "-m", "manim", "render", "-s", "--quality", "l",
                        "--resolution", f"{w},{h}", "--disable_caching", "--media_dir", tmp,
                        "-o", f"{scene}-{name}", str(find_scene_file(p, scene)), scene],
                       cwd=tmp, env=manim_env(p, ctx), capture_output=True, text=True)
    pngs = list(Path(tmp).rglob(f"{scene}-{name}*.png"))
    if r.returncode != 0 or not pngs:
        raise BuildError(f"preview of {scene} step {spec} failed",
                         (r.stdout + r.stderr)[-3000:])
    return pngs[0]


def preview(p: Project, scene: str, steps: list[str]) -> Path:
    box = _box(p, scene)
    theme = T.read(p.theme_file)
    with tempfile.TemporaryDirectory() as tmp:
        ims = [Image.open(still(p, scene, k, box, theme, tmp)).convert("RGB") for k in steps]
    gap = 8
    sheet = Image.new("RGB", (sum(i.width for i in ims) + gap * (len(ims) - 1), ims[0].height),
                      (200, 200, 200))
    x = 0
    for im in ims:
        sheet.paste(im, (x, 0))
        x += im.width + gap
    out = p.build / f"preview-{scene}-{'-'.join(steps).replace('@', 'at')}.png"
    sheet.save(out)
    return out

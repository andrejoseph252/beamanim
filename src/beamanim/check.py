"""Check the last build: does every animation hand over seamlessly to its slide?

For every animated overlay (page, scene, step) it verifies that
  1. the presenter has that step's video, and it is the current render
     (same bytes as the render, so no stale copy is played);
  2. the video's last frame matches the step's still, which the PDF uses;
  3. the still sits on the PDF page where the video will be drawn: the page,
     cropped to the recorded box, matches the video's last frame.
So when a step ends, the video can be swapped for the page with no visible jump.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from . import theme as T
from .build import load_meta
from .config import Project

# video end vs still: the still is cut from the same video, so they agree almost
# exactly (mean absolute difference, 0..255).
TOL_STILL = 3.0
# video end vs page: the share of pixels that clearly differ after a slight blur
# (the page goes through the PDF and another rasteriser). Calibrated on a real
# deck: correct overlays <= 1.1 %; a box 1 % off >= 3.5 %; a box 2 % too big
# >= 5.5 %; a different step >= 12 % (unless two steps end on near-identical
# pictures, which is then also visually seamless).
TOL_PAGE = 2.5


def last_frame(video: Path, tmp: Path, fix: str) -> Image.Image:
    out = tmp / (hashlib.sha1(str(video).encode()).hexdigest()[:12] + ".png")
    if not out.exists():
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.5", "-i", str(video),
                        "-vf", fix, "-update", "1", str(out)], check=True)
    return Image.open(out).convert("RGB")


def diff(a: Image.Image, b: Image.Image) -> float:
    """Mean absolute difference, 0..255."""
    if a.size != b.size:
        b = b.resize(a.size, Image.LANCZOS)
    return float(np.abs(np.asarray(a, np.float32) - np.asarray(b, np.float32)).mean())


def differing(a: Image.Image, b: Image.Image, level=60, blur=1.2) -> float:
    """Percentage of pixels that differ by more than `level` in some channel,
    after a slight blur (absorbs antialiasing and resampling)."""
    b = b.resize(a.size, Image.LANCZOS)
    A = np.asarray(a.filter(ImageFilter.GaussianBlur(blur)), np.float32)
    Bm = np.asarray(b.filter(ImageFilter.GaussianBlur(blur)), np.float32)
    return float(100 * (np.abs(A - Bm).max(axis=2) > level).mean())


def check(p: Project, verbose=False) -> int:
    """Print the findings; return the number of problems (-1: nothing built)."""
    deck_f = p.present / "deck.json"
    if not deck_f.exists():
        print("Nothing built yet: run `beamanim build --draft` first.")
        return -1
    deck = json.loads(deck_f.read_text())
    fix = T.background_fix(T.read(p.theme_file)["background"])
    problems, checked = [], 0

    def fail(where, msg):
        problems.append(f"{where}: {msg}")
        print(f"  !! {where}: {msg}")

    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for page, overlays in sorted(deck["overlays"].items(), key=lambda kv: int(kv[0])):
            page_img = None
            for ov in overlays:
                scene, step = ov["scene"], ov["step"]
                where = f"page {page} {scene} step {step}"
                segs = deck["scenes"].get(scene)
                if not segs or step > len(segs):
                    fail(where, "no video for this step in the presenter")
                    continue
                video = p.present / segs[step - 1]["src"]
                if not video.exists():
                    fail(where, f"missing {video}")
                    continue
                # 1. the presenter's copy is the current render
                meta = load_meta(p, scene)
                src = p.manim_work / meta["steps"][step - 1]["file"] if meta else None
                if src is None or not src.exists() or src.read_bytes() != video.read_bytes():
                    fail(where, "presenter video differs from the current render (stale)")
                    continue
                end = last_frame(video, tmp, fix)
                # 2. video end == still
                still_f = p.stills / f"{scene}-{step}.png"
                if not still_f.exists():
                    fail(where, "missing still")
                    continue
                d_still = diff(end, Image.open(still_f).convert("RGB"))
                # 3. still == what the page shows inside the box
                if page_img is None:
                    page_img = Image.open(p.present / deck["pages"][int(page) - 1]).convert("RGB")
                W, H = page_img.size
                box = (round(ov["left"] * W), round(ov["top"] * H),
                       round((ov["left"] + ov["width"]) * W), round((ov["top"] + ov["height"]) * H))
                d_page = differing(end, page_img.crop(box))
                checked += 1
                if d_still > TOL_STILL or d_page > TOL_PAGE:
                    what = []
                    if d_still > TOL_STILL:
                        what.append(f"video end vs still differ by {d_still:.1f}")
                    if d_page > TOL_PAGE:
                        what.append(f"video end vs PDF page: {d_page:.1f}% of pixels differ "
                                    "(stale PDF, or the box moved)")
                    fail(where, "; ".join(what))
                elif verbose:
                    print(f"  ok {where}: still {d_still:.2f}, page {d_page:.2f}% differ")

    print(f"\nchecked {checked} animated overlays: "
          + ("all seamless." if not problems else f"{len(problems)} problem(s)."))
    return len(problems)

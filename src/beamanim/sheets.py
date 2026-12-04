"""Contact sheets for reviewing a deck's animations at a glance.

storyboard: every step of each animated frame as the slide will look (the end
            of each step, with its LaTeX captions), tiled on one sheet. For
            iterating on looks before watching any video.
filmstrip:  frames sampled through each step's video. For checking *motion*
            (jumps, snaps, flicker) once the storyboard looks right.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .build import BuildError, build, load_meta, read_markers
from .config import Project


def font(size):
    for f in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf",
              "DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()


# ------------------------------------------------------------------ storyboard
def _storyboard_sheet(p: Project, scene, pages, cols=3, tile_w=900) -> Path:
    tiles = [Image.open(p.present / "pages" / f"p-{pg}.png").convert("RGB") for _, pg in pages]
    h = round(tile_w * tiles[0].height / tiles[0].width)
    gap, head = 14, 34
    rows = (len(tiles) + cols - 1) // cols
    out = Image.new("RGB", (cols * tile_w + (cols + 1) * gap,
                            rows * (h + head) + (rows + 1) * gap), (235, 235, 235))
    d = ImageDraw.Draw(out)
    for i, ((step, page), t) in enumerate(zip(pages, tiles)):
        x = gap + (i % cols) * (tile_w + gap)
        y = gap + (i // cols) * (h + head + gap)
        d.text((x + 4, y + 6), f"step {step}   (page {page})", fill=(60, 60, 60), font=font(22))
        out.paste(t.resize((tile_w, h), Image.LANCZOS), (x, y + head))
    path = p.build / f"storyboard-{scene}.png"
    out.save(path)
    return path


def storyboard(p: Project, scenes: list[str] | None = None) -> list[Path]:
    """Draft build, then one sheet per animated scene."""
    build(p, "l")
    by_scene = {}
    for m in read_markers(p):
        by_scene.setdefault(m["scene"], {})[m["page"]] = m["step"]
    if scenes:
        missing = [s for s in scenes if s not in by_scene]
        if missing:
            raise BuildError(f"not in the deck: {', '.join(missing)}",
                             f"animated scenes: {', '.join(by_scene) or 'none'}")
    out = []
    for scene, pages in by_scene.items():
        if scenes and scene not in scenes:
            continue
        ordered = sorted(((s, pg) for pg, s in pages.items()), key=lambda t: t[1])
        out.append(_storyboard_sheet(p, scene, ordered))
    return out


# ------------------------------------------------------------------ filmstrip
def built_scenes(p: Project) -> list[str]:
    return sorted(f.stem for f in p.manim_work.glob("*.json") if load_meta(p, f.stem))


def _frames(video: Path, every: float, tile_w: int, out: Path):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf",
                    f"fps=1/{every},scale={tile_w}:-1", str(out / "f-%04d.png")], check=True)
    return sorted(out.glob("f-*.png"))


def filmstrip(p: Project, scene: str, steps: set[int] | None = None, every=0.4,
              cols=6, tile_w=420) -> Path:
    """Frames every `every` seconds through each step of the last build's videos."""
    meta = load_meta(p, scene)
    if meta is None:
        have = ", ".join(built_scenes(p)) or "none yet"
        raise BuildError(f"no rendered video for {scene}",
                         f"Scenes in the last build: {have}. Run `beamanim build --draft`.")
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for k, s in enumerate(meta["steps"], 1):
            if steps and k not in steps:
                continue
            d = Path(tmp) / str(k)
            d.mkdir()
            rows.append((k, [Image.open(f).convert("RGB") for f in
                             _frames(p.manim_work / s["file"], every, tile_w, d)]))
    rows = [(k, imgs) for k, imgs in rows if imgs]
    if not rows:
        raise BuildError(f"no frames for {scene}", "check the step numbers")
    th = rows[0][1][0].height
    gap, head = 6, 28
    nrow = sum((len(imgs) + cols - 1) // cols for _, imgs in rows)
    sheet = Image.new("RGB", (cols * (tile_w + gap) + gap,
                              nrow * (th + gap) + len(rows) * head + gap), (225, 225, 225))
    d = ImageDraw.Draw(sheet)
    y = gap
    for k, imgs in rows:
        d.text((gap, y + 4), f"step {k}  ({len(imgs)} frames, every {every}s)",
               fill=(40, 40, 40), font=font(18))
        y += head
        for i, im in enumerate(imgs):
            x = gap + (i % cols) * (tile_w + gap)
            sheet.paste(im, (x, y))
            d.text((x + 4, y + 2), f"{i * every:.1f}s", fill=(150, 150, 150), font=font(13))
            if i % cols == cols - 1 or i == len(imgs) - 1:
                y += th + gap
    path = p.build / f"filmstrip-{scene}.png"
    sheet.save(path)
    return path

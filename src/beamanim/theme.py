"""The Beamer theme, as `manimslide.sty` records it on every LaTeX run.

At \\begin{document} the package writes <jobname>.mstheme: the theme's colours
(text, background, structure, alerted and example text, frame title, block
title), the body font family and the base font size. Scenes then use the same
colours and sizes, so changing \\usecolortheme{...} recolours the animations too.
"""
from __future__ import annotations

from pathlib import Path

# Beamer's default theme, used before the first LaTeX run (and for missing keys)
DEFAULT = {
    "text": "000000",
    "background": "FFFFFF",
    "structure": "3333B3",
    "alert": "FF0000",
    "example": "008000",
    "title": "3333B3",
    "block": "3333B3",
    "family": "sf",
    "math": "sf",
    "size": "11",
}


def read(path: Path) -> dict:
    """<jobname>.mstheme -> {key: value}, with Beamer's defaults filled in."""
    out = dict(DEFAULT)
    if path.exists():
        for line in path.read_text(errors="replace").splitlines():
            key, _, val = line.strip().partition(" ")
            if key in DEFAULT and val:
                word = key in ("family", "math", "size")
                out[key] = val.strip() if word else val.strip().upper()
    return out


def rgb(hex6: str) -> tuple[int, int, int]:
    return tuple(int(hex6[i:i + 2], 16) for i in (0, 2, 4))


def background_fix(hex6: str) -> str:
    """ffmpeg filter: video encoding shifts flat colours by a few levels
    (white comes out as 253). Snap them back so a still sits seamlessly on the
    slide."""
    if hex6.upper() == "FFFFFF":
        return "lutrgb=" + ":".join(f"{c}='if(gte(val,249),255,val)'" for c in "rgb")
    parts = [f"{c}='if(between(val,{v - 4},{v + 4}),{v},val)'"
             for c, v in zip("rgb", rgb(hex6))]
    return "lutrgb=" + ":".join(parts)

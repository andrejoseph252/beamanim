"""The Manim side: what a scene imports.

    from beamanim import Slide, STRUCTURE, ALERT, BODY

    class Intro(Slide):
        def construct(self):
            ...                     # step 1
            self.next_slide()
            ...                     # step 2

Importing this module sets Manim up to match the slide the scene is shown on:
  * the frame has the aspect ratio of the scene's box on the slide;
  * the background, text colour and named colours come from the Beamer theme
    (TEXT, BACKGROUND, STRUCTURE, ALERT, EXAMPLE, TITLE, BLOCK, MUTED);
  * BODY, SMALL, FOOTNOTE, LARGE are Manim font sizes that come out the same
    size as the slide's \\normalsize, \\small, \\footnotesize, \\large;
  * Tex/MathTex use the deck's macros files, its text and maths font families
    (sans-serif maths, like Beamer's default) and any [manim] preamble.
`beamanim build` passes all of this in $BEAMANIM_RENDER. A scene run with plain
`manim` finds beamanim.toml from the working directory instead.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from manim import ManimColor, Scene, TexTemplate, VGroup, config, interpolate_color
from manim.scene.section import DefaultSectionType
from manim.utils.exceptions import EndSceneEarlyException

from . import theme as _theme
from .config import ConfigError, find_config, from_file

LOOP = "beamanim.loop"          # section type of a step that loops in the presenter


def _context() -> dict:
    ctx = {"box_pt": 0.0, "theme": dict(_theme.DEFAULT), "macros": [], "preamble": "",
           "math": "sans", "upto": 0, "at": 1.0}
    raw = os.environ.get("BEAMANIM_RENDER")
    if raw:
        ctx.update(json.loads(raw))
        return ctx
    cfg = find_config()                     # run by plain `manim`
    if cfg is not None:
        try:
            p = from_file(cfg)
        except ConfigError:
            return ctx
        th = _theme.read(p.theme_file)
        math = p.math if p.math != "auto" else ("sans" if th["math"] == "sf" else "serif")
        ctx.update(theme=th, preamble=p.preamble, math=math,
                   macros=[m.as_posix() for m in p.macros])
    return ctx


CTX = _context()

# beamanim's LaTeX packages (beamanim-sansmath) for Manim's own LaTeX runs
_TEX_DIR = str(Path(__file__).resolve().parent / "tex")
if _TEX_DIR not in os.environ.get("TEXINPUTS", ""):
    os.environ["TEXINPUTS"] = os.pathsep.join([_TEX_DIR, os.environ.get("TEXINPUTS", "")])
THEME = CTX["theme"]


def _color(key: str) -> ManimColor:
    return ManimColor("#" + THEME[key])


TEXT = _color("text")
BACKGROUND = _color("background")
STRUCTURE = _color("structure")
ALERT = _color("alert")
EXAMPLE = _color("example")
TITLE = _color("title")
BLOCK = _color("block")
MUTED = interpolate_color(TEXT, BACKGROUND, 0.48)       # grey on white

config.background_color = BACKGROUND

# ---- frame shape: beamanim renders at the box's aspect ratio. Manim keeps
# frame_width = 14.22 whatever the pixel shape, which would squash the picture;
# keep the height at 8 units and let the width follow.
config.frame_width = config.frame_height * config.pixel_width / config.pixel_height
FRAME_W, FRAME_H = config.frame_width, config.frame_height


# ---- font sizes: the box is FRAME_H units tall and box_pt TeX points tall.
# Manim's font_size f is f/48 * 0.0498 units per pt of a 10pt glyph.
def font_size(text_pt: float) -> float:
    """Manim font_size that renders like `text_pt` on the slide."""
    box = float(CTX["box_pt"] or 0)
    if not box:
        return 40 * text_pt / 11                         # no box known: a sensible size
    return 48 * FRAME_H / 0.0498132 / 10 * text_pt / box


TEXT_PT = float(THEME["size"])                          # \normalsize of the deck
BODY = font_size(TEXT_PT)
SMALL = BODY * 10 / 11
FOOTNOTE = BODY * 8 / 11
LARGE = BODY * 14.4 / 11

# ---- LaTeX: the same notation as the slides
_pre = [r"\usepackage{amsmath,amssymb}"]
if THEME["family"] == "sf":
    _pre.append(r"\renewcommand{\familydefault}{\sfdefault}")
if CTX["math"] == "sans":
    _pre.append(r"\usepackage{beamanim-sansmath}")
if CTX["preamble"]:
    _pre.append(CTX["preamble"])
_pre += [rf"\input{{{m}}}" for m in CTX["macros"]]
TEMPLATE = TexTemplate()
TEMPLATE.add_to_preamble("\n".join(_pre))
config.tex_template = TEMPLATE


def _apply_defaults():
    from manim import Line, MathTex, Tex, Text, VMobject

    for cls in (Tex, MathTex, Text, VMobject, Line):
        cls.set_default(color=TEXT)


_apply_defaults()


class Slide(Scene):
    """A scene in steps: each self.next_slide() ends a step, like \\pause.

    Step k becomes overlay k of the frame (its final picture in the PDF, its
    video in the presenter). next_slide(loop=True) makes the *next* step loop
    in the presenter until you advance. Every step must contain at least one
    animation or wait.
    """

    @property
    def step_number(self) -> int:
        """The step being built now (1-based)."""
        return getattr(self, "_beamanim_step", 1)

    def next_slide(self, loop: bool = False, **_ignored) -> None:
        # **_ignored: accept manim-slides' extra arguments, so scenes port as is
        k = self.step_number
        if CTX["upto"] and k >= CTX["upto"]:            # beamanim preview: stop here
            raise EndSceneEarlyException()
        self._check_step(k)
        self._beamanim_step = k + 1
        self.next_section(f"step{k + 1:02d}", LOOP if loop else DefaultSectionType.NORMAL)

    def tear_down(self) -> None:
        super().tear_down()
        self._check_step(self.step_number)

    def _check_step(self, k: int) -> None:
        if not config.save_sections:
            return
        sections = self.renderer.file_writer.sections
        if sections and sections[-1].is_empty():
            raise ValueError(f"{type(self).__name__}: step {k} has no animation. Add an "
                             "animation or self.wait() before next_slide().")

    def get_moving_and_static_mobjects(self, animations):
        # Redraw every top-level mobject, with its *current* family, each frame.
        # Manim's default flattens the families once at the start of a play()
        # call, so a drawing whose children are swapped every frame (live())
        # would keep showing its stale first-frame children.
        extra = [m for m in self.foreground_mobjects if m not in self.mobjects]
        return [*self.mobjects, *extra], []


def live(fn) -> VGroup:
    """Like always_redraw, but swaps in the new drawing each frame instead of
    morphing the old one into it (Mobject.become aligns whole families, which is
    far too slow for a full picture). Use inside a Slide."""
    g = VGroup(fn())

    def update(m):
        m.submobjects = [fn()]
    g.add_updater(update)
    return g

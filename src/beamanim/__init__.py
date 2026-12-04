"""beamanim: Manim animations inside Beamer slides.

Scenes:  from beamanim import Slide, STRUCTURE, ALERT, BODY, live, Shot
Command: beamanim init | watch | build | check | preview | ...   (beamanim --help)

The scene-side names import Manim, so they load on first use: the command line
stays fast.
"""
__version__ = "0.1.0"

_SCENE = ("Slide", "live", "LOOP", "CTX", "THEME", "font_size",
          "TEXT", "BACKGROUND", "STRUCTURE", "ALERT", "EXAMPLE", "TITLE", "BLOCK", "MUTED",
          "BODY", "SMALL", "FOOTNOTE", "LARGE", "TEXT_PT", "FRAME_W", "FRAME_H", "TEMPLATE")

__all__ = [*_SCENE, "Shot", "__version__"]


def __getattr__(name):
    if name == "Shot":
        from .shot import Shot
        return Shot
    if name in _SCENE:
        from . import scene
        return getattr(scene, name)
    raise AttributeError(f"module 'beamanim' has no attribute {name!r}")

# Changelog

## 0.1.0 (unreleased)

First release.

- `\manimslide{Scene}` in Beamer: one overlay per animation step; the PDF shows each step's
  final picture, and the browser presenter plays each step in place.
- Command line: `init`, `watch`, `build`, `present`, `check`, `preview`, `storyboard`,
  `filmstrip`, `export`, `doctor`, `open`, `clean`.
- `beamanim.toml` project configuration.
- Theme sync: scenes get the Beamer theme's colours, font sizes, text and maths fonts.
- Content fingerprints decide what re-renders.
- `beamanim check` verifies the handover from video to slide, pixel by pixel.
- `Slide`, `Shot` (state-driven scenes), `live`, and `beamanim.tikz3d` (TikZ-style 3-D).
- Works with pdfLaTeX, LuaLaTeX and XeLaTeX, Manim 0.18 or newer, Python 3.10–3.13.

# beamanim

[![CI](https://github.com/andrejoseph252/beamanim/actions/workflows/ci.yml/badge.svg)](https://github.com/andrejoseph252/beamanim/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/andrejoseph252/beamanim/blob/main/LICENSE)

**Manim animations inside Beamer slides.** Write your talk in LaTeX as usual. Where a
frame needs motion, put `\manimslide{MyScene}` and write the scene in Python with
[Manim](https://www.manim.community). One build gives you:

- **a PDF** that steps through each animation like ordinary overlays. Overlay *k*
  shows the final picture of step *k*, so the PDF works as a handout or backup;
- **a browser presenter** that plays step *k* exactly over its box when you advance
  onto it, then hands over to the slide with no visible jump.

The text stays in LaTeX and Manim draws only the pictures, so rewording a caption
never re-renders anything.

![A Beamer frame whose Manim animation plays step by step in place](https://raw.githubusercontent.com/andrejoseph252/beamanim/main/docs/demo.gif)

**[Live demo](https://andrejoseph252.github.io/beamanim/)**: the starter project's
presenter, built by CI. Press → to advance.

```latex
\begin{frame}{Riemann sums}
  \begin{columns}[T,onlytextwidth]
    \begin{column}{0.36\textwidth}
      \begin{overprint}
        \onslide<1> A function $f$ on $[0, 1]$.
        \onslide<2> Approximate the area by $n = 4$ rectangles.
        \onslide<3> As $n \to \infty$ the sum converges to $\int_0^1 f$.
      \end{overprint}
    \end{column}
    \begin{column}{0.62\textwidth}
      \manimslide[height=0.78\textheight]{RiemannSum}
    \end{column}
  \end{columns}
\end{frame}
```

```python
from manim import Axes, Create, FadeIn, ValueTracker, always_redraw
from beamanim import ALERT, FRAME_W, MUTED, STRUCTURE, Slide

class RiemannSum(Slide):
    def construct(self):
        ax = Axes(x_range=[0, 1.05, 0.25], y_range=[0, 1.15, 0.5],
                  x_length=FRAME_W - 1.5, y_length=6.4, axis_config={"color": MUTED})
        graph = ax.plot(lambda x: 0.35 + 2.2 * x**2 - 1.6 * x**3, x_range=[0, 1],
                        color=STRUCTURE)
        self.play(Create(ax), Create(graph))          # step 1
        self.next_slide()

        n = ValueTracker(4)
        rects = always_redraw(lambda: ax.get_riemann_rectangles(
            graph, dx=1 / round(n.get_value()), color=ALERT, fill_opacity=0.3))
        self.play(FadeIn(rects))                      # step 2
        self.next_slide()

        self.play(n.animate.set_value(64), run_time=3.5)   # step 3
```

## Install

```bash
pip install git+https://github.com/andrejoseph252/beamanim
beamanim doctor               # checks LaTeX, ffmpeg, poppler, cairo; prints install commands
```

`uv tool install git+https://github.com/andrejoseph252/beamanim` or `pipx install ...` also
works and keeps it in its own environment.

You also need a TeX distribution (TeX Live or MiKTeX, with `dvisvgm`), **ffmpeg**, and
**poppler** (`pdftoppm`). Manim also needs cairo and pango on Linux and macOS. `beamanim doctor`
checks each one and prints the install command for macOS, Debian/Ubuntu or Windows.

**Or use Docker,** which has everything installed:

```bash
docker build -t beamanim https://github.com/andrejoseph252/beamanim.git
docker run --rm -it -v "$PWD":/talk -p 8765:8765 beamanim watch --host 0.0.0.0 --no-open
# then open http://localhost:8765 ; other commands: docker run --rm -v "$PWD":/talk beamanim build
```

On Linux, add `--user "$(id -u):$(id -g)"` so the files it writes belong to you. Released
versions are also published as `ghcr.io/andrejoseph252/beamanim`.

## Start a talk

```bash
beamanim init my-talk && cd my-talk
beamanim watch                # opens the presenter in your browser
```

Edit `slides/deck.tex` or `animations/scenes.py` and save. The page reloads in place and
stays on the slide you're on. A LaTeX-only edit takes a few seconds. An animation edit
re-renders only the scenes that depend on the file you changed, at draft quality (480p).

For the real talk:

```bash
beamanim build                # 1080p; build/deck.pdf + build/present/
beamanim check                # verify every animation hands over seamlessly
beamanim present              # serve it (or open build/present/index.html)
beamanim export               # one zip: presenter + PDF, to present offline
```

**Presenter keys:**
- **→**, **Space**, **PgDn** or a click: next. If a step is still playing, the first press finishes it.
- **←**: previous.
- **F**: fullscreen. **H**: page counter. **12 G**: go to page 12.

## How it works

| | |
|---|---|
| **Steps are overlays** | A scene with N steps (N − 1 calls of `self.next_slide()`) gives its frame N overlays. Use ordinary overlay commands for the text: `\only<2>`, `\item<3->`, `overprint`. |
| **Exact fit** | Each scene is rendered at the exact aspect ratio of its box on the slide. `FRAME_W` is the box's width in Manim units; its height is always 8. |
| **Matching look** | Colours come from your Beamer theme (`STRUCTURE`, `ALERT`, `EXAMPLE`, `TEXT`, `MUTED`, `BACKGROUND`, ...). Font sizes `BODY`, `SMALL`, `FOOTNOTE`, `LARGE` come out the same size as the slide's text. Formulas use your macros file and the same text and maths fonts as the slides. Change `\usecolortheme` and the animations follow. |
| **Seamless handover** | Each step's last frame is the still in the PDF, placed where LaTeX recorded the box. `beamanim check` verifies it pixel by pixel for every overlay. |
| **Re-renders only when needed** | A scene re-renders when its *content fingerprint* changes: its file, the local modules it imports, the macros, the theme, its box, the quality, or the Manim version. Timestamps play no part. |
| **Loops** | `self.next_slide(loop=True)` makes the next step loop in the presenter until you advance. |

## Commands

| Command | What |
|---|---|
| `beamanim init [dir]` | New project: Beamer deck, example scene, `beamanim.toml` |
| `beamanim watch` | Serve + rebuild on save (draft quality; `--full` for 1080p) |
| `beamanim build` | Full build (`--draft` for 480p, `--force` to re-render everything) |
| `beamanim present` | Serve the last build |
| `beamanim check` | Verify every animation hands over seamlessly to its slide |
| `beamanim preview Scene 3 5@0.5` | The picture at the end of step 3, and half way through step 5, in seconds |
| `beamanim storyboard` | Every step's slide, captions included, on one sheet |
| `beamanim filmstrip Scene` | Frames through each step's video, for checking motion |
| `beamanim export` | Zip of the presenter + PDF |
| `beamanim doctor` | What's installed, and how to install what's missing |
| `beamanim open`, `clean` | Open the PDF; delete the build folder |

Every command takes `--engine pdflatex|lualatex|xelatex`.

## Configuration: `beamanim.toml`

```toml
deck = "slides/deck.tex"          # the Beamer document (required)
animations = "animations"         # Manim scenes: any *.py in here
build = "build"
macros = ["slides/macros.tex"]    # notation shared by the slides and Manim's formulas
engine = "pdflatex"               # or lualatex, xelatex

[manim]
preamble = ""                     # extra LaTeX for Manim's formulas only
math = "auto"                     # maths font in animations: auto (like the slides), sans, serif
fps = 30
draft_height = 480
full_height = 1080
jobs = 4                          # scenes rendered in parallel

[present]
port = 8765
page_width = 2560                 # pixel width of the rendered pages
```

## Writing scenes

The **[guide](https://github.com/andrejoseph252/beamanim/blob/main/docs/guide.md)** covers frames, steps, theme colours and font sizes, `Shot`, 3-D
diagrams and the iteration loop. **[How it works](https://github.com/andrejoseph252/beamanim/blob/main/docs/how-it-works.md)** explains the
pipeline, fingerprints, the handover check, and compiling the deck without beamanim. In short:

`Slide` is a Manim `Scene` with steps. Anything Manim can do works. Two extras help with
complex, coupled motion:

- **`live(fn)`**: like `always_redraw`, but it swaps in the new drawing each frame instead
  of morphing into it. It is fast enough to redraw a whole picture every frame.
- **`Shot`**: keeps everything that changes in one state dict `S`, draws the
  whole picture from `S` in `picture(S)`, and animates by easing values:

  ```python
  class Orbit(Shot):
      START = dict(angle=0.0, r=1.0)

      def picture(self, S):
          ...                                   # build the whole picture from S

      def construct(self):
          self.setup_state(r=1.5)
          self.step(3, [("angle", PI, 0, 1), ("r", 2, 0.5, 1)])   # one choreographed shot
          self.next_slide()
          ...
  ```
  Cameras, labels and coupled quantities stay in sync because there is only one
  source of truth.
- **`beamanim.tikz3d`**: TikZ-style 3-D diagrams, drawn as orthographic 2-D vector graphics.
  It provides thin outlines, flat fills, dashed hidden lines, and dashes laid out in 3-D so they don't crawl.

**Iterating:**
1. `beamanim preview` gives layout stills in seconds.
2. `beamanim storyboard` shows each step as the audience will see it.
3. `beamanim filmstrip` checks the motion.
4. `beamanim watch` plays it.

A scene file also renders with plain `manim` (it finds `beamanim.toml` and the last
build's theme).

## Coming from manim-slides

Replace `from manim_slides import Slide` with `from beamanim import Slide`. Then
`self.next_slide()` and `self.next_slide(loop=True)` work as before; other arguments are
accepted and ignored. beamanim uses Manim's own sections, so it works with any Manim
from 0.18 on.

## Troubleshooting

- **`beamanim doctor --deep`** test-compiles a formula through Manim's LaTeX with your macros.
- **A Manim error** shows the line in your scene and the error. The full log is in
  `build/manim/<Scene>.log`.
- **"step k has no animation":** every step needs at least one `play` or `wait`.
- **A LaTeX error** shows the offending lines. The browser keeps the last good build.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](https://github.com/andrejoseph252/beamanim/blob/main/CONTRIBUTING.md).
beamanim is MIT-licensed.

# Writing animated slides

This guide covers the LaTeX side, the Manim side, and the loop for getting an animation
right. For what happens under the hood, see [how it works](how-it-works.md).

## The frame: `\manimslide`

```latex
\usepackage{manimslide}          % in the preamble; beamanim provides it

\manimslide{Scene}                                   % width \linewidth, height 0.8\textheight
\manimslide[width=0.6\linewidth, height=0.7\textheight]{Scene}
```

The box is reserved at exactly that size, and the scene is rendered at exactly that aspect
ratio. Use it like any other box: inside `columns`, `center`, a `block`, and so on.

**Steps become overlays.** A scene with N steps gives the frame N overlays. Put the text
for each step in ordinary overlay commands:

```latex
\begin{frame}{Gradient descent}
  \begin{columns}[T,onlytextwidth]
    \begin{column}{0.4\textwidth}
      \begin{itemize}
        \item<1-> Start anywhere.
        \item<2-> Step against the gradient.
        \item<3-> Repeat until it stops moving.
      \end{itemize}
    \end{column}
    \begin{column}{0.58\textwidth}
      \manimslide{Descent}
    \end{column}
  \end{columns}
\end{frame}
```

If the frame has more overlays than the scene has steps, the last step stays on screen.
One scene per frame is the normal case. Several `\manimslide`s in one frame also work, and
each plays when its own step comes up.

## The scene: `Slide`

```python
from manim import Circle, Create, Dot, MoveAlongPath
from beamanim import ALERT, STRUCTURE, Slide

class Descent(Slide):
    def construct(self):
        ...
        self.play(Create(curve))           # step 1
        self.next_slide()
        self.play(FadeIn(ball))            # step 2
        self.next_slide()
        self.play(MoveAlongPath(ball, path), run_time=3)   # step 3
```

- `self.next_slide()` ends a step; there is no call after the last one.
- **Every step needs at least one `play` or `wait`.** beamanim stops with a clear error
  otherwise, because an empty step would shift every later step by one overlay.
- `self.next_slide(loop=True)` makes the *next* step loop in the presenter until you
  advance. This is good for something that should keep moving while you talk. In the PDF it shows
  that step's last frame.
- Scenes live in any `*.py` file in the animations folder. beamanim finds the class by name.
  Helper modules in the same folder can be imported normally (`from geometry import ...`).
  Editing a helper re-renders exactly the scenes that import it.

### Matching the slide

| Name | What |
|---|---|
| `TEXT`, `BACKGROUND` | the theme's normal text and background colours |
| `STRUCTURE`, `ALERT`, `EXAMPLE` | `structure`, `alerted text`, `example text` colours |
| `TITLE`, `BLOCK` | frame title text, block title background |
| `MUTED` | a grey halfway between text and background |
| `BODY`, `SMALL`, `FOOTNOTE`, `LARGE` | `font_size` values that look like `\normalsize`, `\small`, ... on the slide |
| `font_size(pt)` | the `font_size` for any size in points |
| `FRAME_W`, `FRAME_H` | the box in Manim units (`FRAME_H` is always 8) |

Text and lines default to `TEXT`. Formulas get your `macros` files, the slides' text font
family, and sans-serif maths when the slides use it (`[manim] math` overrides this).

Keep text in LaTeX when you can. Captions in the frame can be reworded without any
re-render, and they use the slide's real typography. Use Manim text for labels that belong
to the picture.

## Complex motion: `live` and `Shot`

Manim's usual model animates mobjects one by one. When many things depend on a few
quantities, such as a camera, a point and everything derived from it, it is easier to redraw
the whole picture every frame from a small state:

```python
import numpy as np
from manim import PI, Arrow, Circle, Dot, MathTex, VGroup, linear
from beamanim import ALERT, BODY, STRUCTURE, Shot

class Orbit(Shot):
    START = dict(angle=0.0, r=2.0, show_v=0.0)

    def picture(self, S):
        p = S["r"] * np.array([np.cos(S["angle"]), np.sin(S["angle"]), 0])
        v = np.array([-p[1], p[0], 0]) * 0.6
        g = VGroup(Circle(S["r"], color=STRUCTURE), Dot(p, color=ALERT))
        if S["show_v"] > 0:
            g.add(Arrow(p, p + v, buff=0).set_opacity(S["show_v"]))
        return g

    def construct(self):
        self.setup_state()
        self.step(3, [("angle", PI, 0, 1)])                      # step 1
        self.next_slide()
        self.step(2, [("show_v", 1, 0, 0.3),                     # step 2
                      ("angle", 1.5 * PI, 0, 1, linear),
                      ("r", 2.6, 0.4, 1)])
```

- `START` is the initial state; `setup_state(**overrides)` copies it and starts drawing.
- `step(run_time, tweens, extra=None)` is one shot. Each tween `(key, target, a, b[, rate])`
  eases `S[key]` to `target` over the fraction `[a, b]` of the shot (smooth by default).
  Several tweens of one key run in order. `extra(t, S0)` is called every frame with the shot's
  progress `t` and the state at its start, for coupled quantities.
- `picture(S)` must build the whole picture from `S`. Nothing persists between frames,
  so nothing can drift out of sync.
- `live(fn)` is the building block: a mobject that is replaced by `fn()` every frame.
  It is faster than `always_redraw` for big pictures, and it works in any `Slide`.

## 3-D diagrams: `beamanim.tikz3d`

Manim's 3-D rendering looks heavy next to LaTeX figures. `tikz3d` draws 3-D objects the way
TikZ does: an orthographic projection, then flat 2-D vectors with thin outlines, light fills and
dashed hidden lines.

```python
from beamanim import STRUCTURE
from beamanim.tikz3d import View, arrow2, disc3, polyline3

view = View(azimuth=35, elevation=22, scale=1.5)
view.p([1, 0, 0])                          # 3-D point -> scene point
polyline3(view, pts, dash=0.08)            # dashes laid out in 3-D: they don't crawl as the view turns
disc3(view, centre, normal, 0.8, STRUCTURE)  # a round plane patch that never snaps orientation
arrow2(view.p(a), view.p(b), STRUCTURE)    # a flat arrow with a fixed-size tip
```

Because the drawing is recomputed from the view each frame, turning the camera is just
another state value in a `Shot`.

## Getting it right quickly

1. **`beamanim preview Scene 2 3@0.5`** renders the picture at the end of step 2 and half
   way through step 3 (part-way previews need a `Shot`), with no video, in seconds. Use it for
   layout.
2. **`beamanim storyboard`** shows every step's slide, captions included, on one sheet. Use it
   for the whole frame.
3. **`beamanim filmstrip Scene`** gives frames every 0.4 s through each step, from the last build.
   Use it to spot jumps, flicker and labels that snap.
4. **`beamanim watch`** plays it all for real.
5. **`beamanim check`**, before the talk, proves that every step ends exactly on its slide.

## Presenting

- `beamanim build`, then `beamanim present`, or open `build/present/index.html` directly.
  It works from disk, with no server needed.
- `beamanim export` makes one zip with the presenter and the PDF. Unzip it on the
  presentation machine and open `index.html` in a browser.
- Keep the PDF as a backup: it is a complete version of the talk without motion.
- **Keys:**
  - **→**, **Space**, **PgDn** or a click: next. If a step is still playing, the first press finishes it.
  - **←**: previous.
  - **Home** / **End**: first / last page.
  - **F**: fullscreen. **H**: page counter. **12 G**: go to page 12.

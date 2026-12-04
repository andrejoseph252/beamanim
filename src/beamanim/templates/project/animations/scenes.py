"""Example scene. Each self.next_slide() ends a step, i.e. one overlay of the
frame that shows the scene (\\manimslide{RiemannSum} in slides/deck.tex).

Colours (STRUCTURE, ALERT, MUTED, ...) come from the Beamer theme and font sizes
(BODY, SMALL, ...) match the slide's text. FRAME_W is the width of the box, in
Manim units (its height is always 8).
"""
from manim import DOWN, UR, Axes, Create, FadeIn, MathTex, ValueTracker, Write, always_redraw

from beamanim import ALERT, BODY, FRAME_W, MUTED, STRUCTURE, Slide


def f(x):
    return 0.35 + 2.2 * x**2 - 1.6 * x**3


class RiemannSum(Slide):
    def construct(self):
        ax = Axes(x_range=[0, 1.05, 0.25], y_range=[0, 1.15, 0.5],
                  x_length=FRAME_W - 1.5, y_length=6.4, tips=False,
                  axis_config={"color": MUTED, "stroke_width": 2})
        graph = ax.plot(f, x_range=[0, 1], color=STRUCTURE, stroke_width=5)
        label = MathTex("f", color=STRUCTURE, font_size=BODY).next_to(graph.get_end(), UR, 0.1)

        # step 1: the function
        self.play(Create(ax), run_time=1)
        self.play(Create(graph), Write(label), run_time=1.5)
        self.next_slide()

        # step 2: four rectangles
        n = ValueTracker(4)
        rects = always_redraw(lambda: ax.get_riemann_rectangles(
            graph, x_range=[0, 1], dx=1 / round(n.get_value()), color=ALERT,
            fill_opacity=0.3, stroke_width=1.5, stroke_color=ALERT))
        self.play(FadeIn(rects, shift=0.2 * DOWN), run_time=1.2)
        self.next_slide()

        # step 3: more and more rectangles
        self.play(n.animate.set_value(64), run_time=3.5)
        self.wait(0.3)

"""Shot: a scene built as one state dict, redrawn from scratch every frame.

For animations where many things move together (cameras, coupled quantities,
labels that must never jump), animating mobjects one by one gets hard. A Shot
keeps everything that changes in a dict S, draws the whole picture from S in
`picture(S)`, and animates by easing values of S:

    class Orbit(Shot):
        START = dict(angle=0.0, r=1.0, label=0.0)

        def picture(self, S):
            p = S["r"] * np.array([np.cos(S["angle"]), np.sin(S["angle"]), 0])
            return VGroup(Circle(S["r"]), Dot(p), ...)

        def construct(self):
            self.setup_state(r=1.5)                 # START, with overrides
            self.step(3, [("angle", PI, 0, 1),      # ease S["angle"] to PI over the whole shot
                          ("label", 1, 0.6, 0.9)])  # ... and S["label"] to 1 over [0.6, 0.9]
            self.next_slide()
            self.step(2, [("r", 2.5, 0, 1, linear)], extra=lambda t, S0: ...)

Each step(...) is one choreographed shot. `beamanim preview Scene 3@0.5` stops
half way through step 3's first shot.
"""
from __future__ import annotations

import numpy as np
from manim import ValueTracker, linear, smooth
from manim.utils.exceptions import EndSceneEarlyException

from .scene import CTX, Slide, live


def _clip01(x):
    return float(min(1.0, max(0.0, x)))


class Shot(Slide):
    START: dict = {}            # the initial state
    RAW_KEYS: tuple = ()        # keys whose list/tuple values stay as they are

    def picture(self, S: dict):
        """Draw the whole picture for state S (a Mobject). Override this."""
        raise NotImplementedError

    def setup_state(self, **overrides) -> dict:
        """Start from START (+ overrides), and add the live picture."""
        self.S = {k: (np.array(v, float) if isinstance(v, np.ndarray) else v)
                  for k, v in self.START.items()}
        for k, v in overrides.items():
            vector = isinstance(v, (np.ndarray, list, tuple)) and k not in self.RAW_KEYS
            self.S[k] = np.array(v, float) if vector else v
        self.timeline = None

        def draw():
            if self.timeline is not None:
                fn, k = self.timeline
                fn(k.get_value())
            return self.picture(self.S)

        self.add(live(draw))
        return self.S

    def step(self, run_time: float, tweens, extra=None) -> None:
        """One choreographed shot. tweens: (key, target, a, b[, rate]): ease
        S[key] to target over the fraction [a, b] of the shot (tweens of one key
        run in order). extra(t, S0) may set further values every frame."""
        S0 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in self.S.items()}
        by_key = {}
        for tw in tweens:
            by_key.setdefault(tw[0], []).append(tw[1:])

        def fn(t):
            for key, lst in by_key.items():
                cur = val = S0[key]
                for target, a, b, *rate in sorted(lst, key=lambda x: x[1]):
                    if t < a:
                        break
                    u = (rate[0] if rate else smooth)(_clip01((t - a) / (b - a)))
                    if isinstance(cur, np.ndarray):
                        val = cur + (np.asarray(target, float) - cur) * u
                        cur = np.asarray(target, float)
                    else:
                        val = cur + (target - cur) * u
                        cur = target
                self.S[key] = val
            if extra is not None:
                extra(t, S0)

        cut = bool(CTX["upto"]) and self.step_number == CTX["upto"] and CTX["at"] < 1
        end = CTX["at"] if cut else 1.0          # preview: stop part-way
        k = ValueTracker(0)
        self.timeline = ((lambda t: fn(t * end)), k)
        self.play(k.animate.set_value(1), run_time=run_time, rate_func=linear)
        fn(end)
        self.timeline = None
        self.remove(k)
        if cut:
            raise EndSceneEarlyException()

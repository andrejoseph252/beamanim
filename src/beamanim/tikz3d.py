"""TikZ-style 3-D drawing in Manim: project to 2-D ourselves, draw flat vectors.

Manim's 3-D renderer (Cairo) gives meshy, heavy-looking surfaces. Diagrams in
the tikz-3dplot style are 2-D drawings of 3-D objects: an orthographic view,
thin outlines, light flat fills, dashed hidden lines. This module does that.

    view = View(azimuth=35, elevation=22, scale=1.5, origin=LEFT)
    body = Ellipsoid(center, A)
    view.p(x)                      # 3-D point -> scene point
    body.support(mu)               # point of W maximising mu . w
    body.silhouette(view)          # outline of the body, as 3-D points
    axis_segments(view, body, ...) # axis split into visible / hidden runs
"""
from __future__ import annotations

import numpy as np
from manim import (
    Arrow,
    DashedVMobject,
    Line,
    Polygon,
    StealthTip,
    VGroup,
    VMobject,
)


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


class View:
    """Orthographic camera. azimuth about z, elevation above the xy-plane."""

    def __init__(self, azimuth=35.0, elevation=22.0, scale=1.5, origin=(0, 0, 0)):
        self.set(azimuth, elevation)
        self.scale = scale
        self.origin = np.asarray(origin, float)

    def set(self, azimuth, elevation):
        a, e = np.deg2rad(azimuth), np.deg2rad(elevation)
        self.az, self.el = azimuth, elevation
        self.d = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])  # to viewer
        self.r = np.array([-np.sin(a), np.cos(a), 0.0])                            # screen right
        self.u = np.cross(self.d, self.r)                                          # screen up
        return self

    def p(self, x):
        x = np.asarray(x, float)
        return self.origin + self.scale * np.array([x @ self.r, x @ self.u, 0.0])

    def ps(self, xs):
        return [self.p(x) for x in xs]


class Ellipsoid:
    """W = { c + A v : |v| <= 1 }, A symmetric positive definite.

    Smooth and strictly convex, so every boundary point has exactly one
    outward normal, and every direction n has exactly one support point.
    """

    def __init__(self, center, A):
        self.c = np.asarray(center, float)
        self.A = np.asarray(A, float)
        self.B = np.linalg.inv(self.A)

    def support(self, n):
        """argmax_{w in W} n . w"""
        An = self.A @ np.asarray(n, float)
        return self.c + self.A @ (An / np.linalg.norm(An))

    def normal(self, x):
        """Outward unit normal at boundary point x."""
        return unit(self.B @ (self.B @ (np.asarray(x, float) - self.c)))

    def inside(self, x):
        return np.linalg.norm(self.B @ (np.asarray(x, float) - self.c)) < 1

    def silhouette(self, view, n=240):
        """Boundary points whose normal is perpendicular to the view."""
        m = unit(self.B @ view.d)
        e1 = unit(np.cross(m, [0.3, 0.1, 1.0]))
        e2 = np.cross(m, e1)
        t = np.linspace(0, 2 * np.pi, n, endpoint=False)
        return [self.c + self.A @ (np.cos(s) * e1 + np.sin(s) * e2) for s in t]

    def surface_toward_viewer(self, x, view):
        """Where the ray from x towards the viewer last leaves the body
        (the visible surface point in front of x), or None if it misses."""
        q = self.B @ (np.asarray(x, float) - self.c)
        bd = self.B @ view.d
        a, b, c0 = bd @ bd, 2 * q @ bd, q @ q - 1
        disc = b * b - 4 * a * c0
        if disc < 0:
            return None
        t = (-b + np.sqrt(disc)) / (2 * a)
        return np.asarray(x, float) + t * view.d if t > 0 else None

    def hidden(self, x, view):
        """Is point x hidden by the body (inside it, or behind it)?"""
        q = self.B @ (np.asarray(x, float) - self.c)
        bd = self.B @ view.d
        a, b, c0 = bd @ bd, 2 * q @ bd, q @ q - 1
        if c0 < 0:
            return True
        disc = b * b - 4 * a * c0
        return disc >= 0 and (-b + np.sqrt(disc)) / (2 * a) > 0


# --------------------------------------------------------------- 2-D builders
def smooth_closed(points, **style):
    m = VMobject(**style)
    m.set_points_smoothly([*points, points[0]])
    return m


def smooth_open(points, **style):
    m = VMobject(**style)
    m.set_points_smoothly(points)
    return m


def axis_segments(view, body, a, b, n=300, color=None, width=1.6,
                  dash_len=0.07, hidden_opacity=0.55, hidden_fn=None):
    """Line from 3-D point a to b, solid where visible and dashed where hidden.
    hidden_fn(x, view) overrides what counts as hidden (default: the body)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    hid = hidden_fn or body.hidden
    ts = np.linspace(0, 1, n)
    vis = [not hid(a + t * (b - a), view) for t in ts]
    out = VGroup()
    start = 0
    for i in range(1, n + 1):
        if i == n or vis[i] != vis[start]:
            p0, p1 = a + ts[start] * (b - a), a + ts[i - 1] * (b - a)
            if np.linalg.norm(p1 - p0) > 1e-6:
                seg = Line(view.p(p0), view.p(p1), stroke_width=width, color=color)
                if not vis[start]:
                    n_dash = max(2, int(seg.get_length() / dash_len / 2))
                    seg = DashedVMobject(seg, num_dashes=n_dash, dashed_ratio=0.55)
                    seg.set_stroke(opacity=hidden_opacity)
                out.add(seg)
            start = i
    return out


def arrow3(view, a, b, color, width=2.4, tip=0.16):
    """2-D stealth arrow between projected 3-D points."""
    return Arrow(view.p(a), view.p(b), buff=0, color=color, stroke_width=width,
                 tip_shape=StealthTip, max_tip_length_to_length_ratio=0.35,
                 tip_length=tip)


def plane_patch(view, point, normal, r, color, opacity=0.18, width=1.4):
    """Square piece of the plane through `point` with the given normal."""
    n = unit(normal)
    t1 = unit(np.cross(n, [0, 0, 1]) if abs(n[2]) < 0.95 else np.cross(n, [1, 0, 0]))
    t2 = np.cross(n, t1)
    corners = [point + r * (sx * t1 + sy * t2) for sx, sy in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
    return Polygon(*view.ps(corners), fill_color=color, fill_opacity=opacity,
                   stroke_color=color, stroke_width=width)


# ------------------------------------------- motion-stable builders (v2)
# Everything below is safe to rebuild every frame while the camera moves:
# dashes are laid out along the 3-D curve (they do not crawl), discs have no
# preferred orientation (they cannot snap), arrow tips have a fixed size.

def basis(normal):
    """Two unit vectors spanning the plane orthogonal to `normal`."""
    n = unit(normal)
    a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    t1 = unit(np.cross(n, a))
    return t1, np.cross(n, t1)


def polyline3(view, pts, hidden=None, color=None, width=1.0, dash=0.06,
              hidden_opacity=0.55, all_hidden=False, opacity=1.0):
    """3-D polyline, solid where visible and dashed where hidden(x) is true.
    Dash k covers arc length [2k*dash, (2k+1)*dash), measured in 3-D from the
    first point, so dashes stay put on the curve while the view changes.
    Sample `pts` finely (a few samples per dash)."""
    pts = np.asarray(pts, float)
    out = VGroup()
    if len(pts) < 2 or opacity <= 0:
        return out
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    mids = (pts[:-1] + pts[1:]) / 2
    smid = (s[:-1] + s[1:]) / 2
    state = []
    for m, sm in zip(mids, smid):
        hid = all_hidden or (hidden is not None and hidden(m))
        state.append(0 if not hid else (1 if (sm // dash) % 2 == 0 else 2))
    start = 0
    for i in range(1, len(state) + 1):
        if i == len(state) or state[i] != state[start]:
            if state[start] != 2:
                m = VMobject(stroke_color=color, stroke_width=width,
                             stroke_opacity=opacity * (1 if state[start] == 0 else hidden_opacity))
                m.set_points_as_corners(view.ps(pts[start:i + 1]))
                out.add(m)
            start = i
    return out


def seg3(a, b, step=0.012):
    """Points from a to b, finely sampled (for polyline3)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = max(2, int(np.linalg.norm(b - a) / step) + 1)
    return [a + t * (b - a) for t in np.linspace(0, 1, n)]


def arrow2(p0, p1, color, width=1.6, tip=0.15, opacity=1.0):
    """2-D stealth arrow with a fixed-size head (shrinks only when very short)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    L = np.linalg.norm(d)
    if L < 1e-4 or opacity <= 0:
        return VGroup()
    u = d / L
    n = np.array([-u[1], u[0], 0])
    t = min(tip, 0.55 * L)
    shaft = Line(p0, p1 - 0.55 * t * u, stroke_color=color, stroke_width=width,
                 stroke_opacity=opacity)
    head = Polygon(p1, p1 - t * u + 0.42 * t * n, p1 - 0.62 * t * u, p1 - t * u - 0.42 * t * n,
                   fill_color=color, fill_opacity=opacity, stroke_width=0)
    return VGroup(shaft, head)


def disc3(view, center, normal, r, color, opacity=0.15, width=1.0, stroke_opacity=1.0, n=72):
    """Round piece of the plane through `center` with the given normal."""
    t1, t2 = basis(normal)
    pts = [center + r * (np.cos(a) * t1 + np.sin(a) * t2)
           for a in np.linspace(0, 2 * np.pi, n, endpoint=False)]
    m = VMobject(fill_color=color, fill_opacity=opacity, stroke_color=color,
                 stroke_width=width, stroke_opacity=stroke_opacity)
    m.set_points_as_corners([*view.ps(pts), view.p(pts[0])])
    return m

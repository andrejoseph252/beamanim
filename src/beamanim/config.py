"""Project configuration: `beamanim.toml`, found by walking up from the working directory.

    deck = "slides/deck.tex"          # the Beamer document
    animations = "animations"         # the Manim scenes (*.py)
    build = "build"                   # everything generated
    macros = ["slides/macros.tex"]    # notation shared by the slides and Manim's formulas
    engine = "pdflatex"               # or lualatex, xelatex

    [manim]
    preamble = ""                     # extra LaTeX for Manim's formulas only
    math = "auto"                     # Manim's maths font: "auto" (like the slides),
                                      # "sans" or "serif"
    fps = 30
    draft_height = 480                # pixel height of draft renders (watch, --draft)
    full_height = 1080
    jobs = 4                          # scenes rendered in parallel

    [present]
    page_width = 2560                 # pixel width of rendered pages
    port = 8765

Every key is optional except `deck`. Paths are relative to the file.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

CONFIG_NAME = "beamanim.toml"
ENGINES = ("pdflatex", "lualatex", "xelatex")


class ConfigError(Exception):
    pass


@dataclass
class Project:
    root: Path
    deck: Path
    animations: Path
    build: Path
    macros: list[Path] = field(default_factory=list)
    engine: str = "pdflatex"
    preamble: str = ""
    math: str = "auto"
    fps: int = 30
    draft_height: int = 480
    full_height: int = 1080
    jobs: int = 4
    page_width: int = 2560
    port: int = 8765

    # ---- derived paths
    @property
    def slides(self) -> Path:
        return self.deck.parent

    @property
    def jobname(self) -> str:
        return self.deck.stem

    @property
    def manim_work(self) -> Path:
        return self.build / "manim"

    @property
    def stills(self) -> Path:
        return self.build / "stills"

    @property
    def present(self) -> Path:
        return self.build / "present"

    @property
    def pdf(self) -> Path:
        return self.build / f"{self.jobname}.pdf"

    @property
    def markers_file(self) -> Path:
        return self.build / f"{self.jobname}.manim"

    @property
    def theme_file(self) -> Path:
        return self.build / f"{self.jobname}.mstheme"

    def height(self, quality: str) -> int:
        return self.full_height if quality == "h" else self.draft_height


_TOP = {"deck", "animations", "build", "macros", "engine", "manim", "present"}
_MANIM = {"preamble", "math", "fps", "draft_height", "full_height", "jobs"}
_PRESENT = {"page_width", "port"}


def find_config(start: Path | None = None) -> Path | None:
    here = (start or Path.cwd()).resolve()
    for d in (here, *here.parents):
        if (d / CONFIG_NAME).is_file():
            return d / CONFIG_NAME
    return None


def load(start: Path | None = None, engine: str | None = None) -> Project:
    """The project around `start` (default: the working directory).
    `engine` (or $BEAMANIM_ENGINE) overrides the file's engine."""
    cfg = find_config(start)
    if cfg is None:
        raise ConfigError(f"no {CONFIG_NAME} here or in any parent folder",
                          "Run `beamanim init` to start a project, or cd into one.")
    return from_file(cfg, engine)


def from_file(cfg: Path, engine: str | None = None) -> Project:
    try:
        data = tomllib.loads(cfg.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{cfg.name}: {e}", "") from None
    unknown = (set(data) - _TOP) | {f"manim.{k}" for k in set(data.get("manim", {})) - _MANIM} \
        | {f"present.{k}" for k in set(data.get("present", {})) - _PRESENT}
    if unknown:
        raise ConfigError(f"{cfg.name}: unknown setting(s) {', '.join(sorted(unknown))}",
                          "See `beamanim init` for an annotated example.")
    root = cfg.parent.resolve()
    if "deck" not in data:
        raise ConfigError(f"{cfg.name}: `deck` is required", 'e.g. deck = "slides/deck.tex"')
    m, p = data.get("manim", {}), data.get("present", {})
    macros = data.get("macros", [])
    if isinstance(macros, str):
        macros = [macros]
    proj = Project(
        root=root,
        deck=(root / data["deck"]).resolve(),
        animations=(root / data.get("animations", "animations")).resolve(),
        build=(root / data.get("build", "build")).resolve(),
        macros=[(root / x).resolve() for x in macros],
        engine=engine or os.environ.get("BEAMANIM_ENGINE") or data.get("engine", "pdflatex"),
        preamble=m.get("preamble", ""),
        math=m.get("math", "auto"),
        fps=int(m.get("fps", 30)),
        draft_height=int(m.get("draft_height", 480)),
        full_height=int(m.get("full_height", 1080)),
        jobs=max(1, int(m.get("jobs", 4))),
        page_width=int(p.get("page_width", 2560)),
        port=int(p.get("port", 8765)),
    )
    validate(proj, cfg.name)
    return proj


def validate(p: Project, name: str = CONFIG_NAME) -> None:
    if p.engine not in ENGINES:
        raise ConfigError(f"unknown LaTeX engine {p.engine!r}", f"use one of {', '.join(ENGINES)}")
    if p.math not in ("auto", "sans", "serif"):
        raise ConfigError(f"{name}: math must be \"auto\", \"sans\" or \"serif\"", "")
    if not p.deck.is_file():
        raise ConfigError(f"{name}: deck {p.deck} not found", "")
    if not p.animations.is_dir():
        raise ConfigError(f"{name}: animations folder {p.animations} not found", "")
    for f in p.macros:
        if not f.is_file():
            raise ConfigError(f"{name}: macros file {f} not found", "")
    for h in (p.draft_height, p.full_height):
        if h < 64 or h % 2:
            raise ConfigError(f"{name}: render heights must be even and >= 64 (got {h})", "")

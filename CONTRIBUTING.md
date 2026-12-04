# Contributing

Bug reports, ideas and pull requests are welcome.

## Set up

```bash
git clone https://github.com/andrejoseph252/beamanim && cd beamanim
python -m venv .venv && . .venv/bin/activate      # or: uv venv && . .venv/bin/activate
pip install -e ".[dev]"
beamanim doctor                                    # LaTeX, ffmpeg, poppler, cairo
```

## Test

```bash
pytest -m "not slow"     # seconds; LaTeX tests skip if no TeX is installed
pytest                   # also renders a project end to end (about a minute)
ruff check .
```

CI runs:
- the full suite on Linux, with TeX Live;
- the TeX-free tests on macOS and Windows;
- a build of the Docker image;
- the example deck, deployed to GitHub Pages.

## Where things are

| Path | What |
|---|---|
| `src/beamanim/cli.py` | the `beamanim` command |
| `src/beamanim/build.py` | the pipeline (see the docstring) |
| `src/beamanim/scene.py`, `shot.py`, `tikz3d.py` | what scenes import |
| `src/beamanim/tex/` | `manimslide.sty`, `beamanim-sansmath.sty` |
| `src/beamanim/player.html` | the browser presenter |
| `src/beamanim/templates/project/` | what `beamanim init` creates |
| `docs/` | the guide and how it works |

## Release

1. Update `__version__` in `src/beamanim/__init__.py` (the only place it is set) and add a
   section to `CHANGELOG.md`.
2. Tag and push: `git tag v0.1.0 && git push --tags`. The `release` workflow builds the wheel and
   publishes it to PyPI through trusted publishing.

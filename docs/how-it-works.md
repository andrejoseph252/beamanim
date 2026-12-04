# How it works

## One build

```
deck.tex ──LaTeX──▶ deck.pdf, deck.manim (where every box is), deck.mstheme (the theme)
                         │
scenes ──Manim──▶ one video per step   (only scenes whose fingerprint changed)
                         │
                 ffmpeg: last frame of each step ──▶ stills ──▶ LaTeX again ──▶ deck.pdf
                         │
                 pdftoppm: every page as an image
                         │
                 present/index.html + deck.json: pages, boxes, videos
```

1. **LaTeX** compiles the deck. `manimslide.sty` records two things:
   - every `\manimslide` box, with its scene, step, page, position and size, to `<deck>.manim`;
   - the Beamer theme's colours, text and maths font families and base font size, to `<deck>.mstheme`.

   Before a scene has been rendered, its box shows a placeholder of the same size.
2. **Manim** renders each scene at its box's aspect ratio, with `--save_sections`. Each
   `next_slide()` starts a new section, and each section becomes one video. Scenes render in
   parallel, each in its own media folder.
3. **Stills:** the last frame of each step's video becomes `<Scene>-<k>.png`, and
   `<Scene>.steps` tells LaTeX how many steps there are.
4. **LaTeX again**, only if something changed, so overlay *k* shows still *k*.
5. **The presenter:** every PDF page as an image, plus `deck.json`, which lists the overlays and
   videos. In the browser, advancing onto overlay *k* plays step *k*'s video over the box
   recorded for it. When the video ends it is removed, and the page beneath shows the same picture.

A LaTeX-only change costs one LaTeX run plus rasterising the pages, a few seconds.

## When a scene re-renders

Each scene has a **fingerprint**, a SHA-256 hash of:
- its source file, and every module in the animations folder that it imports, directly or
  through other modules (found by parsing the imports, so `unrelated.py` doesn't count);
- the macros files, the `[manim]` preamble, the theme, and the maths font;
- the box's size, the render quality and frame rate;
- the beamanim and Manim versions.

The fingerprint is taken *before* rendering and stored with the result. A scene is re-rendered
exactly when the stored fingerprint differs. Timestamps play no part, so an edit saved
during a render, a `git checkout` or clock skew can't leave a stale video that looks fresh.

## The seamless handover

When a step's video ends, the presenter removes it and shows the page underneath. That only
looks right if the page shows *exactly* the video's last frame in *exactly* the same place.
`beamanim check` verifies three things for every animated overlay:

1. the presenter's copy of the video is byte-identical to the current render;
2. the video's last frame matches the still that went into the PDF (mean difference ≤ 3/255);
3. the PDF page, cropped to the recorded box, matches the video's last frame. After a slight
   blur, at most 2.5 % of pixels may differ clearly. On real decks, correct overlays score
   about 1 %. A box off by 1 % of its size scores about 3.5 %, and a wrong step about 12 %.

Two details make the handover pixel-exact:
- **Colour levels:** video encoding turns white into (253, 253, 253). The stills snap near-background
  colours back to the background, and on white slides the presenter brightens the video by 0.8 %.
- **Box size:** the box is forced to the exact `width × height` you asked for, whether it holds
  the placeholder or the image. Otherwise rounding of a few sp would change the box once the
  still appears, and the scene would re-render on the next build.

## Compiling the deck yourself

`beamanim build` passes LaTeX the stills folder (`\manimslidedir`) and puts its own
`manimslide.sty` on the search path (`TEXINPUTS`). To compile in an editor or on Overleaf,
copy `manimslide.sty` next to the deck and tell it where the stills are, before loading it:

```latex
\providecommand\manimslidedir{../build/stills/}
\usepackage{manimslide}
```

`python -c "import beamanim, pathlib; print(pathlib.Path(beamanim.__file__).parent / 'tex')"`
prints where the package's copy lives.

## Files in `build/`

| Path | What |
|---|---|
| `deck.pdf` | the PDF |
| `deck.manim`, `deck.mstheme` | written by LaTeX: boxes, theme |
| `stills/` | `<Scene>-<k>.png`, `<Scene>.steps` |
| `manim/<Scene>.json` | the last render of a scene: fingerprint, size, step videos |
| `manim/<Scene>.log` | Manim's full output, when a render failed |
| `manim/media/<Scene>/` | Manim's own output |
| `present/` | the presenter: `index.html`, `deck.json`, `pages/`, `media/` |
| `preview-*.png`, `storyboard-*.png`, `filmstrip-*.png` | from those commands |

Everything in `build/` can be regenerated; `beamanim clean` deletes it.

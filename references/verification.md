# Verifying a render

Always preview first (`render --preview`: half resolution, ~5× faster), check,
then render full size.

## What to look at

1. `review/<platform>-shots.jpg`: one frame per shot at its settled moment
   (62 % into the shot). Check:
   - the hook frame reads in under a second; emphasis on the right word;
   - no text over faces/the product's key detail; text legible on every shot;
   - crops show the product (if not, set `focus` or `layout: fit`);
   - variety: no two adjacent shots look the same.
2. `review/<platform>-guides.jpg`: the hook frame with the platform's UI zones
   in red (Reels also shows the 3:4 grid crop in yellow). Nothing important in red.
3. Cuts on the beat: `promo.py plan` prints each shot's start; they should equal
   the beat grid. To spot-check: `ffmpeg -ss <t0-0.2> -i tiktok.mp4 -t 0.5 -vf
   "scale=180:-2,tile=15x1" -frames:v 1 cut.jpg`.
4. Motion: tile 8 frames across a transition or the hook
   (`-vf "select='not(mod(n\,3))',scale=180:-2,tile=8x1" -frames:v 1`).
5. Audio: `ffprobe` shows an AAC stream; the first beat of music coincides
   with frame 0.
6. Length: within the target range in `platforms.md`.

## Failure table

| symptom | cause | fix |
|---|---|---|
| `no products/ folder` | wrong path | pass the brand folder that holds `products/` |
| `asset not found` | path in script not relative to the product folder | use `photos/x.jpg`, or `/music/x.mp3` for shared files |
| HEIC photos ignored / `cannot identify image file` | HEIC content (often renamed `.png`) | `promo.py prepare <project>` (needs `pillow-heif` or libheif) |
| only 1 clip, shots repeat | too few visuals | `promo.py prepare <project> --stills 6` |
| tempo looks doubled/halved | ambiguous rhythm | timing still lands on beats; set shot `beats` ×2 or ÷2; or override `music.start` |
| cuts feel early/late | music starts off a beat | keep `"snap": true` (default) or choose `music.start` from `analysis.music.downbeats` |
| clip shot freezes at the end | clip shorter than the shot | lower `beats`, raise `speed`, or pick an earlier `in` (`plan` prints a warning) |
| product cropped out | `fill` crop around the wrong place | set `focus: [x, y]` or `layout: "fit"` |
| text hard to read | bright footage | `text_style: "box"`, add `*emphasis*`, or `scrim: true` |
| text tiny | too many words | shorten (≤ 6 words); text auto-shrinks to fit |
| emoji missing on screen | colour emoji can't render in text | by design: put emoji in the caption |
| fonts look generic | no brand fonts | `promo.py fonts <project> --fetch` or add .ttf to `brand/fonts` and set `brand.json → fonts` |
| render slow | full-res footage at 30 fps in Python | iterate with `--preview`; footage is cached per aspect (only changed plans re-render) |
| colours off on one shot | per-shot `grade` override | remove it or match the global grade |

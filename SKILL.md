---
name: brand-promo-video-skill
description: Create short, trendy, beat-synced promotional videos for brands (clothing, fashion, accessories, any physical product) for TikTok, Instagram Reels + feed, Facebook Reels + feed and YouTube Shorts from the user's own assets — a music file (mp3/wav/m4a), product photos, packaging photos and video clips. Analyses the assets (beats, drops, motion, subject crops), writes a video script/storyboard first, then renders one video per platform in the right aspect ratio (9:16, 4:5) and safe zones, with kinetic text, cuts on the beat, transitions (whip, flash, zoom, glitch, wipe), motion (snap-zoom, beat-zoom, pans, shake), colour grades, stickers, price tags and an end-card call to action, plus designed thumbnails, covers and a posting kit. Handles many products at once from a folder structure. Use when the user wants promo/ad/viral/social videos, reels, TikToks or shorts for a brand or product.
license: MIT
metadata:
  version: "1.0"
  author: community
---

# Brand promo video creator

Turn a brand's music + photos + packaging + clips into short promo videos
that look edited by a social-first agency: hook in the first second, cuts on
the beat, kinetic text, one render per platform.

```
assets ─► analyze ─► SCRIPT (you write it) ─► plan ─► render ─► review ─► deliver
          beats,      hook, format, shots,      times    footage per aspect
          drops,      text, effects, CTA        on the   + text per platform
          motion,     (2 variants: A/B)         beat     + music, covers, post.md
          subjects
```

All commands: `python <skill>/scripts/promo.py <cmd> <project> [options]`
(Python ≥ 3.10 with `numpy` + `Pillow` (+ `pillow-heif` for iPhone photos), and
`ffmpeg`/`ffprobe` on PATH).
Use a venv: `uv venv .venv && uv pip install --python .venv/bin/python -r <skill>/requirements.txt`.

## 1. Assets: the folder structure (give this to the user)

```
my-brand/
├── brand/
│   ├── brand.json        name, @handle, website, colours, CTA, fonts, logo_bug
│   ├── logo.png          transparent PNG (optional)
│   └── fonts/            .ttf/.otf (optional; `promo.py fonts my-brand --fetch` gets free ones)
├── music/                shared track(s) for all products (optional)
└── products/
    └── 01-linen-shirt/   one folder per product
        ├── product.json  name, material, description, price, compare_at, offer, features[], cta, link, notes
        ├── music/        the track for THIS product (.mp3 .wav .m4a …) — wins over music/
        ├── photos/       product + on-model photos
        ├── packaging/    box, bag, tags, unboxing shots
        └── clips/        video clips (.mp4 .mov …)
```

`promo.py init my-brand --products 01-linen-shirt,02-cargo-pants` creates it
with templates (`brand.json`, `product.json`, `ASSETS.md`). Loose files
in a product folder are also picked up (images with box/bag/pack/tag in the name
count as packaging). If the user hasn't organised anything yet, show them
this tree, or run `init` and ask them to drop the files in.

## 2. Fast path

1. `promo.py check my-brand`: fix anything flagged (missing music, < 3
   visuals, HEIC files, no product.json).
   `promo.py prepare my-brand` converts HEIC/AVIF to JPG, detected by content so
   renamed files like `package.png` are caught too. Originals go to `_originals/`.
   Add `--stills 6` when a product has fewer than ~5 photos: it pulls the sharpest,
   evenly spread frames of each clip into `photos/stills/`. Assets may be symlinks
   into a shared media folder.
   Listing details (marketplace/shop page) go into `product.json`: `name`,
   `material`, `description`, `features[]`. Leave out prices unless the user wants them.
2. `promo.py analyze my-brand` → `output/<id>/analysis/analysis.json` +
   `photos.jpg`, `clips.jpg`, `music.png`. **Open and look at all three
   sheets** before writing anything: they show which photo is the hero, where
   the clips move, and where the drop is.
3. **Write the script** for each product: `output/<id>/scripts/A.json` and
   `B.json` (two different hooks/formats for A/B testing). Read
   `references/script-writing.md` (creative method, formats, hooks, pacing)
   and `references/script-format.md` (JSON fields). `promo.py draft` writes a
   fact-safe baseline you can start from — never ship it unedited.
4. `promo.py plan my-brand --product <id>` → prints the beat-timed timeline and
   writes `scripts/<variant>.md` (the human-readable storyboard). Show the
   user the storyboard (concept, hook, shot list, on-screen text) and adjust it
   if they want changes, before spending render time.
5. `promo.py render my-brand --product <id> --preview` (half-res, fast) → look
   at `output/<id>/<variant>/preview/review/*-shots.jpg` and `*-guides.jpg`.
   Fix the script, re-preview.
6. `promo.py render my-brand` (full 1080p, all products, all variants, six
   platforms) → `output/<id>/<variant>/{tiktok,instagram-reels,youtube-shorts,
   facebook-reels,instagram-feed,facebook-feed}.mp4` + `covers/` (frame grabs) +
   `thumbnails/` (designed covers: hero photo, logo, title, kicker, sub; set them with the
   script's `thumbnail` field, re-make with `promo.py thumbnails`) + `post.md` +
   `description.txt` (paste-ready description with the shop `post.link`; `promo.py post` rewrites it).
7. Verify (`references/verification.md`) and hand over: list each file, its
   length, the hook, and the posting kit.

`promo.py all my-brand` is the autopilot (analyze → draft if no scripts →
render). Use it only when the user explicitly wants zero review.

## Invariants (never break these)

1. **Script before render.** Every video comes from a script you wrote
   after looking at the asset sheets; the storyboard `.md` is shown to the user.
2. **Truth only.** On-screen text, prices, offers and claims come from
   `product.json`/`brand.json` or the user. Never invent discounts, "sold
   out", reviews, stock levels or celebrity claims.
3. **Hook in the first second.** Shot 1 is the most striking visual, with
   motion, on the music's drop or a strong downbeat. No logo intro.
4. **Cuts land on beats.** Shots are measured in beats (`beats`), not seconds;
   only use `dur` for a deliberate off-grid hold.
5. **Short headlines.** ≤ 6 words, one `*emphasis*` run, no emoji on screen
   (they go in the caption). One idea per shot.
6. **Safe zones are automatic.** Never position text manually at the
   edges; use `text_pos` (top/upper/center/lower/bottom). Check `*-guides.jpg`.
7. **Licensed music only.** Use the user's file; never fetch music. If they have
   none, render silent and tell them to add a sound in-app.
8. **Length 9–30 s** (hard limit 59 s). The end card is ≥ 2.5 s with one CTA.

## Skill layout

| Path | Purpose |
|---|---|
| `scripts/promo.py` | CLI: init, check, fonts, analyze, draft, plan, render, review, all |
| `scripts/prepare.py` | HEIC/AVIF → JPG (by content), stills from clips |
| `scripts/analyze.py` | photo/clip/music analysis + contact sheets |
| `scripts/music.py` | tempo, beat grid, downbeats, drops (numpy only) |
| `scripts/timeline.py` | script → beat-timed plan; vocabulary of motions/fx/transitions |
| `scripts/footage.py` | frame renderer: layouts, motion, fx, grades, transitions |
| `scripts/overlay.py` | kinetic text styles, stickers, price tag, logo bug, end card |
| `scripts/thumbnail.py` | designed thumbnail per platform (safe-zone aware) |
| `scripts/platforms.py` | sizes + safe zones per platform |
| `scripts/draft.py` | baseline A/B scripts |
| `references/script-writing.md` | **how to write a scroll-stopping promo script** |
| `references/script-format.md` | every script field, with examples |
| `references/effects.md` | what each motion/transition/fx/grade/text style looks like and when to use it |
| `references/platforms.md` | specs, safe zones, lengths, posting tips |
| `references/verification.md` | review checklist + failure table |
| `templates/project/` | brand.json, product.json, ASSETS.md, tree |
| `tests/smoke_test.py` | synthetic brand → full pipeline → assertions |

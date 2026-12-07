# Script format: `output/<product>/scripts/<variant>.json`

Asset paths are relative to the product folder (`photos/look-1.jpg`), or to
the project root when prefixed with `/` (`/music/shared.mp3`).

```json
{
  "variant": "A",
  "title": "Linen shirt — beat drop",
  "concept": "High-energy lookbook: hook on the drop, photo flurry, features, price, CTA.",
  "hook": "POV: your new *summer shirt*",
  "music": {"file": "music/track.mp3", "start": 41.8, "volume": 1.0, "snap": true},
  "style": {"grade": "warm", "text_style": "pop", "transition": "cut",
            "beat_pulse": true, "vignette": 0.2, "grain": 0.0, "text_align": "center",
            "logo_bug": false},
  "shots": [
    {"asset": "clips/walk.mp4", "in": 3.2, "beats": 4, "motion": "snap-zoom", "fx": ["flash"],
     "text": "POV: your new *summer shirt*", "text_pos": "upper",
     "sticker": {"text": "NEW", "style": "burst", "pos": "top-right"}},
    {"asset": "photos/look-1.jpg", "beats": 1, "motion": "beat-zoom",
     "text": "*Linen.* Light. Easy.", "text_pos": "lower", "text_span": 4},
    {"asset": "photos/look-2.jpg", "beats": 1, "motion": "beat-zoom"},
    {"asset": "photos/look-3.jpg", "beats": 1, "motion": "beat-zoom", "fx": ["flash"]},
    {"asset": "photos/look-4.jpg", "beats": 1, "motion": "beat-zoom"},
    {"asset": "clips/detail.mp4", "in": 1.0, "beats": 4, "speed": 0.8, "motion": "push-in",
     "transition": "whip-left", "text": "100% European linen", "text_style": "box", "text_pos": "lower"},
    {"asset": "packaging/box.jpg", "beats": 4, "layout": "card", "motion": "float",
     "transition": "zoom", "text": "The *unboxing*", "text_pos": "top"},
    {"asset": "photos/look-1.jpg", "beats": 4, "motion": "push-in", "transition": "flash",
     "price": {"now": "$49", "was": "$69", "label": "Launch week"}}
  ],
  "end": {"beats": 6, "asset": "packaging/box.jpg", "bg": "blur",
          "title": "Linen Summer Shirt", "price": "$49", "was": "$69",
          "cta": "Shop the drop", "sub": "@lumen.studio"},
  "post": {"caption": "Linen that breathes. Shop the drop → lumen.studio/linen",
           "hashtags": ["#Lumen", "#linenshirt", "#summerstyle", "#ootd", "#newin"],
           "per_platform": {"youtube-shorts": {"hashtags": 3, "extra": ["#shorts"]}}}
}
```

## Top level

| field | default | meaning |
|---|---|---|
| `variant` | file stem | label |
| `title`, `concept`, `hook` | — | go into the storyboard `.md` |
| `music.file` | the product's track | override track |
| `music.start` | analysis `suggested_start` (strongest drop) | where in the track the video starts (s); snapped to the nearest downbeat/beat unless `"snap": false` |
| `music.volume` | 1.0 | before loudness normalisation (−14 LUFS) |
| `style.grade` | `clean` | `none clean warm cool film moody vivid bw` |
| `style.text_style` | `pop` | default for shots: `pop box outline beat minimal type` |
| `style.transition` | `cut` | default transition into shots 2…n |
| `style.beat_pulse` | true | headline breathes on every beat |
| `style.vignette` | 0.18 | 0–0.5 |
| `style.grain` | 0 (0.35 with `film`) | 0–1 |
| `style.text_align` | `center` | `center` or `left` |
| `style.logo_bug` | brand.json `logo_bug` | small logo top-left during the video |

## Shot fields

| field | default | meaning |
|---|---|---|
| `asset` | required | photo, packaging photo or clip |
| `beats` | 2 | length on the beat grid; fractions allowed (0.5 = half-beat) |
| `dur` | — | length in seconds instead of beats (snaps the following shots back to the grid) |
| `in` | clip's best window | clip: source start time (s) |
| `speed` | 1.0 | clip playback speed (0.5 = slow-mo, 1.5 = snappy) |
| `ramp` | — | clip speed ramp: `fast-slow`, `slow-fast`, `slow-mo` |
| `layout` | `auto` | `fill` (crop to frame), `fit` (whole image on its own blur), `card` (floating card on brand background), `auto` = fill unless the crop would lose > 38 % |
| `focus` | detected subject | `[x, y]` 0–1: crop centre for `fill` |
| `motion` | photos `drift`, clips `push-in` | `none push-in pull-out snap-zoom beat-zoom pan-left pan-right pan-up pan-down shake tilt drift float` |
| `fx` | [] | any of `flash glitch bw blur-in strobe` |
| `transition` | style.transition | into this shot: `cut fade flash whip-left whip-right whip-up whip-down slide-left slide-right zoom glitch wipe`; centred on the cut |
| `grade` | style.grade | per-shot override |
| `text` | — | headline; `*word*` or `*several words*` = emphasis |
| `sub` | — | one smaller supporting line under the headline |
| `text_style` | style.text_style | see `effects.md` |
| `text_pos` | `center` | `top upper center lower bottom` (inside the platform safe zone) |
| `text_span` | 1 | keep this text over the next n−1 shots too (flurries) |
| `text_size` | style default | px at 1080 wide (auto-shrinks to fit) |
| `scrim` | auto | `true`/`false`: dark band behind text (auto on bright photos and minimal/type) |
| `sticker` | — | `{"text": "NEW", "style": "burst|pill|circle", "pos": "top-right|top-left|bottom-right|bottom-left|upper-right|lower-right|…|center", "rotate": -8, "delay": 0.2}`; moved off text automatically |
| `price` | — | `{"now": "$49", "was": "$69", "label": "Launch week", "pos": "lower", "delay": 0.25}` |

## End card

| field | default | meaning |
|---|---|---|
| `beats` / `dur` | 4 | length; keep ≥ 2.5 s |
| `asset` | — | product/packaging image shown as a floating card |
| `bg` | `blur` | `blur` (last shot, blurred + darkened) or `brand` (brand background + accent glow) |
| `title` | product name | big title |
| `price`, `was` | product.json | price line, `was` struck through |
| `cta` | product/brand `cta` or "Shop now" | pill button, pulses on the beat |
| `sub` | brand `handle` | handle or link under the button |
| `logo` | true | show brand logo at the top |
| `transition` | `flash` | into the end card |

## Thumbnail

`thumbnail` (optional): `{"asset": "photos/look-1.jpg", "kicker": "New in", "title": "Linen *Summer* Shirt",
"sub": "100% European linen", "badge": "NEW", "focus": [0.5, 0.4], "logo": true}`. Defaults: the
script's first photo shot, product name (last word emphasised), brand name, product `material` or first
feature, no badge, subject from the analysis. Output `<variant>/thumbnails/<platform>.jpg`; the TikTok
one is the in-app cover, YouTube Shorts and Reels accept it as an uploaded cover.

## Post (posting kit)

`post.caption`, `post.hashtags[]`, `post.link` (shop/product URL), `post.description`
(full ready-to-paste text, optional), `post.per_platform.<platform>` with
`caption`, `hashtags` (count), `extra` (tags put first, e.g. `#shorts`),
`note`. Rendered to `<variant>/post.md` and `<variant>/description.txt` (the TikTok
description: `post.description`, or caption + "Shop: <link>" + hashtags).
`promo.py post <project>` rewrites both without re-rendering.

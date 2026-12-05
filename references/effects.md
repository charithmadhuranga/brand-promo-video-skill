# Effects vocabulary: what each option does and when to use it

## Motion (per shot)

| motion | look | use for |
|---|---|---|
| `snap-zoom` | starts 22 % zoomed, snaps out in 0.35 s, then creeps in | the hook, reveals on a drop |
| `beat-zoom` | small zoom kick on every beat | photo flurries, energetic cuts |
| `push-in` | slow 10 % zoom in | details, features, clips (default for clips) |
| `pull-out` | slow zoom out | reveals ("the full look"), endings |
| `pan-left/right/up/down` | slow pan across a 16 % crop | tall/wide photos, fabric, flat-lays |
| `shake` | handheld/impact shake that settles | hype moments, street style; sparingly |
| `tilt` | slow 4° roll | playful, editorial |
| `drift` | slight zoom + diagonal drift (default for photos) | anything that would otherwise be static |
| `float` | gentle bob and sway | `card` layouts: packaging, product on colour |
| `none` | static | rarely; static shots read as dead on social |

## Transitions (into a shot, centred on the beat)

| transition | length | use for |
|---|---|---|
| `cut` | 0 | most edits (on the beat, it already feels intentional) |
| `flash` | 0.22 s | drops, reveals, price, end card |
| `whip-left/right/up/down` | 0.26 s | outfit changes, energy shifts (motion-blurred slide) |
| `slide-left/right` | 0.3 s | clean sequential reveals (no blur) |
| `zoom` | 0.3 s | punch into a detail, scene changes |
| `glitch` | 0.2 s | streetwear, tech, night |
| `wipe` | 0.36 s | diagonal wipe with a brand-accent bar: section changes, offers |
| `fade` | 0.35 s | premium/slow edits only |

Transitions are clamped to 60 % of the shorter neighbouring shot.

## FX (per shot)

| fx | look |
|---|---|
| `flash` | white flash fading out over 0.18 s at the shot start |
| `glitch` | RGB split + torn scanlines for 0.3 s |
| `bw` | black and white shot (colour pop before/after) |
| `blur-in` | starts blurred, sharpens in 0.4 s |
| `strobe` | brightness kick on every beat |

## Grades (whole video or per shot)

`clean` (light contrast) · `warm` (sun, summer, linen, leather) · `cool` (sport,
tech, denim) · `film` (lifted blacks, warm highs, teal shadows, grain: premium) ·
`moody` (desaturated, deep: streetwear, night) · `vivid` (saturated, punchy: color-blocking, kids, beauty) · `bw` · `none`.

## Text styles

| style | look | voice |
|---|---|---|
| `pop` | bold words pop in one by one with overshoot; `*emphasis*` on an accent block that wipes in; hook emphasis pulses | playful, energetic (default) |
| `box` | TikTok-native: each line on a white rounded box, dark text, emphasis in accent | casual, UGC, features |
| `outline` | big caps, thick outline, words appear one by one, current word in accent (caption style) | POV, storytelling, hype |
| `beat` | one huge word per beat, punch-scaled on the hit, alternating text/accent colour | titles, drops, launches |
| `minimal` | small letter-spaced caps with an accent hairline, soft fade | premium, luxury, details |
| `type` | typewriter with a block cursor | techy, "notes app" vibe, lists |

`sub` lines are always the body font. Text auto-shrinks to fit the platform's
safe zone and never wraps a lone last word.

## Overlays

- `sticker`: `burst` (spiky star, slowly spinning), `pill`, `circle`; pops in
  with overshoot and wobbles; moved off any headline automatically.
- `price`: dark panel, optional label, `was` price with an animated strike-through,
  `now` price pops in accent.
- End card: logo → product card → title → price → CTA pill (pulses on the beat) → handle.
- Logo bug: small logo top-left (brand `logo_bug` / style `logo_bug`); top-positioned
  text moves down to clear it.

## Layouts

- `fill`: crops to the frame around the detected subject (or `focus`).
- `fit`: whole image with rounded corners on a blurred, darkened copy of
  itself (auto for landscape media in vertical frames).
- `card`: smaller floating card with a drop shadow on the brand background with an
  accent glow (packaging, flat-lays, product shots on white).

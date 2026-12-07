# Writing the script: how to make a promo people don't scroll past

The script is the creative decision; rendering is mechanical. Spend your
effort here. Output per product: `output/<id>/scripts/A.json` and `B.json`
(fields: `script-format.md`), then `promo.py plan` turns each into a
storyboard `.md` for the user.

## Step 1: Read the assets (do not skip)

Open `output/<id>/analysis/photos.jpg`, `clips.jpg`, `music.png` and skim
`analysis.json`. Write down:

- **Hero shot**: the single most striking visual (movement, colour, a face, the
  product in use). It becomes shot 1. A clip beats a photo for the hook.
- **Detail shots**: texture, stitching, hardware, labels, fabric in motion.
- **Context shots**: on-model, outfits, the product being used or worn.
- **Packaging**: a box, bag or tag means you have an unboxing or "gift" beat.
- **Clip windows**: `best_windows` give moving, sharp ranges. Use them for
  `in`. `cuts` inside a clip are existing edits; don't straddle them.
- **Music**: `bpm`, `beat_seconds`, `drops` (strongest first),
  `windows["15"/"20"/"30"]` = best-energy start for that length,
  `suggested_start`. The video starts at `music.start`, so pick the drop for
  a hook that hits hard, or a window that builds into a drop placed on your
  reveal shot.
- **Facts** from `product.json` (`material`, `description`, `price`, `compare_at`, `offer`, `features`,
  `cta`, `link`, `notes`) and `brand.json` (`voice`, `tagline`, `handle`). These
  are the only claims you may make.
- **Photo quality**: `low_res` → keep it short/small (fit/card layout);
  `brightness > 0.6` → text gets an automatic scrim, but prefer `box` style
  or emphasis blocks on very bright shots.

## Step 2: Pick a format (one per variant; A and B must differ)

| Format | Shape (beats at ~120 BPM) | Best when |
|---|---|---|
| **Beat-drop lookbook** | hook 4 → flurry of 4–8 photos × 1 beat (`beat-zoom`, one headline spanning them with `text_span`) → 2–3 feature shots × 4 → end 6 | many photos, energetic track |
| **Outfit transition** | same framing, different looks, cut on every beat with `flash` / `whip` / `zoom` transitions; text "1 shirt, *3 ways*" | several on-model looks |
| **The details** (premium) | slow `push-in`/`pan` close-ups × 4–8 beats, `minimal` text, `fade`, `film` grade, beat words title | luxury, texture, craftsmanship |
| **Unboxing / ASMR** | packaging first (`card` layout, `float`), reveal the product on the drop with `snap-zoom` + `flash` | packaging photos/clips |
| **Problem → fix** | shot 1 text names the pain ("Linen that *doesn't wrinkle*?" only if true), then proof shots, then product | feature with a clear benefit |
| **Price reveal / offer** | build 3–4 shots, then the `price` tag with `was` struck through on a downbeat, sticker with the offer | real price/offer in product.json |
| **POV story** | `outline` caption style, "POV: …" hook, natural clip footage | lifestyle clips |
| **Drop / launch** | `beat` words on the beats: "NEW · DROP · *FRIDAY*" (only real dates), countdown-style fast cuts | launches |

## Step 3: Write the hook (the first 1–2 s decides everything)

Rules: ≤ 6 words, a reason to keep watching, true, one `*emphasis*` on the
payoff word. Hook formulas that work for fashion and products:

- **POV:** "POV: you found *your summer shirt*"
- **Curiosity:** "Wait for the *details*" / "Watch the *fabric*"
- **Direct value:** "*Linen* that breathes" (feature from product.json)
- **Identity:** "For people who hate *ironing*" (only if the product supports it)
- **Drop:** "Just *dropped*" / "NEW · LINEN · *SHIRT*" (`beat` style)
- **Number:** "1 shirt, *3 looks*" (only if you show 3 looks)
- **Price:** "Under *$50*" (only if price < 50)
- **Question:** "Ever seen linen *move* like this?"

Pair the hook with the hero shot + `snap-zoom` or `shake` + `flash` fx,
starting exactly on the music's drop (`music.start` = a drop). Optional
sticker ("NEW", the real offer) on shot 1 or the price shot.

## Step 4: Beat map and pacing

- Beat length = `analysis.music.beat_seconds`. At 120 BPM, 1 beat = 0.5 s and 1 bar
  (4 beats) = 2 s.
- **Hook**: 3–4 beats (≈ 1.5–2 s). **Flurry cuts**: 1 beat (0.5 beat only above
  ~2 visuals per second of music energy). **Feature/detail shots**: 4 beats (2 bars when
  the track is slow). **End card**: ≥ 2.5 s (6–8 beats at 120+ BPM, 4 at < 100 BPM).
- Total: 12–25 s for TikTok/Reels/Shorts; 30 s max. 7–14 shots.
- Change something on every cut: framing (wide → close), subject, motion
  direction, or colour. Never two near-identical shots back to back unless
  it's a deliberate outfit transition.
- Put the biggest moment (reveal, price, packaging opening) on a **downbeat**,
  ideally a drop. Use hard `cut`s for most edits; save a few special transitions
  (`whip`, `flash`, `zoom`, `glitch`, `wipe`) for section changes: roughly 1 per 3–4 cuts.
- Text lives across a flurry with `text_span`, not on every shot.

## Step 5: On-screen text

- ≤ 6 words per headline, ≤ 2 lines; a `sub` line only when it adds info.
- One `*emphasis*` run per headline, on the payoff word, not the brand name.
- Text appears on maybe 50–70 % of shots; let the product breathe.
- Mix at most two text styles per video (e.g. `pop` + `box`, or `beat` +
  `minimal`). Match the brand voice: playful → `pop`/`box`/`outline`; premium →
  `minimal`/`beat`; techy → `type`.
- Features from product.json can be shortened ("100% European linen" →
  "*European* linen") but never changed in meaning.
- No emoji on screen, no hashtags on screen, no URLs except on the end card.
- Prices: copy them exactly as in product.json ("LKR 4,900", "$49").

## Step 6: Look and feel

- Grade by brand: streetwear → `vivid`/`moody`; summer/linen → `warm`;
  premium → `film`/`clean`; monochrome brand → `bw`; tech/sport → `cool`.
- `beat_pulse: true` for energetic edits (text breathes on every beat).
- Layout: `fill` for vertical shots; landscape photos/clips automatically `fit`
  on their own blur; packaging and flat-lays look premium as `card`.
- `logo_bug` only if the brand asks: it clutters the hook. The end card
  always shows the logo.

## Step 7: Two variants (A/B)

Variant A and B must differ in **hook and format**, not just text: e.g. A =
beat-drop lookbook with a POV hook, B = the details with a beat-words title.
Both end on the same CTA so results are comparable. Name them by the idea:
`A.json`, `B.json` (or `A-drop.json`, `B-details.json`; the stem is the variant).

## Step 8: The post

Fill `post.caption` (1–2 lines, the hook rephrased + CTA + link), `post.hashtags`
(3–8: brand, product, category, and 2–3 broad ones like #ootd #newin; never
irrelevant trending tags), and per-platform overrides if needed. Emoji are fine
here.

## Self-check before `plan`

- [ ] Shot 1 is the strongest visual and the hook is ≤ 6 words and true.
- [ ] Music starts on a drop/downbeat; total 12–30 s.
- [ ] Every claim, price and offer appears in product.json/brand.json.
- [ ] ≤ 2 text styles; each headline has ≤ 1 emphasis run.
- [ ] Special transitions are the exception, not every cut.
- [ ] End card: title, price (if any), one CTA, handle or link.
- [ ] A and B differ in hook and format.

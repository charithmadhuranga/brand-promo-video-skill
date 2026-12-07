"""Designed thumbnails (cover images) per platform: `<variant>/thumbnails/<platform>.jpg`.

A frame grab (covers/) is often mid-motion or mid-transition. The thumbnail is
composed instead: the hero image cropped to the canvas around its subject,
a soft gradient, brand logo, a small kicker line, the big title with an
accent-coloured `*emphasis*`, a sub line and an optional badge, all inside
the platform's safe zone so the app UI never covers them.

Script field (all optional):

    "thumbnail": {"asset": "photos/look-1.jpg", "kicker": "New in",
                  "title": "Linen *Summer* Shirt", "sub": "100% European linen",
                  "badge": "NEW", "focus": [0.5, 0.4], "logo": true}

Defaults: asset = the first photo shot of the script (else the end card image),
title = product name with its last word emphasised, kicker = brand name,
sub = product.json material or its first feature, no badge.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

import overlay as OV
from analyze import load_image
from common import IMAGE_EXT


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _fill(im: Image.Image, W: int, H: int, focus) -> Image.Image:
    """Crop/scale to W×H keeping `focus` (0–1) as centred as the image allows."""
    s = max(W / im.width, H / im.height)
    im = im.resize((max(W, round(im.width * s)), max(H, round(im.height * s))), Image.LANCZOS)
    fx, fy = focus
    x = min(max(0, fx * im.width - W / 2), im.width - W)
    y = min(max(0, fy * im.height - H / 2), im.height - H)
    return im.crop((int(x), int(y), int(x) + W, int(y) + H))


def _gradient(W, H, y0, y1, a0, a1, color=(0, 0, 0)) -> Image.Image:
    g = Image.new("L", (1, H), 0)
    for y in range(H):
        k = 0.0 if y <= y0 else 1.0 if y >= y1 else (y - y0) / max(1, y1 - y0)
        k = k * k * (3 - 2 * k)
        g.putpixel((0, y), int(255 * (a0 + (a1 - a0) * k)))
    lay = Image.new("RGBA", (W, H), color + (0,))
    lay.putalpha(g.resize((W, H)))
    return lay


def default_spec(prod, script: dict, analysis: dict) -> dict:
    meta = prod.meta
    asset = None
    for s in script.get("shots", []):
        a = s.get("asset", "")
        if Path(a).suffix.lower() in IMAGE_EXT and not a.startswith("packaging"):
            asset = a
            break
    asset = asset or (script.get("end") or {}).get("asset")
    name = meta.get("name") or prod.name
    words = name.split()
    title = " ".join(words[:-1] + [f"*{words[-1]}*"]) if len(words) > 1 else f"*{name}*"
    sub = meta.get("material") or (meta.get("features") or [""])[0]
    spec = {"asset": asset, "title": title, "kicker": prod.project.brand.get("name", ""),
            "sub": sub, "badge": "", "logo": True}
    spec.update(script.get("thumbnail") or {})
    if spec.get("asset") and "focus" not in spec:
        rel = spec["asset"]
        for ph in analysis.get("photos", []):
            if ph.get("file") == rel:
                x, y, w, h = ph["subject"]
                spec["focus"] = [x + w / 2, y + h * 0.42]      # faces/necklines sit high
                break
    spec.setdefault("focus", [0.5, 0.4])
    return spec


def render(prod, spec: dict, colors: dict, fonts, logo: Path | None, W: int, H: int, safe: dict,
           out: Path, fallback_frame: Path | None = None):
    src = None
    if spec.get("asset"):
        try:
            src = prod.resolve(spec["asset"])
        except SystemExit:
            src = None
    base = load_image(src) if src else (Image.open(fallback_frame).convert("RGB") if fallback_frame else
                                        Image.new("RGB", (W, H), _hex(colors["background"])))
    cv = _fill(ImageOps.exif_transpose(base), W, H, spec["focus"]).convert("RGBA")
    s = W / 1080.0
    ctx = OV.Ctx(W, H, safe, fonts, colors, [], None)
    acc, txt = _hex(colors["accent"]), _hex(colors["text"])

    # text block (kicker / title / sub), bottom-anchored inside the safe zone
    words = OV.parse(spec.get("title", ""))
    max_w = (ctx.x1 - ctx.x0) - 24 * s
    tall = min(1.0, (H / W) / 1.78)                # 9:16 → 1, 4:5 → 0.7: titles scale with the canvas
    size = 128 * max(0.72, tall)
    f, lines, lh, space = OV.fit_words(ctx, words, "display", size, max_w, 2, (ctx.y1 - ctx.y0) * 0.3, 1.02)
    if len(lines) > 2 or f.size < 60 * s:
        f, lines, lh, space = OV.fit_words(ctx, words, "display", size, max_w, 3, (ctx.y1 - ctx.y0) * 0.34, 1.02)
    kicker = (spec.get("kicker") or "").upper()
    ks = 34
    fk = ctx.font("body", ks)
    while kicker and ks > 18 and fk.getlength(kicker) * 1.4 + 220 * s > max_w:   # tracking + hairlines
        ks -= 2
        fk = ctx.font("body", ks)
    fs = ctx.font("body", 40)
    sub = OV.clean(spec.get("sub") or "")
    lg = None
    if spec.get("logo", True) and logo:              # logo sits in the text block, never on a face
        lg = OV.load_image_rgba(logo)
        lw = int(W * 0.30 * max(0.8, tall))
        lg = lg.resize((lw, max(1, int(lg.height * lw / lg.width))), Image.LANCZOS)
    lgh = (lg.height + 18 * s) if lg else 0
    kh = (fk.size * 1.9) if kicker else 0
    sh = (fs.size * 1.7) if sub else 0
    block_h = lgh + kh + lh * len(lines) + sh
    y_bottom = ctx.y1 - 36 * s
    top = y_bottom - block_h

    # dark gradient under the text block
    cv.alpha_composite(_gradient(W, H, int(top - 0.18 * H), int(top + block_h * 0.4), 0.0, 0.8))

    cx = (ctx.x0 + ctx.x1) / 2
    y = top
    if lg:
        OV.put(cv, lg, cx, y + lg.height / 2)
        y += lgh
    if kicker:
        sp = OV.text_sprite(kicker, fk, acc, shadow=0.6, tracking=0.28)
        OV.put(cv, sp, cx, y + fk.size * 0.7)
        d = ImageDraw.Draw(cv)
        tw = sp.info["text_w"]
        for sgn in (-1, 1):                        # hairlines either side
            x0 = cx + sgn * (tw / 2 + 22 * s)
            d.line([(x0, y + fk.size * 0.75), (x0 + sgn * 60 * s, y + fk.size * 0.75)], fill=acc + (255,),
                   width=max(1, int(3 * s)))
        y += kh
    for ln in lines:
        widths = [f.getlength(w) for w, _ in ln]
        lw = sum(widths) + space * (len(ln) - 1)
        x = cx - lw / 2
        for (w, e), ww in zip(ln, widths):
            sp = OV.text_sprite(w, f, acc if e else txt, shadow=0.7)
            OV.put(cv, sp, x + ww / 2, y + lh / 2)
            x += ww + space
        y += lh
    if sub:
        sp = OV.text_sprite(sub, fs, txt, shadow=0.7)
        OV.put(cv, sp, cx, y + fs.size * 0.95)

    if spec.get("badge"):
        fb = ctx.font("body", 36)
        sp = OV.text_sprite(spec["badge"].upper(), fb, _hex(colors["background"]), shadow=0, tracking=0.12)
        pill = OV.rrect(sp.width + 26 * s, fb.size * 1.9, fb.size * 0.95, acc)
        pill.alpha_composite(sp, (int((pill.width - sp.width) / 2), int((pill.height - sp.height) / 2)))
        OV.put(cv, pill, ctx.x1 - pill.width / 2 - 8 * s, ctx.y0 + 30 * s + pill.height / 2)

    out.parent.mkdir(parents=True, exist_ok=True)
    cv.convert("RGB").save(out, quality=92)
    return out

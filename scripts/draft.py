"""Baseline scripts from the analysis: a working starting point, not the final
creative. The agent is expected to rewrite them after looking at the contact
sheets (references/script-writing.md). Copy here is deliberately fact-safe:
it only states what product.json / brand.json say (no invented discounts,
"sold out" claims or reviews).

Variant A "drop":    beat-cut lookbook — snap-zoom hook on the drop, photo
                     flurry one beat each, feature beats, price, end card.
Variant B "details": slower, premium — beat-word hook, close-ups with
                     minimal type, packaging on a card, film grade.
"""

from __future__ import annotations

import math
import zlib

from common import Product, save_json


def _category(prod: Product) -> str:
    c = prod.meta.get("category")
    if c:
        return c.lower()
    words = prod.name.split()
    return words[-1].lower() if words else "fit"


def end_beats(bs: float) -> int:
    """End card ≥ 2.6 s (time to read the CTA), whole bars where possible."""
    n = math.ceil(2.6 / bs)
    return n + (-n % 4) if n + (-n % 4) <= 3.6 / bs else n + (n % 2)


def pad_to(shots, pool, bs, target, make):
    """Add extra visual beats from the pool until the cut reaches ~target s."""
    total = sum(s.get("beats", 2) for s in shots) * bs
    k = 0
    while total < target and pool and k < 12:
        s = make(pool[k % len(pool)], k)
        shots.append(s)
        total += s["beats"] * bs
        k += 1


def _visuals(a: dict):
    clips = sorted(a.get("clips", []), key=lambda c: -(c["best_windows"][0]["score"] if c["best_windows"] else 0))
    photos = sorted([p for p in a.get("photos", []) if p["kind"] == "photo"], key=lambda p: -p["sharpness"])
    pack = [p for p in a.get("photos", []) if p["kind"] == "packaging"]
    return clips, photos, pack


def _clip_shot(c, wi=0, **kw):
    w = c["best_windows"][min(wi, len(c["best_windows"]) - 1)] if c["best_windows"] else {"from": 0}
    return {"asset": c["file"], "in": w["from"], **kw}


def _post(prod: Product, brand: dict) -> dict:
    meta = prod.meta
    name = prod.name
    tag = lambda s: "#" + "".join(ch for ch in s.title() if ch.isalnum())
    tags = [tag(brand["name"])] if brand.get("name") else []
    tags += [tag(name)] + list(meta.get("hashtags", []))
    generic = ["#fashion", "#ootd", "#newin", "#styleinspo", "#outfitideas"]
    tags += [t for t in generic if t not in tags]
    feats = meta.get("features", [])
    line = feats[0] if feats else (brand.get("tagline") or "")
    cta = meta.get("cta") or brand.get("cta") or "Shop now"
    link = meta.get("link") or brand.get("website", "")
    caption = f"{name}" + (f" — {line}." if line else ".") + f" {cta}" + (f" → {link}" if link else "")
    return {"caption": caption,
            "hashtags": tags[:8],
            "per_platform": {
                "tiktok": {"hashtags": 5, "note": "Add a trending sound in-app only if you have rights; keep caption to 1 line."},
                "instagram-reels": {"hashtags": 5, "note": "Pick the cover in-app; it is cropped to 3:4 on the grid."},
                "youtube-shorts": {"hashtags": 3, "extra": ["#shorts"], "note": "Title = the hook line."},
                "facebook-reels": {"hashtags": 3, "note": "Add the shop link in the caption."},
                "instagram-feed": {"hashtags": 5},
                "facebook-feed": {"hashtags": 2, "note": "Boost-ready: 4:5 with CTA on the end card."}}}


def draft_a(prod: Product, a: dict, brand: dict) -> dict:
    clips, photos, pack = _visuals(a)
    meta = prod.meta
    bs = (a.get("music") or {}).get("beat_seconds", 0.5)
    hero_beats = max(2, round(1.9 / bs))          # ≈ 2 s hook
    unit = 2 if bs < 0.55 else 1                  # beats per flurry cut
    cat = _category(prod)
    hooks = [f"POV: your new *{cat}*", f"{prod.name} just *dropped*", f"Your {cat}, *upgraded*",
             "Wait for the *details*"]
    hook = hooks[zlib.crc32(prod.id.encode()) % len(hooks)]
    shots = []
    if clips:
        shots.append(_clip_shot(clips[0], motion="snap-zoom", fx=["flash"], beats=hero_beats,
                                text=hook, text_pos="upper"))
    elif photos:
        shots.append({"asset": photos[0]["file"], "motion": "snap-zoom", "fx": ["flash"], "beats": hero_beats,
                      "text": hook, "text_pos": "upper"})
    # flurry: up to 4 photos, one cut per beat-unit, one headline across all of them
    fl = photos[:4] if len(photos) >= 2 else []
    for j, p in enumerate(fl):
        s = {"asset": p["file"], "beats": unit, "motion": "beat-zoom", "transition": "cut"}
        if j == 0:
            s.update(text=f"*{prod.name}*", text_pos="lower", text_span=len(fl), fx=["flash"])
        shots.append(s)
    feats = list(meta.get("features", []))[:3]
    trans = ["whip-left", "zoom", "whip-right", "glitch"]
    pool = [("clip", c, 1) for c in clips[1:]] + [("clip", c, 1) for c in clips[:1]] + \
           [("photo", p, 0) for p in photos[4:] + photos[:4]]
    for j, f in enumerate(feats):
        kind, item, wi = pool[j % len(pool)] if pool else (None, None, 0)
        if not item:
            break
        base = {"beats": 2 * unit + (2 if unit == 1 else 0), "transition": trans[j % len(trans)],
                "text": f, "text_style": "box", "text_pos": "lower"}
        if kind == "clip":
            shots.append(_clip_shot(item, wi, motion="push-in", **base))
        else:
            shots.append({"asset": item["file"], "motion": "push-in", **base})
    extra = [p for p in photos] + [c for c in clips]
    pad_to(shots, extra, bs, 10.0,
           lambda it, k: (_clip_shot(it, k + 1, motion="shake" if k % 2 else "push-in", beats=2 * unit,
                                     transition=["whip-left", "cut", "zoom"][k % 3])
                          if it in clips else
                          {"asset": it["file"], "motion": ["pan-left", "push-in", "pan-right"][k % 3],
                           "beats": 2 * unit, "transition": ["cut", "whip-right", "flash"][k % 3]}))
    if pack:
        shots.append({"asset": pack[0]["file"], "layout": "card", "motion": "float", "beats": 4 if bs < 0.6 else 2,
                      "transition": "whip-up", "text": "The *unboxing*", "text_style": "pop", "text_pos": "top"})
    if meta.get("price") and photos:
        price = {"now": meta["price"]}
        if meta.get("compare_at"):
            price["was"] = meta["compare_at"]
        if meta.get("offer"):
            price["label"] = meta["offer"]
        shots.append({"asset": photos[0]["file"], "motion": "push-in", "beats": 4 if bs < 0.6 else 2,
                      "transition": "flash", "price": price})
    if meta.get("offer") and shots:
        shots[0]["sticker"] = {"text": "NEW" if "new" in meta["offer"].lower() else "DROP", "style": "burst",
                               "pos": "top-right"}
    end_asset = pack[0]["file"] if pack else (photos[0]["file"] if photos else None)
    return {
        "variant": "A",
        "title": f"{prod.name} — beat drop",
        "concept": "High-energy lookbook cut on every beat: hook lands on the drop, photo flurry, "
                   "features, price, CTA.",
        "hook": hook,
        "music": {"start": (a.get("music") or {}).get("suggested_start", 0.0)},
        "style": {"grade": "vivid", "text_style": "pop", "transition": "cut", "beat_pulse": True,
                  "vignette": 0.2},
        "shots": shots,
        "end": {"beats": end_beats(bs), "asset": end_asset, "bg": "blur"},
        "post": _post(prod, brand),
    }


def draft_b(prod: Product, a: dict, brand: dict) -> dict:
    clips, photos, pack = _visuals(a)
    meta = prod.meta
    bs = (a.get("music") or {}).get("beat_seconds", 0.5)
    slow = max(2, round(2.6 / bs))
    words = prod.name.split()[:3]
    shots = []
    first = photos[0] if photos else None
    if clips:
        shots.append(_clip_shot(clips[0], motion="push-in", beats=len(words) + 1,
                                text="NEW " + " ".join(words), text_style="beat"))
    elif first:
        shots.append({"asset": first["file"], "motion": "push-in", "beats": len(words) + 1,
                      "text": "NEW " + " ".join(words), "text_style": "beat"})
    feats = list(meta.get("features", []))[:3] or [brand.get("tagline", "")]
    srcs = [("photo", p) for p in photos[1:]] + [("clip", c) for c in clips[1:]] + [("photo", p) for p in photos[:1]]
    motions = ["pan-left", "pull-out", "pan-up", "drift"]
    for j, f in enumerate(f for f in feats if f):
        if not srcs:
            break
        kind, item = srcs[j % len(srcs)]
        base = {"beats": slow, "transition": "fade" if j % 2 == 0 else "zoom", "motion": motions[j % len(motions)],
                "text": f, "text_style": "minimal", "text_pos": "lower"}
        shots.append(_clip_shot(item, 0, **base) if kind == "clip" else {"asset": item["file"], **base})
    extra = photos + clips
    pad_to(shots, extra, bs, 11.0,
           lambda it, k: (_clip_shot(it, k, motion="push-in", beats=slow, transition="fade")
                          if it in clips else
                          {"asset": it["file"], "motion": ["drift", "pan-right", "push-in"][k % 3],
                           "beats": slow, "transition": "fade"}))
    for p in pack[:2]:
        shots.append({"asset": p["file"], "layout": "card", "motion": "float", "beats": slow, "transition": "fade",
                      "text": "Made to be gifted" if meta.get("giftable") else "Packed with care",
                      "text_style": "minimal", "text_pos": "top"})
    end_asset = pack[0]["file"] if pack else (photos[0]["file"] if photos else None)
    return {
        "variant": "B",
        "title": f"{prod.name} — the details",
        "concept": "Premium, slower edit: beat-word title, close-up details with minimal type, packaging, "
                   "film grade.",
        "hook": "NEW " + " ".join(words),
        "music": {"start": (a.get("music") or {}).get("windows", {}).get("20",
                  (a.get("music") or {}).get("suggested_start", 0.0))},
        "style": {"grade": "film", "text_style": "minimal", "transition": "fade", "beat_pulse": False,
                  "vignette": 0.25},
        "shots": shots,
        "end": {"beats": end_beats(bs), "asset": end_asset, "bg": "brand", "transition": "fade"},
        "post": _post(prod, brand),
    }


def write_drafts(prod: Product, analysis: dict, force: bool = False) -> list:
    brand = prod.project.brand
    out = []
    for fn, name in ((draft_a, "A"), (draft_b, "B")):
        p = prod.script_path(name)
        if p.exists() and not force:
            print(f"  keep {p.relative_to(prod.project.root)} (exists; --force to overwrite)")
            continue
        script = fn(prod, analysis, brand)
        if not script["shots"]:
            print(f"  [{prod.id}] no usable visuals: add photos/ or clips/")
            continue
        save_json(p, script)
        out.append(p)
        print(f"  wrote {p.relative_to(prod.project.root)}")
    return out

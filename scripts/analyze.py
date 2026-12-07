"""Analyse one product's assets → output/<id>/analysis/analysis.json + contact sheets.

The agent writing the script MUST look at the sheets (photos.jpg, clips.jpg,
music.png): numbers say where the motion and the drop are, only the
pictures say which shot is the hero.

Per photo: size, orientation, brightness, sharpness, dominant colours, and a
subject box (where the product is, against the background) used as the
default crop focus. Per clip: duration, fps, motion per 0.25 s, sharpness,
hard cuts inside the clip, and the best 1.5–3 s windows (moving, sharp).
Music: tempo, beats, downbeats, drops, best windows (music.py).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

import music as M
from common import Product, media_info, save_json


def load_image(p: Path) -> Image.Image:
    im = Image.open(p)
    im = ImageOps.exif_transpose(im)          # phone photos are stored sideways
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    return im.convert("RGB")


def _sharpness(gray: np.ndarray) -> float:
    g = gray.astype(np.float32)
    lap = (-4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:])
    return float(lap.var())


def subject_box(im: Image.Image) -> list[float]:
    """Normalised [x, y, w, h] of whatever differs from the border colour
    (the product on a studio/plain background); whole frame if busy."""
    small = im.copy()
    small.thumbnail((256, 256))
    a = np.asarray(small).astype(np.int16)
    h, w, _ = a.shape
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    bg = np.median(border, axis=0)
    dist = np.abs(a - bg).sum(axis=2)
    mask = dist > 60
    if mask.mean() < 0.02 or mask.mean() > 0.9:
        return [0.0, 0.0, 1.0, 1.0]
    ys, xs = np.nonzero(mask)
    x0, x1 = np.percentile(xs, [2, 98])
    y0, y1 = np.percentile(ys, [2, 98])
    return [round(x0 / w, 3), round(y0 / h, 3), round((x1 - x0) / w, 3), round((y1 - y0) / h, 3)]


def analyze_photo(p: Path, kind: str) -> dict:
    im = load_image(p)
    w, h = im.size
    g = im.copy()
    g.thumbnail((512, 512))
    gray = np.asarray(g.convert("L"))
    pal = g.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
    counts = sorted(pal.getcolors(), reverse=True)
    palette = pal.getpalette()
    colors = ["#%02x%02x%02x" % tuple(palette[i * 3:i * 3 + 3]) for _, i in counts[:5]]
    return {"kind": kind, "w": w, "h": h, "aspect": round(w / h, 3),
            "orientation": "portrait" if h > w * 1.05 else "landscape" if w > h * 1.05 else "square",
            "brightness": round(float(gray.mean()) / 255, 3),
            "sharpness": round(_sharpness(gray), 1),
            "colors": colors, "subject": subject_box(im),
            "low_res": min(w, h) < 900}


def _gray_frames(p: Path, fps: float, info: dict, width: int = 160) -> np.ndarray:
    w = width
    h = max(2, int(round(width * info["h"] / max(info["w"], 1) / 2)) * 2)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-vf",
                        f"fps={fps},scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                       capture_output=True)
    n = len(r.stdout) // (w * h)
    return np.frombuffer(r.stdout[: n * w * h], np.uint8).reshape(n, h, w)


def analyze_clip(p: Path) -> dict:
    info = media_info(p)
    fps = 4.0
    frames = _gray_frames(p, fps, info)
    motion, sharp, cuts = [], [], []
    for i in range(len(frames)):
        sharp.append(_sharpness(frames[i]))
        if i:
            d = float(np.abs(frames[i].astype(np.int16) - frames[i - 1]).mean())
            motion.append(d)
    motion = [0.0] + motion
    m = np.array(motion)
    if len(m) > 4:
        thr = max(30.0, np.median(m) * 6)
        cuts = [round(i / fps, 2) for i in range(1, len(m)) if m[i] > thr]
    s = np.array(sharp) if sharp else np.zeros(1)
    # best windows: lots of (but not chaotic) motion, sharp, no cut inside
    wins = []
    for L in (1.5, 2.0, 3.0):
        k = int(L * fps)
        if len(m) <= k:
            continue
        for i in range(0, len(m) - k):
            t0, t1 = i / fps, (i + k) / fps
            if any(t0 < c < t1 for c in cuts):
                continue
            mot = float(np.clip(m[i:i + k].mean(), 0, 25))
            score = mot / 25 + 0.5 * float(s[i:i + k].mean() / (s.max() + 1e-9))
            wins.append((score, round(t0, 2), round(t1, 2), round(mot, 2)))
    wins.sort(reverse=True)
    best = []
    for sc, a, b, mot in wins:
        if all(b <= x["from"] or a >= x["to"] for x in best):
            best.append({"from": a, "to": b, "motion": mot, "score": round(sc, 3)})
        if len(best) == 4:
            break
    return {"kind": "clip", "w": info["w"], "h": info["h"], "fps": info["fps"],
            "duration": round(info["duration"], 3), "has_audio": info["has_audio"],
            "orientation": "portrait" if info["h"] > info["w"] * 1.05 else
            "landscape" if info["w"] > info["h"] * 1.05 else "square",
            "motion": [round(x, 1) for x in motion], "motion_step": 1 / fps,
            "cuts": cuts, "best_windows": best,
            "low_res": min(info["w"], info["h"]) < 720}


# ------------------------------------------------------------ contact sheets
def _font(size):
    for name in ("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _label(im: Image.Image, text: str, size=22):
    d = ImageDraw.Draw(im)
    f = _font(size)
    w = d.textlength(text, font=f)
    d.rectangle([0, 0, w + 14, size + 12], fill=(0, 0, 0))
    d.text((7, 5), text, fill=(255, 220, 80), font=f)


def photo_sheet(items: list[tuple[str, Path]], out: Path, cell=300):
    if not items:
        return
    cols = min(4, len(items))
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (cell + 10) + 10, rows * (cell + 10) + 10), (24, 24, 24))
    for i, (label, p) in enumerate(items):
        im = load_image(p)
        im.thumbnail((cell, cell))
        tile = Image.new("RGB", (cell, cell), (40, 40, 40))
        tile.paste(im, ((cell - im.width) // 2, (cell - im.height) // 2))
        _label(tile, label, 18)
        sheet.paste(tile, (10 + (i % cols) * (cell + 10), 10 + (i // cols) * (cell + 10)))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)


def clip_sheet(items: list[tuple[str, Path, dict]], out: Path, n=6, cell_h=260):
    if not items:
        return
    strips = []
    for label, p, info in items:
        d = max(info["duration"], 0.1)
        tiles = []
        for k in range(n):
            t = d * (k + 0.5) / n
            r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(p), "-frames:v", "1",
                                "-vf", f"scale=-2:{cell_h}", "-f", "image2pipe", "-vcodec", "png", "-"],
                               capture_output=True)
            try:
                from io import BytesIO
                im = Image.open(BytesIO(r.stdout)).convert("RGB")
            except Exception:
                im = Image.new("RGB", (cell_h * 9 // 16, cell_h), (40, 40, 40))
            _label(im, f"{t:.1f}s", 16)
            tiles.append(im)
        w = sum(t.width for t in tiles) + 6 * (len(tiles) - 1)
        strip = Image.new("RGB", (w, cell_h + 34), (24, 24, 24))
        x = 0
        for t in tiles:
            strip.paste(t, (x, 34))
            x += t.width + 6
        best = ", ".join(f"{b['from']}-{b['to']}s" for b in info["best_windows"][:3])
        ImageDraw.Draw(strip).text((4, 6), f"{label}  {d:.1f}s  {info['w']}x{info['h']}  best: {best}",
                                   fill=(255, 220, 80), font=_font(20))
        strips.append(strip)
    W = max(s.width for s in strips) + 20
    H = sum(s.height for s in strips) + 10 * (len(strips) + 1)
    sheet = Image.new("RGB", (W, H), (12, 12, 12))
    y = 10
    for s in strips:
        sheet.paste(s, (10, y))
        y += s.height + 10
    sheet.save(out, quality=85)


def music_sheet(m: dict, out: Path, W=1600, H=360):
    im = Image.new("RGB", (W, H), (16, 16, 20))
    d = ImageDraw.Draw(im)
    dur = m["duration"] or 1
    sx = (W - 40) / dur
    e = m["energy"]
    pts = [(20 + i * 0.5 * sx, H - 60 - v * (H - 120)) for i, v in enumerate(e)]
    if len(pts) > 1:
        d.polygon([(20, H - 60)] + pts + [(pts[-1][0], H - 60)], fill=(60, 90, 140))
    for b in m["downbeats"]:
        d.line([(20 + b * sx, H - 60), (20 + b * sx, H - 50)], fill=(200, 200, 200))
    for i, t in enumerate(m["drops"]):
        x = 20 + t * sx
        d.line([(x, 40), (x, H - 60)], fill=(255, 80, 60), width=3)
        d.text((x + 4, 40 + 22 * i), f"drop {t:.1f}s", fill=(255, 120, 100), font=_font(18))
    s = m["suggested_start"]
    d.line([(20 + s * sx, 30), (20 + s * sx, H - 60)], fill=(255, 220, 80), width=2)
    for t in range(0, int(dur) + 1, 10):
        d.text((20 + t * sx, H - 40), f"{t}s", fill=(160, 160, 160), font=_font(16))
    d.text((20, 8), f"{Path(m['file']).name}  {m['bpm']:.1f} BPM  beat={m['beat_seconds']:.3f}s  "
                    f"suggested start {s:.2f}s (yellow)  drops (red)", fill=(255, 220, 80), font=_font(20))
    im.save(out)


# ------------------------------------------------------------------ main
def analyze_product(prod: Product) -> dict:
    out = prod.out / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    photos, pack, clips = prod.photos(), prod.packaging(), prod.clips()
    res = {"product": prod.id, "name": prod.name, "meta": prod.meta,
           "photos": [], "clips": [], "music": None, "warnings": []}
    sheet_items = []
    for kind, files, tag in (("photo", photos, "P"), ("packaging", pack, "K")):
        for i, p in enumerate(files, 1):
            a = analyze_photo(p, kind)
            a.update({"file": prod.rel(p), "id": f"{tag}{i}"})
            res["photos"].append(a)
            sheet_items.append((f"{tag}{i} {p.name[:22]}", p))
            if a["low_res"]:
                res["warnings"].append(f"{a['file']}: low resolution {a['w']}x{a['h']} (will look soft)")
    clip_items = []
    for i, p in enumerate(clips, 1):
        a = analyze_clip(p)
        a.update({"file": prod.rel(p), "id": f"C{i}"})
        res["clips"].append(a)
        clip_items.append((f"C{i} {p.name}", p, a))
        if a["low_res"]:
            res["warnings"].append(f"{a['file']}: low resolution {a['w']}x{a['h']}")
    mp = prod.music()
    if mp:
        res["music"] = M.analyze(mp)
        res["music"]["file"] = prod.rel(mp)
        music_sheet({**res["music"], "file": str(mp)}, out / "music.png")
    else:
        res["warnings"].append("no music: add an mp3/wav/m4a to products/<id>/music/ or music/ "
                               "(video falls back to a 120 BPM grid and a silent track)")
    if prod.heic():
        res["warnings"].append(f"HEIC/AVIF files are skipped: {[p.name for p in prod.heic()]} — "
                               "run `promo.py prepare` to convert them to JPG")
    if len(res["photos"]) + len(res["clips"]) < 3:
        res["warnings"].append("fewer than 3 visual assets: the edit will repeat shots")
    photo_sheet(sheet_items, out / "photos.jpg")
    clip_sheet(clip_items, out / "clips.jpg")
    res["sheets"] = {k: str((out / f).relative_to(prod.project.root))
                     for k, f in (("photos", "photos.jpg"), ("clips", "clips.jpg"), ("music", "music.png"))
                     if (out / f).exists()}
    save_json(out / "analysis.json", res)
    return res


def load(prod: Product) -> dict:
    p = prod.out / "analysis" / "analysis.json"
    if not p.exists():
        return analyze_product(prod)
    import json
    return json.loads(p.read_text())

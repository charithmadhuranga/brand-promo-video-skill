"""Prepare a product's assets so every later step can read them.

1. HEIC/HEIF/AVIF → JPG. Phones save HEIC, and files are often renamed
   (`package.png` that is really HEIC), so images are detected by their
   bytes, not their extension. The JPG is written next to the original (EXIF
   rotation applied, longest side ≤ 2880 px) and the original is moved to
   `<product>/_originals/` so it is kept but no longer scanned.
   Decoder: `pillow-heif` (pip) if installed, else `heif-convert`/`heif-dec`
   (libheif) on PATH.

2. Stills from clips (`--stills N`): when a product has few photos, pull the N
   sharpest, well-spread frames of each clip into `photos/stills/`. They give
   the edit more shots (flurries, detail holds, end-card product image) from
   footage the brand already owns.
"""

from __future__ import annotations

import shutil
import subprocess
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from common import HEIC_EXT, IMAGE_EXT, Product, is_heif, media_info

MAX_SIDE = 2880


def _decode_heif(p: Path) -> Image.Image:
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
        return Image.open(p)
    except ImportError:
        pass
    for tool in ("heif-dec", "heif-convert"):
        if shutil.which(tool):
            tmp = p.with_name(f".{p.stem}.decoded.png")
            r = subprocess.run([tool, str(p), str(tmp)], capture_output=True)
            if r.returncode == 0 and tmp.exists():
                im = Image.open(BytesIO(tmp.read_bytes()))
                tmp.unlink()
                return im
    raise RuntimeError("no HEIC decoder: `pip install pillow-heif` (in the skill's venv) "
                       "or install libheif (`heif-convert`)")


def convert_heif(prod: Product) -> list[tuple[Path, Path]]:
    done = []
    for p in sorted(prod.dir.rglob("*")):
        if not p.is_file() or "_originals" in p.parts or p.name.startswith("."):
            continue
        if p.suffix.lower() not in IMAGE_EXT | HEIC_EXT or not is_heif(p):
            continue
        im = ImageOps.exif_transpose(_decode_heif(p)).convert("RGB")
        im.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
        dst = p.with_suffix(".jpg")
        if dst.exists():
            dst = p.with_name(f"{p.stem}-converted.jpg")
        im.save(dst, quality=92)
        keep = prod.dir / "_originals" / p.relative_to(prod.dir)
        keep.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(keep))
        done.append((p, dst))
    return done


def extract_stills(prod: Product, clip: Path, n: int, width: int = 1440) -> list[Path]:
    """n sharp frames spread across the clip → photos/stills/<clip>-<t>.jpg."""
    info = media_info(clip)
    d = info["duration"]
    if d <= 0 or n <= 0:
        return []
    out_dir = prod.dir / "photos" / "stills"
    out_dir.mkdir(parents=True, exist_ok=True)
    # candidate frames every 0.25 s, scored by sharpness, then n picked from n equal segments
    step = 0.25
    w = 160
    h = max(2, int(round(w * info["h"] / max(info["w"], 1) / 2)) * 2)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-vf",
                        f"fps={1 / step},scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                       capture_output=True)
    k = len(r.stdout) // (w * h)
    frames = np.frombuffer(r.stdout[: k * w * h], np.uint8).reshape(k, h, w).astype(np.float32)
    sharp = []
    for i, g in enumerate(frames):
        lap = (-4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]).var()
        motion = float(np.abs(g - frames[i - 1]).mean()) if i else 0.0
        sharp.append(float(lap) / (1.0 + 0.15 * motion))      # prefer sharp, still frames
    if not sharp:
        return []
    picks, seg = [], max(1, len(sharp) // n)
    for s in range(n):
        lo, hi = s * seg, len(sharp) if s == n - 1 else (s + 1) * seg
        # skip the first/last 0.3 s (fades, hand on the record button)
        idx = [i for i in range(lo, hi) if 0.3 <= i * step <= d - 0.3] or list(range(lo, hi))
        if idx:
            picks.append(max(idx, key=lambda i: sharp[i]) * step)
    out = []
    for t in picks:
        dst = out_dir / f"{clip.stem}-{t:05.2f}s.jpg"
        if not dst.exists():
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(clip),
                            "-frames:v", "1", "-vf", f"scale='min({width},iw)':-2", "-q:v", "2", str(dst)],
                           check=True)
        out.append(dst)
    return out


def prepare_product(prod: Product, stills: int = 0, min_visuals: int = 0) -> dict:
    """Convert HEIC, then add stills. `min_visuals`: only add stills while the
    product has fewer photos+clips than this (0 = always when stills > 0)."""
    conv = convert_heif(prod)
    added = []
    if stills > 0 and (not min_visuals or len(prod.photos()) + len(prod.clips()) < min_visuals):
        for c in prod.clips():
            added += extract_stills(prod, c, stills)
    return {"converted": conv, "stills": added}

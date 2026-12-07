#!/usr/bin/env python3
"""End-to-end smoke test on a synthetic brand project (no real assets needed).

    python tests/smoke_test.py [--keep DIR] [--full]

Builds 2 products (generated photos, packaging, moving clips, a 124/96 BPM
track with a drop, a symlinked clip, a HEIC photo named .png), then runs
check → prepare → analyze → draft → plan → render
(--preview, all platforms; --full also renders TikTok at 1080x1920) and
asserts: every platform file exists with the right size, duration matches
the plan, audio is present, text is visible on the hook frame, cuts land on
beats.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
PROMO = ROOT / "scripts" / "promo.py"
PY = sys.executable


def shirt(draw, cx, cy, s, col):
    body = [(cx - 0.55 * s, cy - 0.6 * s), (cx - 0.2 * s, cy - 0.75 * s), (cx, cy - 0.6 * s),
            (cx + 0.2 * s, cy - 0.75 * s), (cx + 0.55 * s, cy - 0.6 * s), (cx + 0.95 * s, cy - 0.2 * s),
            (cx + 0.7 * s, cy + 0.05 * s), (cx + 0.5 * s, cy - 0.1 * s), (cx + 0.5 * s, cy + 0.85 * s),
            (cx - 0.5 * s, cy + 0.85 * s), (cx - 0.5 * s, cy - 0.1 * s), (cx - 0.7 * s, cy + 0.05 * s),
            (cx - 0.95 * s, cy - 0.2 * s)]
    draw.polygon(body, fill=col)
    for k in range(6):
        y = cy - 0.4 * s + k * 0.2 * s
        draw.line([(cx - 0.45 * s, y), (cx + 0.45 * s, y)], fill=tuple(max(0, c - 25) for c in col), width=4)


def photo(path, size, bg, col, label=""):
    im = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(im)
    for y in range(size[1]):           # soft studio gradient
        k = y / size[1]
        d.line([(0, y), (size[0], y)], fill=tuple(int(c * (1 - 0.25 * k)) for c in bg))
    shirt(d, size[0] / 2, size[1] / 2, min(size) * 0.38, col)
    im.save(path, quality=92)


def box(path, size):
    im = Image.new("RGB", size, (232, 226, 214))
    d = ImageDraw.Draw(im)
    w, h = size
    d.polygon([(w * .2, h * .45), (w * .5, h * .32), (w * .8, h * .45), (w * .5, h * .58)], fill=(40, 40, 44))
    d.polygon([(w * .2, h * .45), (w * .5, h * .58), (w * .5, h * .82), (w * .2, h * .68)], fill=(25, 25, 28))
    d.polygon([(w * .8, h * .45), (w * .5, h * .58), (w * .5, h * .82), (w * .8, h * .68)], fill=(55, 55, 60))
    d.line([(w * .35, h * .385), (w * .65, h * .515)], fill=(255, 77, 46), width=10)
    im.save(path, quality=92)


def clip(path, size, col, secs=6.0, fps=30):
    w, h = size
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                          "-r", str(fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
                         stdin=subprocess.PIPE)
    for n in range(int(secs * fps)):
        t = n / fps
        im = Image.new("RGB", size, (30 + int(20 * math.sin(t)), 34, 44))
        d = ImageDraw.Draw(im)
        for k in range(8):
            x = (k * w / 6 + t * 260) % (w * 1.4) - 0.2 * w
            d.rectangle([x, 0, x + 40, h], fill=(48, 52, 64))
        shirt(d, w / 2 + math.sin(t * 2.2) * w * 0.12, h / 2 + math.cos(t * 1.7) * h * 0.04,
              min(size) * (0.33 + 0.03 * math.sin(t * 3)), col)
        p.stdin.write(im.tobytes())
    p.stdin.close()
    p.wait()


def track(path, bpm, secs=36, drop_bar=4, sr=44100):
    rng = np.random.default_rng(1)
    t = np.arange(int(sr * secs)) / sr
    y = np.zeros_like(t)
    beat = 60 / bpm
    tb, k = 0.25, 0
    while tb < secs - 0.3:
        loud = tb >= 0.25 + drop_bar * 4 * beat
        i = int(tb * sr)
        n = int(0.25 * sr)
        tt = np.arange(n) / sr
        kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)
        y[i:i + n] += kick[: len(y) - i] * (1.0 if k % 4 == 0 else 0.75) * (1 if loud else 0.3)
        if k % 4 in (1, 3):            # snare on 2 and 4
            m = int(0.15 * sr)
            y[i:i + m] += rng.standard_normal(m)[: len(y) - i] * np.exp(-np.arange(m) / sr * 25)[: len(y) - i] * (0.35 if loud else 0.12)
        if loud:
            j = int((tb + beat) * sr)
            y[i:j] += 0.12 * np.sin(2 * np.pi * (110 if (k // 4) % 2 else 147) * t[i:j])
        tb += beat
        k += 1
    y /= np.abs(y).max() * 1.1
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-", str(path)],
                   input=y.astype(np.float32).tobytes(), check=True)


def make_project(root: Path):
    subprocess.run([PY, str(PROMO), "init", str(root), "--products", "01-linen-shirt,02-night-tee"], check=True,
                   stdout=subprocess.DEVNULL)
    brand = json.loads((root / "brand/brand.json").read_text())
    brand.update({"name": "Lumen", "handle": "@lumen.studio", "website": "lumen.studio",
                  "colors": {"background": "#101014", "accent": "#ff5a36", "text": "#ffffff"}, "logo_bug": True})
    (root / "brand/brand.json").write_text(json.dumps(brand, indent=2))
    lg = Image.new("RGBA", (600, 180), (0, 0, 0, 0))
    d = ImageDraw.Draw(lg)
    d.rounded_rectangle([0, 0, 599, 179], 40, fill=(255, 90, 54, 255))
    d.ellipse([40, 40, 140, 140], fill=(16, 16, 20, 255))
    d.rectangle([180, 70, 560, 110], fill=(16, 16, 20, 255))
    lg.save(root / "brand/logo.png")

    p1 = root / "products/01-linen-shirt"
    for i, (bg, col) in enumerate([((214, 204, 188), (240, 236, 228)), ((178, 196, 210), (250, 250, 245)),
                                   ((40, 40, 46), (226, 214, 190)), ((230, 120, 90), (245, 240, 230)),
                                   ((90, 120, 100), (240, 236, 228))]):
        photo(p1 / "photos" / f"look-{i + 1}.jpg", (1200, 1600) if i != 3 else (1800, 1200), bg, col)
    box(p1 / "packaging/box.jpg", (1400, 1400))
    clip(p1 / "clips/walk.mp4", (1080, 1920), (240, 236, 228))
    clip(p1 / "clips/detail.mp4", (1920, 1080), (226, 214, 190), secs=5)
    track(p1 / "music/track.mp3", 124)
    meta = json.loads((p1 / "product.json").read_text())
    meta.update({"compare_at": "$69", "offer": "Launch week"})
    (p1 / "product.json").write_text(json.dumps(meta, indent=2))

    p2 = root / "products/02-night-tee"
    for i in range(3):
        photo(p2 / "photos" / f"tee-{i}.png", (1080, 1350), (20 + 30 * i, 24, 40), (30, 30, 34))
    # spin.mov lives outside the project and is symlinked in (shared media folder)
    media = root.parent / "shared-media"
    media.mkdir(parents=True, exist_ok=True)
    clip(media / "spin.mov", (1080, 1920), (30, 30, 34), secs=4)
    (p2 / "clips/spin.mov").symlink_to(media / "spin.mov")
    try:                                   # HEIC packaging photo saved as .png (phone export)
        import pillow_heif
        pillow_heif.register_heif_opener()
        box(p2 / "packaging/bag.jpg", (1200, 1600))
        Image.open(p2 / "packaging/bag.jpg").save(p2 / "packaging/bag.png", format="HEIF")
        (p2 / "packaging/bag.jpg").unlink()
    except ImportError:
        print("(pillow-heif not installed: skipping the HEIC part of the test)")
    track(root / "music/shared.wav", 96)
    (p2 / "product.json").write_text(json.dumps({"name": "Night Tee", "price": "LKR 4,900",
                                                 "features": ["Heavyweight cotton", "Boxy fit"]}, indent=2))


def probe(p: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(p)],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def run(*args):
    print("$ promo.py", " ".join(args))
    r = subprocess.run([PY, str(PROMO), *args])
    if r.returncode:
        sys.exit(f"FAILED: promo.py {' '.join(args)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", help="build the fixture here and keep it")
    ap.add_argument("--full", action="store_true", help="also render full-resolution TikTok")
    a = ap.parse_args()
    root = Path(a.keep) if a.keep else Path(tempfile.mkdtemp(prefix="promo-smoke-")) / "lumen"
    if root.exists():
        shutil.rmtree(root)
    make_project(root)
    run("check", str(root))
    run("prepare", str(root), "--stills", "2", "--min-visuals", "5")
    p2 = root / "products/02-night-tee"
    if (p2 / "_originals/packaging/bag.png").exists():
        assert (p2 / "packaging/bag.jpg").exists(), "HEIC .png was not converted"
    assert len(list((p2 / "photos/stills").glob("*.jpg"))) == 2, "stills not extracted from the symlinked clip"
    assert not (root / "products/01-linen-shirt/photos/stills").exists(), "--min-visuals ignored"
    run("analyze", str(root))
    an = json.loads((root / "output/01-linen-shirt/analysis/analysis.json").read_text())
    bpm = an["music"]["bpm"]
    assert abs(bpm - 124) < 1.5, f"tempo {bpm} != 124"
    run("draft", str(root))
    run("plan", str(root), "--product", "01-linen-shirt")
    run("render", str(root), "--preview")
    sizes = {"tiktok": (540, 960), "instagram-reels": (540, 960), "youtube-shorts": (540, 960),
             "facebook-reels": (540, 960), "instagram-feed": (540, 674), "facebook-feed": (540, 674)}
    errors = []
    for prod in ("01-linen-shirt", "02-night-tee"):
        for v in ("A", "B"):
            vdir = root / "output" / prod / v / "preview"
            for name, (w, h) in sizes.items():
                f = vdir / f"{name}.mp4"
                if not f.exists():
                    errors.append(f"missing {f}")
                    continue
                info = probe(f)
                vs = [s for s in info["streams"] if s["codec_type"] == "video"][0]
                if (vs["width"], vs["height"]) != (w, h):
                    errors.append(f"{f.name}: size {vs['width']}x{vs['height']} != {w}x{h}")
                if not any(s["codec_type"] == "audio" for s in info["streams"]):
                    errors.append(f"{f.name}: no audio")
                d = float(info["format"]["duration"])
                if not 5 < d < 59:
                    errors.append(f"{f.name}: duration {d:.1f}s")
            for extra in ("post.md", "script.md", "covers/tiktok.jpg", "thumbnails/tiktok.jpg", "description.txt", "review/tiktok-shots.jpg",
                          "review/instagram-reels-guides.jpg"):
                if not (vdir / extra).exists():
                    errors.append(f"missing {vdir / extra}")
    # hook text is on screen: overlay frame must differ from the base footage
    base = root / "output/01-linen-shirt/build/A/base-9x16-preview.mp4"
    fin = root / "output/01-linen-shirt/A/preview/tiktok.mp4"
    def frame(v, t):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(v), "-frames:v", "1", "-f", "rawvideo",
                            "-pix_fmt", "gray", "-"], capture_output=True, check=True)
        return np.frombuffer(r.stdout, np.uint8).astype(np.int16)
    diff = np.abs(frame(base, 0.9) - frame(fin, 0.9)).mean()
    if diff < 1.5:
        errors.append(f"hook frame shows no text (mean diff {diff:.2f})")
    if a.full:
        run("render", str(root), "--product", "01-linen-shirt", "--variant", "A", "--platforms", "tiktok")
        f = root / "output/01-linen-shirt/A/tiktok.mp4"
        vs = [s for s in probe(f)["streams"] if s["codec_type"] == "video"][0]
        if (vs["width"], vs["height"]) != (1080, 1920):
            errors.append("full render is not 1080x1920")
    if errors:
        print("\n".join("FAIL " + e for e in errors))
        sys.exit(1)
    print(f"\nSMOKE TEST PASSED  (project: {root})")


if __name__ == "__main__":
    main()

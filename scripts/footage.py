"""Footage layer: every shot rendered frame by frame (Pillow + numpy) and
piped into ffmpeg. One base video per canvas size (9:16, 4:5, 1:1); text and
graphics are composited later per platform (overlay.py).

Why frames in Python and not one big ffmpeg filter: sub-pixel smooth zooms
(Pillow resize with a float box — ffmpeg's zoompan jitters), effects and
transitions that are timed to the beat grid, and one code path for photos
and clips.
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from analyze import load_image
from common import FPS, die


# ------------------------------------------------------------------ easing
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease_io(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def pulse(t: float, beats: list[float], decay: float = 7.0) -> float:
    """1 on each beat, decaying exponentially until the next."""
    last = None
    for b in beats:
        if b <= t + 1e-6:
            last = b
        else:
            break
    return math.exp(-(t - last) * decay) if last is not None else 0.0


# ------------------------------------------------------------------ grading
def _curve(x, c):            # s-curve contrast around mid grey; c in [-1, 1]
    s = x * x * (3 - 2 * x)
    return x + c * (s - x)


def grade_lut(name: str):
    """(lut[3,256] uint8, saturation) for a named grade."""
    x = np.linspace(0, 1, 256)
    r = g = b = x
    sat = 1.0
    if name == "clean":
        r = g = b = _curve(x, 0.25); sat = 1.06
    elif name == "warm":
        r = _curve(x, 0.3) * 1.04 + 0.015; g = _curve(x, 0.3) + 0.005; b = _curve(x, 0.3) * 0.9; sat = 1.08
    elif name == "cool":
        r = _curve(x, 0.3) * 0.94; g = _curve(x, 0.3) * 1.0; b = _curve(x, 0.3) * 1.05 + 0.02; sat = 1.0
    elif name == "film":
        base = 0.06 + 0.9 * _curve(x, 0.45)
        r = base + 0.03 * x; g = base; b = base + 0.05 * (1 - x) - 0.03 * x; sat = 0.88
    elif name == "moody":
        base = _curve(x, 0.6) * 0.92
        r = base; g = base * 1.01; b = base * 1.04 + 0.01; sat = 0.72
    elif name == "vivid":
        r = g = b = _curve(x, 0.35); sat = 1.32
    elif name == "bw":
        r = g = b = _curve(x, 0.45); sat = 0.0
    lut = np.stack([np.clip(c, 0, 1) * 255 for c in (r, g, b)]).astype(np.uint8)
    return lut, sat


def apply_grade(a: np.ndarray, lut, sat: float) -> np.ndarray:
    a = np.stack([lut[0][a[..., 0]], lut[1][a[..., 1]], lut[2][a[..., 2]]], axis=-1)
    if abs(sat - 1.0) > 1e-3:
        ai = a.astype(np.int32)          # int16 overflows: (c - gray) * 337 > 32767
        gray = ((ai[..., 0] * 77 + ai[..., 1] * 150 + ai[..., 2] * 29) >> 8)[..., None]
        s = int(sat * 256)
        a = np.clip(gray + (((ai - gray) * s) >> 8), 0, 255).astype(np.uint8)
    return a


def blur_fast(im: Image.Image, radius: float) -> Image.Image:
    """Heavy blur cheaply: blur a small copy and scale it back up."""
    w, h = im.size
    k = 8
    small = im.resize((max(1, w // k), max(1, h // k)), Image.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(max(0.5, radius / k)))
    return small.resize((w, h), Image.BILINEAR)


def rounded(im: Image.Image, r: int) -> Image.Image:
    im = im.convert("RGBA")
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, im.width - 1, im.height - 1], r, fill=255)
    im.putalpha(m)
    return im


def with_shadow(card: Image.Image, blur: int, offset: int, alpha: int = 150) -> Image.Image:
    pad = blur * 2 + offset
    out = Image.new("RGBA", (card.width + 2 * pad, card.height + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", card.size, (0, 0, 0, alpha))
    sh.putalpha(card.getchannel("A").point(lambda v: v * alpha // 255))
    out.alpha_composite(sh, (pad, pad + offset))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(card, (pad, pad))
    return out


# ------------------------------------------------------------------ motion
def motion_at(kind: str, u: float, U: float, t: float, beats, seed: int):
    """→ (zoom, pan_x, pan_y, rotation_deg). pan in [-1, 1] of the free slack."""
    p = u / max(U, 1e-3)
    sgn = 1 if seed % 2 else -1
    if kind == "push-in":
        return 1 + 0.10 * ease_io(p), 0, 0, 0
    if kind == "pull-out":
        return 1.10 - 0.10 * ease_io(p), 0, 0, 0
    if kind == "snap-zoom":
        return 1 + 0.22 * (1 - ease_out(u / 0.35)) + 0.05 * p, 0, 0, 0
    if kind == "beat-zoom":
        return 1.04 + 0.07 * pulse(t, beats, 9.0), 0, 0, 0
    if kind in ("pan-left", "pan-right", "pan-up", "pan-down"):
        v = (1 - 2 * ease_io(p)) * (1 if kind in ("pan-left", "pan-up") else -1)
        return (1.16, v, 0, 0) if kind in ("pan-left", "pan-right") else (1.16, 0, v, 0)
    if kind == "shake":
        amp = 0.55 * math.exp(-u * 3.0) + 0.12
        return (1.09, amp * math.sin(u * 41 + seed), amp * math.sin(u * 33 + 2 * seed),
                1.2 * amp * math.sin(u * 27))
    if kind == "tilt":
        return 1.09, 0, 0, sgn * (-2.0 + 4.0 * ease_io(p))
    if kind == "drift":
        return 1.03 + 0.06 * ease_io(p), sgn * (0.35 - 0.7 * ease_io(p)), 0.15 * sgn, 0
    if kind == "float":
        return 1.0 + 0.025 * ease_io(p), 0, 0.25 * math.sin(u * 2.2), 0.6 * math.sin(u * 1.6)
    return 1.0, 0, 0, 0


# ------------------------------------------------------------------ layout
class Layout:
    """Places a source frame on the canvas: fill (crop), fit (on its own blur),
    card (floating rounded card on the brand background)."""

    def __init__(self, mode: str, W: int, H: int, src_w: int, src_h: int, focus, brand: dict):
        self.W, self.H = W, H
        A = W / H
        sa = src_w / src_h
        if mode == "auto":
            kept = min(sa, A) / max(sa, A)        # share of the image a fill crop keeps
            mode = "fill" if kept >= 0.62 else "fit"
        self.mode = mode
        self.focus = focus or (0.5, 0.5)
        self.bg_rgb = hex_rgb(brand.get("background", "#101010"))
        self.accent = hex_rgb(brand.get("accent", "#ff4d2e"))

    # source size we want frames decoded/pre-scaled to (keeps resizes cheap)
    def want_size(self, sw, sh, zmax=1.25):
        W, H = self.W, self.H
        if self.mode == "fill":
            k = max(W / sw, H / sh) * zmax
        elif self.mode == "fit":
            k = min(W * 0.92 / sw, H * 0.8 / sh) * zmax
        else:
            k = min(W * 0.76 / sw, H * 0.62 / sh) * zmax
        return max(2, int(sw * k) // 2 * 2), max(2, int(sh * k) // 2 * 2)

    def card_bg(self) -> Image.Image:
        W, H = self.W, self.H
        if not hasattr(self, "_cbg"):
            y = np.linspace(0, 1, H)[:, None, None]
            x = np.linspace(-1, 1, W)[None, :, None]
            base = np.array(self.bg_rgb, np.float32)
            glow = np.array(self.accent, np.float32)
            r = np.sqrt(x ** 2 + ((y - 0.42) * 1.6) ** 2)
            k = np.clip(1 - r, 0, 1) ** 2 * 0.22
            arr = base * (1 - k) + glow * k
            arr = arr * (1 - 0.25 * y)
            self._cbg = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
        return self._cbg

    def render(self, img: Image.Image, z: float, px: float, py: float, rot: float,
               static_bg: Image.Image | None = None) -> Image.Image:
        W, H = self.W, self.H
        iw, ih = img.size
        if self.mode == "fill":
            A = W / H
            if iw / ih > A:
                bh, bw = ih, ih * A
            else:
                bw, bh = iw, iw / A
            if rot:
                z *= 1 + abs(math.sin(math.radians(rot))) * 1.9
            vw, vh = bw / z, bh / z
            fx, fy = self.focus
            cx = clamp(fx * iw, vw / 2, iw - vw / 2)
            cy = clamp(fy * ih, vh / 2, ih - vh / 2)
            cx += px * max(0.0, min(cx - vw / 2, iw - vw / 2 - cx, (bw - vw) / 2))
            cy += py * max(0.0, min(cy - vh / 2, ih - vh / 2 - cy, (bh - vh) / 2))
            if not rot:
                return img.resize((W, H), Image.BICUBIC,
                                  box=(cx - vw / 2, cy - vh / 2, cx + vw / 2, cy + vh / 2))
            s = vw / W
            th = math.radians(rot)
            a, b = s * math.cos(th), -s * math.sin(th)
            d, e = s * math.sin(th), s * math.cos(th)
            c = cx - a * W / 2 - b * H / 2
            f = cy - d * W / 2 - e * H / 2
            return img.transform((W, H), Image.AFFINE, (a, b, c, d, e, f), Image.BICUBIC)

        # fit / card: a floating foreground over a background
        if self.mode == "fit":
            bg = static_bg if static_bg is not None else self._blur_bg(img)
            box_w, box_h, radius = W * 0.92, H * 0.80, int(W * 0.025)
        else:
            bg = self.card_bg()
            box_w, box_h, radius = W * 0.76, H * 0.62, int(W * 0.035)
        k = min(box_w / iw, box_h / ih) * z
        fw, fh = max(2, int(iw * k)), max(2, int(ih * k))
        fg = rounded(img.resize((fw, fh), Image.BICUBIC), radius)
        if self.mode == "card":
            fg = with_shadow(fg, int(W * 0.03), int(W * 0.018), 170)
        if rot:
            fg = fg.rotate(rot, Image.BICUBIC, expand=True)
        out = bg.copy()
        x = (W - fg.width) / 2 + px * W * 0.03
        y = (H - fg.height) / 2 + py * H * 0.03 - (H * 0.03 if self.mode == "card" else 0)
        out.paste(fg, (int(round(x)), int(round(y))), fg)
        return out

    def _blur_bg(self, img: Image.Image) -> Image.Image:
        W, H = self.W, self.H
        iw, ih = img.size
        k = max(W / iw, H / ih)
        im = img.resize((max(1, int(iw * k / 8)), max(1, int(ih * k / 8))), Image.BILINEAR)
        im = im.filter(ImageFilter.GaussianBlur(5))
        im = im.resize((int(iw * k) + 2, int(ih * k) + 2), Image.BILINEAR)
        x, y = (im.width - W) // 2, (im.height - H) // 2
        im = im.crop((x, y, x + W, y + H))
        return Image.fromarray((np.asarray(im).astype(np.uint16) * 140 >> 8).astype(np.uint8))


# ------------------------------------------------------------------ sources
class ClipReader:
    """Sequential decoder of one clip window; frame_at(s) with s non-decreasing
    (seconds from the window start). Holds the last frame past the end."""

    def __init__(self, path: str, start: float, length: float, size, density: float):
        self.w, self.h = size
        self.dens = density
        self.proc = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", path, "-t", f"{length + 0.5:.3f}",
             "-an", "-vf", f"fps={density},scale={self.w}:{self.h}:flags=bicubic,setsar=1",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.idx = -1
        self.cur = None

    def _read(self):
        n = self.w * self.h * 3
        buf = self.proc.stdout.read(n)
        if len(buf) < n:
            return None
        return Image.frombuffer("RGB", (self.w, self.h), buf, "raw", "RGB", 0, 1)

    def frame_at(self, s: float) -> Image.Image:
        want = max(0, int(round(s * self.dens)))
        while self.idx < want:
            f = self._read()
            if f is None:
                break
            self.cur, self.idx = f, self.idx + 1
        if self.cur is None:
            self.cur = Image.new("RGB", (self.w, self.h), (0, 0, 0))
        return self.cur

    def close(self):
        try:
            self.proc.stdout.close()
            self.proc.kill()
        except Exception:
            pass


def ramp_map(ramp: str | None, speed: float, U: float):
    """u (shot seconds) → source seconds, and the max source rate."""
    if not ramp:
        return (lambda u: speed * u), speed
    a, b = {"fast-slow": (2.0, 0.55), "slow-fast": (0.55, 2.0), "slow-mo": (0.5, 0.5)}[ramp]
    n = 200
    us = np.linspace(0, max(U, 1e-3), n)
    rates = speed * (a + (b - a) * np.array([ease_io(x) for x in us / max(U, 1e-3)]))
    cum = np.concatenate([[0], np.cumsum((rates[1:] + rates[:-1]) / 2 * np.diff(us))])
    return (lambda u: float(np.interp(u, us, cum))), float(rates.max())


class Shot:
    def __init__(self, s: dict, W: int, H: int, brand: dict, beats, grade):
        self.s = s
        self.W, self.H = W, H
        self.beats = beats
        self.U = s["vis1"] - s["vis0"]
        self.last = None
        self.reader = None
        self.grade = grade_lut(s["grade"]) if s.get("grade") else grade
        focus = s.get("focus")
        if not focus and s.get("subject"):
            x, y, w, h = s["subject"]
            focus = (x + w / 2, y + h / 2)
        if s["kind"] == "photo":
            img = load_image(Path(s["src"]))
            self.layout = Layout(s["layout"], W, H, img.width, img.height, focus, brand)
            ws = self.layout.want_size(img.width, img.height)
            if ws[0] < img.width:
                img = img.resize(ws, Image.LANCZOS)
            self.img = img
            self.static_bg = self.layout._blur_bg(img) if self.layout.mode == "fit" else None
        elif s["kind"] == "clip":
            sw, sh = s.get("src_w") or 1080, s.get("src_h") or 1920
            self.layout = Layout(s["layout"], W, H, sw, sh, focus, brand)
            self.size = self.layout.want_size(sw, sh)
            self.map, rate = ramp_map(s.get("ramp"), s["speed"], self.U)
            self.dens = min(60.0, FPS * max(1.0, rate))
            self.static_bg = None
        else:   # end card background
            self.layout = Layout("card", W, H, W, H, None, brand)

    def frame(self, t: float, prev_last: Image.Image | None) -> Image.Image:
        s, u = self.s, t - self.s["vis0"]
        if s["kind"] == "end":
            if s.get("bg") == "brand" or prev_last is None:
                im = self.layout.card_bg()
            else:
                if not hasattr(self, "_endbg"):
                    b = blur_fast(prev_last, 40)
                    self._endbg = Image.fromarray((np.asarray(b).astype(np.uint16) * 95 >> 8).astype(np.uint8))
                im = self._endbg
                z = 1 + 0.05 * ease_io(u / max(self.U, 1e-3))
                im = im.resize((self.W, self.H), Image.BICUBIC,
                               box=((1 - 1 / z) * self.W / 2, (1 - 1 / z) * self.H / 2,
                                    (1 + 1 / z) * self.W / 2, (1 + 1 / z) * self.H / 2))
            self.last = im
            return im
        z, px, py, rot = motion_at(s["motion"], u, self.U, t, self.beats, s["i"])
        if s["kind"] == "photo":
            src = self.img
        else:
            if self.reader is None:
                need = self.map(self.U) + 0.2
                self.reader = ClipReader(s["src"], s["in"], need, self.size, self.dens)
            src = self.reader.frame_at(self.map(u))
        im = self.layout.render(src, z, px, py, rot, self.static_bg)
        im = self.fx(im, u, t)
        self.last = im
        return im

    def fx(self, im: Image.Image, u: float, t: float) -> Image.Image:
        fx = self.s["fx"]
        if not fx and self.grade is None:
            return im
        a = np.asarray(im)
        if "bw" in fx:
            g = (a[..., 0].astype(np.uint16) * 77 + a[..., 1] * 150 + a[..., 2] * 29) >> 8
            a = np.repeat(g.astype(np.uint8)[..., None], 3, axis=2)
        if "blur-in" in fx and u < 0.4:
            r = 30 * (1 - ease_out(u / 0.4))
            if r > 0.5:
                a = np.asarray(blur_fast(Image.fromarray(a), r))
        if "glitch" in fx and u < 0.3:
            k = 1 - u / 0.3
            sh = int(self.W * 0.022 * k) + 1
            a = a.copy()
            a[..., 0] = np.roll(a[..., 0], sh, axis=1)
            a[..., 2] = np.roll(a[..., 2], -sh, axis=1)
            rng = np.random.default_rng(int(u * 1000))
            for _ in range(int(6 * k)):
                y0 = int(rng.integers(0, self.H - 40))
                hh = int(rng.integers(8, 60))
                a[y0:y0 + hh] = np.roll(a[y0:y0 + hh], int(rng.integers(-60, 60) * k), axis=1)
        if "strobe" in fx:
            p = pulse(t, self.beats, 14.0)
            if p > 0.05:
                a = np.clip(a.astype(np.int16) + int(70 * p), 0, 255).astype(np.uint8)
        if "flash" in fx and u < 0.18:
            k = 0.9 * (1 - u / 0.18) ** 2
            a = (a * (1 - k) + 255 * k).astype(np.uint8)
        return Image.fromarray(a)

    def close(self):
        if self.reader:
            self.reader.close()


# ------------------------------------------------------------------ transitions
def _hblur(a: np.ndarray, r: int, axis: int) -> np.ndarray:
    if r < 2:
        return a
    c = np.cumsum(a.astype(np.int32), axis=axis)
    pad = [(0, 0)] * 3
    pad[axis] = (r, r)
    c = np.pad(c, pad, mode="edge")
    sl_hi = [slice(None)] * 3
    sl_lo = [slice(None)] * 3
    n = a.shape[axis]
    sl_hi[axis] = slice(2 * r, 2 * r + n)
    sl_lo[axis] = slice(0, n)
    return ((c[tuple(sl_hi)] - c[tuple(sl_lo)]) // (2 * r)).astype(np.uint8)


def transition(kind: str, A: Image.Image, B: Image.Image, p: float, accent) -> Image.Image:
    W, H = A.size
    if kind == "fade":
        return Image.blend(A, B, ease_io(p))
    if kind == "flash":
        if p < 0.5:
            return Image.blend(A, Image.new("RGB", A.size, (255, 255, 255)), ease_io(p * 2) * 0.95)
        return Image.blend(Image.new("RGB", A.size, (255, 255, 255)), B, 0.05 + 0.95 * ease_io((p - 0.5) * 2))
    if kind.startswith(("whip", "slide")):
        d = kind.split("-")[1]
        e = ease_io(p)
        a, b = np.asarray(A), np.asarray(B)
        horiz = d in ("left", "right")
        n = W if horiz else H
        off = int(round(e * n))
        sign = -1 if d in ("left", "up") else 1
        axis = 1 if horiz else 0
        strip = np.concatenate([a, b], axis=axis) if sign < 0 else np.concatenate([b, a], axis=axis)
        start = off if sign < 0 else n - off
        sl = [slice(None)] * 3
        sl[axis] = slice(start, start + n)
        out = strip[tuple(sl)]
        if kind.startswith("whip"):
            r = int(n * 0.09 * math.sin(math.pi * p))
            out = _hblur(out, r, axis)
        return Image.fromarray(np.ascontiguousarray(out))
    if kind == "zoom":
        if p < 0.5:
            z, src, k = 1 + 0.6 * ease_io(p * 2), A, p * 2
        else:
            z, src, k = 1.6 - 0.6 * ease_io((p - 0.5) * 2), B, 2 - p * 2
        bw, bh = W / z, H / z
        im = src.resize((W, H), Image.BICUBIC, box=((W - bw) / 2, (H - bh) / 2, (W + bw) / 2, (H + bh) / 2))
        r = 14 * math.sin(math.pi * k / 2)
        return blur_fast(im, r * 4) if r > 1 else im
    if kind == "glitch":
        a, b = np.asarray(A), np.asarray(B)
        rng = np.random.default_rng(int(p * 1000))
        out = (a if p < 0.5 else b).copy()
        other = b if p < 0.5 else a
        k = math.sin(math.pi * p)
        for _ in range(int(14 * k)):
            y0 = int(rng.integers(0, H - 30))
            hh = int(rng.integers(6, 80))
            out[y0:y0 + hh] = np.roll(other[y0:y0 + hh], int(rng.integers(-90, 90)), axis=1)
        sh = int(W * 0.03 * k)
        out[..., 0] = np.roll(out[..., 0], sh, axis=1)
        out[..., 2] = np.roll(out[..., 2], -sh, axis=1)
        return Image.fromarray(out)
    if kind == "wipe":
        e = ease_io(p)
        pos = -0.4 * W + e * (W * 1.8 + 0.4 * W)
        yy, xx = np.mgrid[0:H, 0:W]
        line = xx + (yy - H / 2) * 0.35
        a, b = np.asarray(A), np.asarray(B)
        out = np.where((line < pos)[..., None], b, a)
        band = (line >= pos) & (line < pos + W * 0.06)
        out[band] = accent
        return Image.fromarray(out.astype(np.uint8))
    return B if p >= 0.5 else A


# ------------------------------------------------------------------ render
class Finisher:
    """Global grade + vignette + grain."""

    def __init__(self, W, H, style):
        self.lut, self.sat = grade_lut(style.get("grade", "clean"))
        v = float(style.get("vignette", 0.18))
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        r2 = ((xx - W / 2) / (W / 2)) ** 2 * 0.8 + ((yy - H / 2) / (H / 2)) ** 2 * 0.8
        self.vig = (np.clip(1 - v * r2, 0, 1) * 256).astype(np.uint16)[..., None] if v > 0 else None
        g = float(style.get("grain", 0.0))
        if style.get("grade") == "film" and "grain" not in style:
            g = 0.35
        rng = np.random.default_rng(7)
        self.noise = [(rng.standard_normal((H, W, 1)) * 18 * g).astype(np.int16) for _ in range(4)] if g > 0 else None
        self.n = 0

    def __call__(self, im: Image.Image) -> bytes:
        a = apply_grade(np.asarray(im), self.lut, self.sat)
        if self.vig is not None:
            a = ((a.astype(np.uint16) * self.vig) >> 8).astype(np.uint8)
        if self.noise is not None:
            self.n += 1
            a = np.clip(a.astype(np.int16) + self.noise[self.n % 4], 0, 255).astype(np.uint8)
        return a.tobytes()


def render_base(plan: dict, W: int, H: int, brand: dict, out: Path, fast: bool = False) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    total = plan["duration"]
    nframes = int(round(total * FPS))
    beats = plan["beats"]
    style = plan["style"]
    shots = [Shot(s, W, H, brand, beats, None) for s in plan["shots"]]
    fin = Finisher(W, H, style)
    accent = hex_rgb(brand.get("accent", "#ff4d2e"))
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast" if fast else "medium",
         "-crf", "20" if fast else "14", "-pix_fmt", "yuv420p", str(out)],
        stdin=subprocess.PIPE)
    try:
        for n in range(nframes):
            t = n / FPS
            # the latest shot already visible is the incoming one during a transition
            k = max(i for i, s in enumerate(plan["shots"]) if s["vis0"] <= t + 1e-6) \
                if t >= plan["shots"][0]["vis0"] else 0
            cur = plan["shots"][k]
            prev_last = shots[k - 1].last if k else None
            if k and t < cur["t0"] + cur["d_in"] / 2 and cur["d_in"] > 0:
                A = shots[k - 1].frame(t, shots[k - 2].last if k > 1 else None)
                B = shots[k].frame(t, A)
                p = (t - cur["vis0"]) / cur["d_in"]
                im = transition(cur["transition"], A, B, clamp(p), accent)
            else:
                im = shots[k].frame(t, prev_last)
            enc.stdin.write(fin(im))
            if k >= 2:
                shots[k - 2].close()
            if n % (FPS * 5) == 0:
                print(f"    {W}x{H} {t:5.1f}/{total:.1f}s", flush=True)
    except BrokenPipeError:
        die("ffmpeg encoder exited early")
    finally:
        for s in shots:
            s.close()
        enc.stdin.close()
        enc.wait()
    if enc.returncode:
        die(f"encoding {out} failed")

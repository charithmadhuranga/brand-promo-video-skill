"""Graphics layer: kinetic text, stickers, price tags, logo bug and the end
card, drawn per platform inside that platform's safe zone, as transparent
RGBA frames composited over the footage by ffmpeg.

Text styles (script: "text_style"):
  pop      words pop in one by one with overshoot; *emphasis* on an accent block
  box      TikTok-native: each line on a rounded white box, dark text
  outline  big caps, thick outline, words revealed one by one, current word in accent
  beat     one huge word per beat (or per sub-beat), punch-scaled on the hit
  minimal  small letter-spaced caps with a hairline: premium / luxury
  type     typewriter with a block cursor
All sizes are authored at 1080 px wide and scaled for previews.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from analyze import load_image
from footage import clamp, ease_io, ease_out, hex_rgb, pulse, rounded, with_shadow


def ease_out_back(x, s=1.9):
    x = clamp(x) - 1
    return x * x * ((s + 1) * x + s) + 1


EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")


def clean(text: str) -> str:
    """On-screen text cannot render colour emoji: strip them (they belong in the
    post caption)."""
    return re.sub(r"\s+", " ", EMOJI.sub("", text or "")).strip()


def parse(markup: str) -> list[tuple[str, bool]]:
    """'Your fit. *Upgraded.*' → [('Your',F),('fit.',F),('Upgraded.',T)]"""
    out, emph = [], False
    for tok in clean(markup).split():
        if tok.startswith("*"):
            emph = True
        word = tok.strip("*")
        if word:
            out.append((word, emph))
        if tok.endswith("*") and (len(tok) > 1 or not tok.startswith("*")):
            emph = False
    return out


class Ctx:
    def __init__(self, W, H, safe, fonts, colors, beats, logo: Path | None):
        self.W, self.H, self.safe = W, H, safe
        self.s = W / 1080.0
        self.fonts = fonts
        self.c = {k: hex_rgb(v) for k, v in colors.items()}
        self.beats = beats
        self.logo = load_image_rgba(logo) if logo else None
        self.top_reserve = 0.0          # set when the logo bug occupies the top-left

    @property
    def x0(self):
        return self.safe["left"]

    @property
    def x1(self):
        return self.W - self.safe["right"]

    @property
    def y0(self):
        return self.safe["top"]

    @property
    def y1(self):
        return self.H - self.safe["bottom"]

    def font(self, kind, size):
        # condensed caps faces (Anton, Bebas, Oswald) read best ~30 % larger
        k = 1.3 if kind == "display" and self.fonts.uppercase_display else 1.0
        return self.fonts.get(kind, int(size * self.s * k))


def load_image_rgba(p: Path) -> Image.Image:
    im = Image.open(p)
    return im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else load_image(p).convert("RGBA")


# ------------------------------------------------------------- sprites
def text_sprite(text, font, fill, stroke=0, stroke_fill=(0, 0, 0), shadow=0.5, tracking=0.0):
    """RGBA sprite of one string, with a soft drop shadow for legibility."""
    d0 = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    size = font.size
    if tracking:
        widths = [d0.textlength(ch, font=font) for ch in text]
        tw = sum(widths) + tracking * size * (len(text) - 1)
    else:
        tw = d0.textlength(text, font=font)
    asc, desc = font.getmetrics()
    pad = int(size * 0.25) + stroke * 2
    w, h = int(tw) + 2 * pad, asc + desc + 2 * pad
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    def draw(dr, xy, col, sw=0):
        if tracking:
            x = xy[0]
            for ch, cw in zip(text, widths):
                dr.text((x, xy[1]), ch, font=font, fill=col, stroke_width=sw, stroke_fill=stroke_fill)
                x += cw + tracking * size
        else:
            dr.text(xy, text, font=font, fill=col, stroke_width=sw, stroke_fill=stroke_fill)

    if shadow:
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw(ImageDraw.Draw(sh), (pad, pad + size * 0.05), (0, 0, 0, int(255 * shadow)), stroke)
        img = sh.filter(ImageFilter.GaussianBlur(max(1, size * 0.07)))
    draw(ImageDraw.Draw(img), (pad, pad), fill + (255,) if len(fill) == 3 else fill, stroke)
    img.info["pad"] = pad
    img.info["text_w"] = tw
    return img


def rrect(w, h, r, fill) -> Image.Image:
    im = Image.new("RGBA", (max(1, int(w)), max(1, int(h))), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, im.width - 1, im.height - 1], int(r),
                                         fill=fill + (255,) if len(fill) == 3 else fill)
    return im


def put(canvas: Image.Image, sp: Image.Image, cx: float, cy: float, scale=1.0, alpha=1.0, rot=0.0):
    if alpha <= 0.01 or scale <= 0.01:
        return
    if abs(scale - 1) > 1e-3:
        sp = sp.resize((max(1, int(sp.width * scale)), max(1, int(sp.height * scale))), Image.BICUBIC)
    if rot:
        sp = sp.rotate(rot, Image.BICUBIC, expand=True)
    if alpha < 0.999:
        sp = sp.copy()
        sp.putalpha(sp.getchannel("A").point(lambda v: int(v * alpha)))
    x, y = int(round(cx - sp.width / 2)), int(round(cy - sp.height / 2))
    canvas.alpha_composite(sp, (max(0, x), max(0, y)),
                           (max(0, -x), max(0, -y)))


# ------------------------------------------------------------- text layout
def wrap(words, font, max_w, space):
    lines, cur, cw = [], [], 0.0
    for w, e in words:
        ww = font.getlength(w)
        if cur and cw + space + ww > max_w:
            lines.append(cur)
            cur, cw = [], 0.0
        cw += (space if cur else 0) + ww
        cur.append((w, e))
    if cur:
        lines.append(cur)
    if len(lines) > 1 and len(lines[-1]) == 1 and len(lines[-2]) > 2:     # no orphan
        lines[-1].insert(0, lines[-2].pop())
    return lines


def fit_words(ctx, words, kind, size, max_w, max_lines, max_h, line_gap=1.08):
    """Largest size ≤ size where the words wrap into ≤ max_lines within max_h."""
    s = size
    while True:
        f = ctx.font(kind, s)
        space = f.getlength(" ")
        lines = wrap(words, f, max_w, space)
        lh = sum(f.getmetrics()) * line_gap
        widest = max(sum(f.getlength(w) for w, _ in ln) + space * (len(ln) - 1) for ln in lines)
        if (len(lines) <= max_lines and lh * len(lines) <= max_h and widest <= max_w) or s <= 28:
            return f, lines, lh, space
        s *= 0.93


class Block:
    """Positioned words: list of (word, emph, cx, cy, line_index)."""

    def __init__(self, ctx, markup, kind, size, pos, align, max_lines=3, upper=False,
                 max_h_frac=0.26, line_gap=1.08):
        words = parse(markup)
        if upper:
            words = [(w.upper(), e) for w, e in words]
        max_w = (ctx.x1 - ctx.x0) - 20 * ctx.s
        max_h = max((ctx.y1 - ctx.y0) * max_h_frac, 140 * ctx.s)
        f, lines, lh, space = fit_words(ctx, words, kind, size, max_w, max_lines, max_h, line_gap)
        self.font, self.lh, self.space = f, lh, space
        self.h = lh * len(lines)
        self.top = place_y(ctx, pos, self.h)
        self.items = []
        for li, ln in enumerate(lines):
            widths = [f.getlength(w) for w, _ in ln]
            lw = sum(widths) + space * (len(ln) - 1)
            x = ctx.x0 + 10 * ctx.s if align == "left" else (ctx.x0 + ctx.x1) / 2 - lw / 2
            cy = self.top + lh * (li + 0.5)
            for (w, e), ww in zip(ln, widths):
                self.items.append((w, e, x + ww / 2, cy, li, ww))
                x += ww + space
        self.bottom = self.top + self.h


def place_y(ctx, pos, h):
    if pos == "top":
        return ctx.y0 + 30 * ctx.s + ctx.top_reserve
    if pos == "bottom":
        return ctx.y1 - h - 30 * ctx.s
    if pos == "upper":
        return ctx.y0 + (ctx.y1 - ctx.y0) * 0.22 - h / 2
    if pos == "lower":
        return ctx.y0 + (ctx.y1 - ctx.y0) * 0.74 - h / 2
    return (ctx.y0 + ctx.y1) / 2 - h / 2


# ------------------------------------------------------------- elements
class Element:
    t0 = 0.0
    t1 = 0.0

    def draw(self, cv, t):
        raise NotImplementedError


def _exit(t, t1, d=0.16):
    return ease_out((t - (t1 - d)) / d)


class PopText(Element):
    def __init__(self, ctx, markup, t0, t1, pos, align, size=None, hook=False, pulse_on=True):
        self.ctx, self.t0, self.t1, self.hook, self.pulse_on = ctx, t0, t1, hook, pulse_on
        upper = ctx.fonts.uppercase_display
        self.b = Block(ctx, markup, "display", size or (112 if hook else 96), pos, align,
                       max_lines=3, upper=upper)
        c = ctx.c
        f = self.b.font
        self.sprites = []
        for w, e, cx, cy, li, ww in self.b.items:
            self.sprites.append(text_sprite(w, f, c["background"] if e else c["text"], shadow=0 if e else 0.55))
        # emphasis runs → accent blocks (one per consecutive run on a line)
        self.blocks = []
        run = []
        items = self.b.items + [(None, False, 0, 0, -1, 0)]
        for idx, it in enumerate(items):
            if it[1] and (not run or items[run[-1]][4] == it[4]):
                run.append(idx)
                continue
            if run:
                a, z = self.b.items[run[0]], self.b.items[run[-1]]
                left, right = a[2] - a[5] / 2, z[2] + z[5] / 2
                padx, pady = min(f.size * 0.14, self.b.space * 0.85), f.size * 0.06
                asc, desc = f.getmetrics()
                h = (asc + desc) * 0.9 + 2 * pady
                spr = rrect(right - left + 2 * padx, h, f.size * 0.12, c["accent"])
                self.blocks.append((run[0], spr, left - padx, a[3] + f.size * 0.04))
                run = [idx] if it[1] else []
        self.block_of = {b[0]: b for b in self.blocks}

    def draw(self, cv, t):
        if t < self.t0 or t > self.t1:
            return
        out = _exit(t, self.t1)
        bp = 1 + (0.035 * pulse(t, self.ctx.beats) if self.pulse_on else 0)
        lift = -24 * self.ctx.s * out
        lag = 0.07
        for i, (sp, it) in enumerate(zip(self.sprites, self.b.items)):
            ti = t - self.t0 - i * lag
            if ti < 0:
                continue
            k = ease_out_back(ti / 0.32)
            a = clamp(ti / 0.1) * (1 - out)
            sc = max(0.05, 0.3 + 0.7 * k) * bp
            if self.hook and self.block_of.get(i) and ti > 0.6:
                sc *= 1 + 0.06 * math.sin((ti - 0.6) * 7) * math.exp(-(ti - 0.6) * 0.6)
            blk = self.block_of.get(i)
            if blk:
                _, spr, left, cy = blk
                kb = ease_out((ti + 0.05) / 0.22)
                if kb > 0.01:
                    w = max(1, int(spr.width * kb))
                    part = spr.resize((w, spr.height))
                    put(cv, part, left + w / 2, cy + lift, 1.0, (1 - out))
            dy = 26 * self.ctx.s * (1 - clamp(k)) + lift
            put(cv, sp, it[2], it[3] + dy, sc, a)


class BoxText(Element):
    def __init__(self, ctx, markup, t0, t1, pos, align, size=None):
        self.ctx, self.t0, self.t1 = ctx, t0, t1
        b = Block(ctx, markup, "body", size or 62, pos, align, max_lines=4, line_gap=1.32)
        f = b.font
        self.lines = []
        lines = {}
        for w, e, cx, cy, li, ww in b.items:
            lines.setdefault(li, []).append((w, e, cx, cy, ww))
        for li, ws in sorted(lines.items()):
            left = ws[0][2] - ws[0][4] / 2
            right = ws[-1][2] + ws[-1][4] / 2
            cy = ws[0][3]
            padx, pady = f.size * 0.38, f.size * 0.2
            asc, desc = f.getmetrics()
            box = rrect(right - left + 2 * padx, asc + desc + 2 * pady, f.size * 0.28, (255, 255, 255))
            box = with_shadow(box, int(f.size * 0.15), int(f.size * 0.06), 90)
            # draw words in colour; emphasised words in accent
            x = (box.width - (right - left)) / 2
            d = ImageDraw.Draw(box)
            for w, e, *_ in ws:
                d.text((x, (box.height - asc - desc) / 2 - f.size * 0.03), w, font=f,
                       fill=ctx.c["accent"] if e else (17, 17, 17))
                x += f.getlength(w) + f.getlength(" ")
            self.lines.append((box, (left + right) / 2, cy))

    def draw(self, cv, t):
        if t < self.t0 or t > self.t1:
            return
        out = _exit(t, self.t1)
        for j, (box, cx, cy) in enumerate(self.lines):
            tj = t - self.t0 - j * 0.09
            if tj < 0:
                continue
            k = ease_out_back(tj / 0.28)
            put(cv, box, cx, cy - 20 * self.ctx.s * out, (0.6 + 0.4 * k), clamp(tj / 0.1) * (1 - out))


class OutlineText(Element):
    def __init__(self, ctx, markup, t0, t1, pos, align, size=None):
        self.ctx, self.t0, self.t1 = ctx, t0, t1
        self.b = Block(ctx, markup, "display", size or 100, pos, align, max_lines=3, upper=True)
        f = self.b.font
        sw = max(2, int(f.size * 0.085))
        self.white = [text_sprite(w, f, ctx.c["text"], sw, (0, 0, 0), 0.4) for w, *_ in self.b.items]
        self.hot = [text_sprite(w, f, ctx.c["accent"], sw, (0, 0, 0), 0.4) for w, *_ in self.b.items]
        n = len(self.b.items)
        self.lag = min(0.28, 0.62 * max(0.3, t1 - t0) / max(n, 1))

    def draw(self, cv, t):
        if t < self.t0 or t > self.t1:
            return
        out = _exit(t, self.t1)
        cur = int((t - self.t0) / self.lag)
        for i, it in enumerate(self.b.items):
            ti = t - self.t0 - i * self.lag
            if ti < 0:
                break
            k = ease_out_back(ti / 0.22)
            hot = i == min(cur, len(self.b.items) - 1) or it[1]
            sp = self.hot[i] if hot else self.white[i]
            put(cv, sp, it[2], it[3], (0.5 + 0.5 * k) * (1.06 if i == cur else 1), (1 - out))


class BeatWords(Element):
    def __init__(self, ctx, markup, t0, t1, pos, align, size=None):
        self.ctx, self.t0, self.t1 = ctx, t0, t1
        words = parse(markup)
        words = [(w.upper(), e) for w, e in words]       # beat words are always caps
        n = max(1, len(words))
        inside = [b for b in ctx.beats if t0 - 0.02 <= b < t1 - 0.05]
        if len(inside) >= n:
            starts = inside[:n]
        else:
            starts = [t0 + (t1 - t0) * i / n for i in range(n)]
        self.slots = []
        max_w = (ctx.x1 - ctx.x0) * 0.9
        max_h = (ctx.y1 - ctx.y0) * 0.30
        for i, ((w, e), st) in enumerate(zip(words, starts)):
            s = size or 260
            while s > 40:
                f = ctx.font("display", s)
                asc, desc = f.getmetrics()
                if f.getlength(w) <= max_w and asc + desc <= max_h:
                    break
                s *= 0.92
            col = ctx.c["accent"] if (e or i % 2 == 1) else ctx.c["text"]
            sp = text_sprite(w, f, col, max(2, int(f.size * 0.03)), (0, 0, 0), 0.6)
            end = starts[i + 1] if i + 1 < n else t1
            self.slots.append((st, end, sp))
        h = max(sp.height for *_, sp in self.slots) * 0.75
        self.cy = place_y(ctx, pos, h) + h / 2
        self.cx = (ctx.x0 + ctx.x1) / 2

    def draw(self, cv, t):
        for st, end, sp in self.slots:
            if st <= t < end:
                u = t - st
                k = ease_out(u / 0.18)
                out = _exit(t, end, 0.06) if end >= self.t1 - 1e-3 else 0
                put(cv, sp, self.cx, self.cy, 1.35 - 0.35 * k, clamp(u / 0.05) * (1 - out))


class MinimalText(Element):
    def __init__(self, ctx, markup, t0, t1, pos, align, size=None):
        self.ctx, self.t0, self.t1 = ctx, t0, t1
        text = " ".join(w for w, _ in parse(markup)).upper()
        s = size or 46
        while True:
            f = ctx.font("body", s)
            sp = text_sprite(text, f, ctx.c["text"], shadow=0.6, tracking=0.22)
            if sp.width <= (ctx.x1 - ctx.x0) or s < 24:
                break
            s *= 0.92
        self.sp = sp
        self.cy = place_y(ctx, pos, sp.height) + sp.height / 2
        self.cx = (ctx.x0 + ctx.x1) / 2
        self.line_w = min(sp.width * 0.35, 160 * ctx.s)

    def draw(self, cv, t):
        if t < self.t0 or t > self.t1:
            return
        u = t - self.t0
        out = _exit(t, self.t1, 0.25)
        k = ease_out(u / 0.6)
        put(cv, self.sp, self.cx, self.cy + 18 * self.ctx.s * (1 - k), 1.0, k * (1 - out))
        lw = self.line_w * ease_out((u - 0.15) / 0.5)
        if lw > 2:
            y = self.cy - self.sp.height * 0.55
            ImageDraw.Draw(cv).rectangle([self.cx - lw / 2, y, self.cx + lw / 2, y + max(2, 3 * self.ctx.s)],
                                         fill=self.ctx.c["accent"] + (int(255 * (1 - out)),))


class TypeText(Element):
    def __init__(self, ctx, markup, t0, t1, pos, align, size=None):
        self.ctx, self.t0, self.t1 = ctx, t0, t1
        b = self.b = Block(ctx, markup, "body", size or 66, pos, align, max_lines=4, line_gap=1.2)
        f = b.font
        lines = {}
        for w, e, cx, cy, li, ww in b.items:
            lines.setdefault(li, []).append((w, cx - ww / 2, cy))
        self.lines = []
        for li, ws in sorted(lines.items()):
            text = " ".join(w for w, *_ in ws)
            self.lines.append((text, ws[0][1], ws[0][2], text_sprite(text, f, ctx.c["text"], shadow=0.6)))
        self.f = f
        self.cps = 0.045

    def draw(self, cv, t):
        if t < self.t0 or t > self.t1:
            return
        out = _exit(t, self.t1)
        n = int((t - self.t0) / self.cps)
        for text, left, cy, sp in self.lines:
            shown = text[:max(0, n)]
            n -= len(text) + 1
            if not shown:
                break
            pad = sp.info["pad"]
            w = int(pad + self.f.getlength(shown)) + 2
            part = sp.crop((0, 0, min(sp.width, w + pad // 2), sp.height))
            put(cv, part, left - pad + part.width / 2, cy, 1.0, 1 - out)
            if n < 0 and int(t * 3) % 2 == 0:
                x = left + self.f.getlength(shown) + 6 * self.ctx.s
                asc, desc = self.f.getmetrics()
                ImageDraw.Draw(cv).rectangle([x, cy - asc * 0.45, x + self.f.size * 0.42, cy + asc * 0.45],
                                             fill=self.ctx.c["accent"] + (255,))


class Scrim(Element):
    """Soft dark band behind text so it reads over bright footage."""

    def __init__(self, ctx, top, bottom, t0, t1, strength=0.5):
        self.ctx, self.t0, self.t1 = ctx, t0, t1
        pad = 70 * ctx.s
        h = int(bottom - top + 2 * pad)
        y = np.linspace(-1, 1, max(2, h))
        a = (np.exp(-(y / 0.62) ** 4) * 255 * strength).astype("uint8")
        band = Image.new("RGBA", (ctx.W, max(2, h)), (0, 0, 0, 255))
        band.putalpha(Image.fromarray(np.repeat(a[:, None], ctx.W, axis=1), "L"))
        self.sp = band
        self.cy = (top + bottom) / 2

    def draw(self, cv, t):
        if self.t0 <= t <= self.t1:
            a = clamp((t - self.t0) / 0.2) * (1 - _exit(t, self.t1))
            put(cv, self.sp, self.ctx.W / 2, self.cy, 1, a)


STYLES = {"pop": PopText, "box": BoxText, "outline": OutlineText, "beat": BeatWords,
          "minimal": MinimalText, "type": TypeText}


class Sub(Element):
    def __init__(self, ctx, text, t0, t1, top, align, pill=False):
        self.ctx, self.t0, self.t1 = ctx, t0, t1
        f = ctx.font("body", 42)
        sp = text_sprite(clean(text), f, ctx.c["text"], shadow=0 if pill else 0.75)
        if pill:          # dark translucent pill: legible on bright photos and under box headlines
            pad = sp.info["pad"]
            core = sp.crop((pad // 2, pad // 2, sp.width - pad // 2, sp.height - pad // 2))
            bg = rrect(core.width + 28 * ctx.s, core.height + 6 * ctx.s, (core.height + 6 * ctx.s) / 2,
                       (12, 12, 14, 165))
            bg.alpha_composite(core, (int((bg.width - core.width) / 2), int((bg.height - core.height) / 2)))
            sp = bg
        mw = ctx.x1 - ctx.x0
        self.scale = min(1.0, mw / sp.width)
        self.sp = sp
        self.cy = top + sp.height * self.scale / 2
        self.cx = (ctx.x0 + sp.width * self.scale / 2 + 10 * ctx.s) if align == "left" else (ctx.x0 + ctx.x1) / 2

    def draw(self, cv, t):
        if t < self.t0 or t > self.t1:
            return
        k = ease_out((t - self.t0) / 0.3)
        out = _exit(t, self.t1)
        put(cv, self.sp, self.cx, self.cy + 14 * self.ctx.s * (1 - k), self.scale, k * (1 - out))


CORNERS = {"top-right": (0.80, 0.10), "top-left": (0.20, 0.10), "bottom-right": (0.78, 0.88),
           "bottom-left": (0.22, 0.88), "center": (0.5, 0.5), "upper-right": (0.78, 0.3),
           "lower-right": (0.78, 0.68), "upper-left": (0.22, 0.3), "lower-left": (0.22, 0.68)}


class Sticker(Element):
    def __init__(self, ctx, spec: dict, t0, t1):
        self.ctx, self.t0, self.t1 = ctx, t0 + float(spec.get("delay", 0.2)), t1
        style = spec.get("style", "pill")
        text = clean(spec.get("text", "NEW")).upper()
        f = ctx.font("display" if style != "pill" else "body", spec.get("size", 54 if style == "pill" else 58))
        bg = ctx.c["accent"]
        fg = ctx.c["background"]
        ts = text_sprite(text, f, fg, shadow=0)
        tw = ts.info["text_w"]
        asc, desc = f.getmetrics()
        if style == "burst":
            r = max(tw, asc) * 0.78 + f.size * 0.4
            n = 14
            im = Image.new("RGBA", (int(r * 2.2), int(r * 2.2)), (0, 0, 0, 0))
            c = im.width / 2
            pts = [(c + (r if k % 2 == 0 else r * 0.8) * math.cos(math.pi * k / n),
                    c + (r if k % 2 == 0 else r * 0.8) * math.sin(math.pi * k / n)) for k in range(2 * n)]
            ImageDraw.Draw(im).polygon(pts, fill=bg + (255,))
        elif style == "circle":
            r = max(tw, asc + desc) * 0.62 + f.size * 0.35
            im = Image.new("RGBA", (int(r * 2.2), int(r * 2.2)), (0, 0, 0, 0))
            c = im.width / 2
            ImageDraw.Draw(im).ellipse([c - r, c - r, c + r, c + r], fill=bg + (255,))
        else:
            im = rrect(tw + f.size * 1.1, (asc + desc) * 1.25, (asc + desc) * 0.62, bg)
        im.alpha_composite(ts, (int((im.width - ts.width) / 2), int((im.height - ts.height) / 2)))
        self.sp = with_shadow(im, int(f.size * 0.2), int(f.size * 0.08), 120)
        fx, fy = CORNERS.get(spec.get("pos", "top-right"), CORNERS["top-right"])
        self.cx = ctx.x0 + (ctx.x1 - ctx.x0) * fx
        self.cy = ctx.y0 + (ctx.y1 - ctx.y0) * fy
        half_w, half_h = self.sp.width / 2, self.sp.height / 2
        self.cx = clamp(self.cx, ctx.x0 + half_w, ctx.x1 - half_w)
        self.cy = clamp(self.cy, ctx.y0 + half_h, ctx.y1 - half_h)
        self.rot = float(spec.get("rotate", -8))
        self.style = style

    def draw(self, cv, t):
        if t < self.t0 or t > self.t1:
            return
        u = t - self.t0
        k = ease_out_back(u / 0.35, 2.4)
        out = _exit(t, self.t1)
        wob = 3 * math.sin(u * 4.2) if self.style != "burst" else u * 25
        put(cv, self.sp, self.cx, self.cy, max(0.05, k) * (1 - 0.3 * out) * (1 + 0.04 * pulse(t, self.ctx.beats)),
            clamp(u / 0.08) * (1 - out), self.rot + wob)


class PriceTag(Element):
    def __init__(self, ctx, spec: dict, t0, t1):
        self.ctx, self.t0, self.t1 = ctx, t0 + float(spec.get("delay", 0.25)), t1
        now, was = clean(str(spec.get("now", ""))), clean(str(spec.get("was", "")))
        fn = ctx.font("display", spec.get("size", 120))
        fw = ctx.font("body", 52)
        self.now = text_sprite(now, fn, ctx.c["accent"], shadow=0.5)
        self.was = text_sprite(was, fw, ctx.c["text"], shadow=0.5) if was else None
        self.label = text_sprite(clean(spec.get("label", "")).upper(), ctx.font("body", 34), ctx.c["text"],
                                 shadow=0.5, tracking=0.15) if spec.get("label") else None
        pos = spec.get("pos", "lower")
        h = self.now.height + (self.was.height if self.was else 0)
        top = place_y(ctx, pos, h * 0.8)
        self.cx = (ctx.x0 + ctx.x1) / 2
        self.y_was = top + (self.was.height * 0.4 if self.was else 0)
        self.y_now = self.y_was + (self.was.height * 0.55 if self.was else 0) + self.now.height * 0.42
        self.y_label = self.y_was - ((self.label.height * 0.5 + (self.was.height * 0.45 if self.was else
                                                                  self.now.height * 0.3)) if self.label else 0)
        # dark backing panel: prices sit over bright product shots
        sprites = [x for x in (self.label, self.was, self.now) if x]
        pw = max(x.width for x in sprites) + 40 * ctx.s
        top = (self.y_label - self.label.height / 2) if self.label else \
              (self.y_was - self.was.height / 2) if self.was else self.y_now - self.now.height / 2
        bot = self.y_now + self.now.height / 2
        top, bot = top + 0.18 * sprites[0].height, bot - 0.2 * self.now.height
        self.panel = rrect(pw, bot - top, 28 * ctx.s, ctx.c["background"] + (205,))
        self.panel_cy = (top + bot) / 2

    def draw(self, cv, t):
        if t < self.t0 or t > self.t1:
            return
        u = t - self.t0
        out = _exit(t, self.t1)
        a = 1 - out
        k0 = ease_out(u / 0.25)
        put(cv, self.panel, self.cx, self.panel_cy + 20 * self.ctx.s * (1 - k0), 0.9 + 0.1 * k0, k0 * a)
        if self.label:
            put(cv, self.label, self.cx, self.y_label, 1, clamp(u / 0.2) * a)
        if self.was:
            put(cv, self.was, self.cx, self.y_was, 1, clamp(u / 0.2) * a * 0.85)
            k = ease_out((u - 0.2) / 0.25)
            if k > 0:
                tw = self.was.info["text_w"]
                x0 = self.cx - tw / 2 - 6 * self.ctx.s
                ImageDraw.Draw(cv).line([(x0, self.y_was + 6 * self.ctx.s),
                                         (x0 + (tw + 12 * self.ctx.s) * k, self.y_was - 2 * self.ctx.s)],
                                        fill=self.ctx.c["accent"] + (int(255 * a),), width=max(3, int(6 * self.ctx.s)))
        un = u - (0.45 if self.was else 0.0)
        if un > 0:
            k = ease_out_back(un / 0.35, 2.2)
            put(cv, self.now, self.cx, self.y_now, max(0.05, k) * (1 + 0.04 * pulse(t, self.ctx.beats)),
                clamp(un / 0.08) * a)


class LogoBug(Element):
    def __init__(self, ctx, t0, t1):
        self.ctx, self.t0, self.t1 = ctx, t0, t1
        lg = ctx.logo
        h = 64 * ctx.s
        k = min(h / lg.height, 220 * ctx.s / lg.width)
        self.sp = lg.resize((max(1, int(lg.width * k)), max(1, int(lg.height * k))), Image.LANCZOS)
        self.cx = ctx.x0 + self.sp.width / 2 + 6 * ctx.s
        self.cy = ctx.y0 + self.sp.height / 2 + 6 * ctx.s

    def draw(self, cv, t):
        if self.t0 <= t <= self.t1:
            a = clamp((t - self.t0) / 0.4) * (1 - _exit(t, self.t1, 0.2)) * 0.85
            put(cv, self.sp, self.cx, self.cy, 1, a)


class EndCard(Element):
    """Logo → product card → title → price → CTA button → handle/link."""

    def __init__(self, ctx, e: dict, t0, t1):
        self.ctx, self.t0, self.t1 = ctx, t0, t1 + 1.0
        s = ctx.s
        avail_w = ctx.x1 - ctx.x0
        parts = []                       # (name, sprite, gap_after)
        if ctx.logo is not None and e.get("logo", True):
            lg = ctx.logo
            k = min(avail_w * 0.5 / lg.width, (ctx.y1 - ctx.y0) * 0.09 / lg.height)
            parts.append(("logo", lg.resize((max(1, int(lg.width * k)), max(1, int(lg.height * k))), Image.LANCZOS), 34 * s))
        if e.get("src"):
            im = load_image(Path(e["src"]))
            parts.append(("card", im, 40 * s))
        if e.get("title"):
            words = parse(e["title"])
            f, lines, lh, sp_ = fit_words(ctx, [(w.upper() if ctx.fonts.uppercase_display else w, x)
                                                for w, x in words], "display", 104, avail_w, 2, 260 * s)
            txt = "\n".join(" ".join(w for w, _ in ln) for ln in lines)
            parts.append(("title", self._multiline(txt, f, ctx.c["text"]), 18 * s))
        if e.get("price"):
            parts.append(("price", self._price(e["price"], e.get("was", "")), 30 * s))
        if e.get("cta"):
            f = ctx.font("body", 50)
            ts = text_sprite(clean(e["cta"]), f, ctx.c["background"], shadow=0)
            asc, desc = f.getmetrics()
            btn = rrect(ts.info["text_w"] + f.size * 1.6, (asc + desc) * 1.55, (asc + desc) * 0.78, ctx.c["accent"])
            btn.alpha_composite(ts, (int((btn.width - ts.width) / 2), int((btn.height - ts.height) / 2)))
            parts.append(("cta", with_shadow(btn, int(16 * s), int(8 * s), 130), 22 * s))
        if e.get("sub"):
            parts.append(("sub", text_sprite(clean(e["sub"]), ctx.font("body", 38), ctx.c["text"], shadow=0.6), 0))
        # size the product card into whatever height is left
        fixed = sum(p[1].height + p[2] for p in parts if p[0] != "card")
        room = (ctx.y1 - ctx.y0) - fixed - 40 * s
        out = []
        for name, sp, gap in parts:
            if name == "card":
                if room < 160 * s:
                    continue
                k = min(avail_w * 0.7 / sp.width, room / sp.height)
                sp = with_shadow(rounded(sp.resize((max(2, int(sp.width * k)), max(2, int(sp.height * k))),
                                                   Image.LANCZOS), int(28 * s)), int(26 * s), int(14 * s), 160)
            out.append((name, sp, gap))
        total = sum(sp.height + gap for _, sp, gap in out)
        y = (ctx.y0 + ctx.y1) / 2 - total / 2
        self.items = []
        delays = {"logo": 0.0, "card": 0.12, "title": 0.28, "price": 0.5, "cta": 0.7, "sub": 0.9}
        for name, sp, gap in out:
            self.items.append((name, sp, (ctx.x0 + ctx.x1) / 2, y + sp.height / 2, delays[name]))
            y += sp.height + gap

    def _multiline(self, txt, f, col):
        sprites = [text_sprite(ln, f, col, shadow=0.5) for ln in txt.split("\n")]
        lh = int(sum(f.getmetrics()) * 1.0)
        W = max(s.width for s in sprites)
        H = sprites[0].height + lh * (len(sprites) - 1)
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for i, s in enumerate(sprites):
            im.alpha_composite(s, ((W - s.width) // 2, i * lh))
        return im

    def _price(self, now, was):
        ctx = self.ctx
        a = text_sprite(clean(str(now)), ctx.font("display", 92), ctx.c["accent"], shadow=0.5)
        if not was:
            return a
        b = text_sprite(clean(str(was)), ctx.font("body", 46), ctx.c["text"], shadow=0.5)
        d = ImageDraw.Draw(b)
        pad = b.info["pad"]
        y = b.height / 2 + 2
        d.line([(pad - 4, y), (pad + b.info["text_w"] + 4, y - 4)], fill=ctx.c["accent"] + (255,),
               width=max(3, int(5 * ctx.s)))
        gap = int(24 * ctx.s)
        im = Image.new("RGBA", (b.width + a.width + gap, max(a.height, b.height)), (0, 0, 0, 0))
        im.alpha_composite(b, (0, (im.height - b.height) // 2 + int(6 * ctx.s)))
        im.alpha_composite(a, (b.width + gap, (im.height - a.height) // 2))
        return im

    def draw(self, cv, t):
        if t < self.t0:
            return
        for name, sp, cx, cy, d in self.items:
            u = t - self.t0 - d
            if u < 0:
                continue
            if name in ("title", "price", "logo"):
                k = ease_out_back(u / 0.38)
                put(cv, sp, cx, cy + 20 * self.ctx.s * (1 - clamp(k)), max(0.05, 0.6 + 0.4 * k), clamp(u / 0.12))
            elif name == "card":
                k = ease_out(u / 0.5)
                put(cv, sp, cx, cy + 50 * self.ctx.s * (1 - k) + 8 * self.ctx.s * math.sin(u * 2.0),
                    0.92 + 0.08 * k, k)
            elif name == "cta":
                k = ease_out_back(u / 0.35, 2.2)
                put(cv, sp, cx, cy, max(0.05, k) * (1 + 0.05 * pulse(t, self.ctx.beats, 6)), clamp(u / 0.1))
            else:
                k = ease_out(u / 0.4)
                put(cv, sp, cx, cy + 10 * self.ctx.s * (1 - k), 1, k)


# ------------------------------------------------------------- timeline
def text_box(e) -> tuple[float, float] | None:
    """Vertical extent (top, bottom) of a text element, if it has one."""
    b = getattr(e, "b", None)
    if b is not None:
        return b.top, b.bottom
    if hasattr(e, "lines") and e.lines and isinstance(e.lines[0], tuple) and len(e.lines[0]) == 3:
        ys = [cy for _, _, cy in e.lines]
        h = e.lines[0][0].height
        return min(ys) - h / 2, max(ys) + h / 2
    if hasattr(e, "sp") and hasattr(e, "cy"):
        return e.cy - e.sp.height / 2, e.cy + e.sp.height / 2
    return None


def avoid_text(ctx, st, others):
    """Move a sticker vertically off any text it would cover (stickers are
    decoration; the headline always wins)."""
    half = st.sp.height / 2
    boxes = [b for b in (text_box(e) for e in others) if b]
    def hits(cy):
        return any(cy - half < bot + 12 * ctx.s and cy + half > top - 12 * ctx.s for top, bot in boxes)
    if not hits(st.cy):
        return
    cands = [ctx.y0 + (ctx.y1 - ctx.y0) * f for f in (0.08, 0.3, 0.5, 0.7, 0.9)]
    cands = [clamp(c, ctx.y0 + half, ctx.y1 - half) for c in cands]
    free = [c for c in cands if not hits(c)]
    if free:
        st.cy = min(free, key=lambda c: abs(c - st.cy))


def build_elements(ctx: Ctx, plan: dict, brand: dict) -> list[Element]:
    shots = plan["shots"]
    els: list[Element] = []
    end_t0 = next((s["t0"] for s in shots if s["kind"] == "end"), plan["duration"])
    lb = plan["style"].get("logo_bug")
    if lb is None:
        lb = brand.get("logo_bug", False)
    bug = LogoBug(ctx, 0.4, end_t0 - 0.05) if lb and ctx.logo is not None else None
    if bug:
        ctx.top_reserve = bug.sp.height + 16 * ctx.s
    for k, s in enumerate(shots):
        if s["kind"] == "end":
            els.append(EndCard(ctx, s, s["t0"], s["t1"]))
            continue
        span = max(1, s.get("text_span", 1))
        last = shots[min(len(shots) - 1, k + span - 1)]
        if last["kind"] == "end":
            last = shots[min(len(shots) - 1, k + span - 2)]
        t0 = s["t0"] + (0.04 if k else 0.0)
        t1 = last["t1"] - min(0.05, last["d_out"] / 2) if last["d_out"] else last["t1"]
        if s.get("text"):
            cls = STYLES[s["text_style"]]
            el = cls(ctx, s["text"], t0, t1, s["text_pos"], s["align"], s.get("text_size"),
                     **({"hook": k == 0, "pulse_on": plan["style"].get("beat_pulse", True)} if cls is PopText else {}))
            want = s.get("scrim")
            if want is None:
                want = s["text_style"] in ("minimal", "type") or (s.get("brightness") or 0) > 0.58
            box = text_box(el) if want and s["text_style"] != "box" else None
            if box:
                bot = box[1] + (60 * ctx.s if s.get("sub") else 0)
                els.append(Scrim(ctx, box[0], bot, t0, t1, 0.55 if s["text_style"] in ("minimal", "type") else 0.42))
            els.append(el)
            if s.get("sub"):
                top = getattr(getattr(el, "b", None), "bottom", None)
                if top is None:
                    top = place_y(ctx, s["text_pos"], 80 * ctx.s) + 90 * ctx.s
                pill = s["text_style"] == "box" or bool(want)
                els.append(Sub(ctx, s["sub"], t0 + 0.35, t1, top + 18 * ctx.s, s["align"], pill))
        elif s.get("sub"):
            els.append(Sub(ctx, s["sub"], t0 + 0.1, t1, place_y(ctx, s["text_pos"], 60 * ctx.s), s["align"]))
        if s.get("sticker"):
            st = Sticker(ctx, s["sticker"], s["t0"], t1)
            avoid_text(ctx, st, [e for e in els if e.t0 <= st.t1 and e.t1 >= st.t0])
            els.append(st)
        if s.get("price"):
            els.append(PriceTag(ctx, s["price"], s["t0"], t1))
    if bug:
        els.append(bug)
    return els


def render_overlay_frames(ctx: Ctx, plan: dict, brand: dict, n_frames: int, fps: int):
    """Generator of raw RGBA frame bytes."""
    els = build_elements(ctx, plan, brand)
    blank = bytes(ctx.W * ctx.H * 4)
    for n in range(n_frames):
        t = n / fps
        live = [e for e in els if e.t0 - 0.01 <= t <= e.t1 + 0.01]
        if not live:
            yield blank
            continue
        cv = Image.new("RGBA", (ctx.W, ctx.H), (0, 0, 0, 0))
        for e in live:
            e.draw(cv, t)
        yield cv.tobytes()

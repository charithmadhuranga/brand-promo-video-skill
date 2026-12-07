#!/usr/bin/env python3
"""brand-promo-video: short, beat-synced promo videos for TikTok, Instagram,
Facebook and YouTube Shorts from a brand's own music, photos and clips.

    promo.py init    <project>                 scaffold the asset folders + templates
    promo.py check   <project>                 validate folders, files, brand settings
    promo.py prepare <project> [--stills N]    HEIC/AVIF → JPG (by content), optional stills from clips
    promo.py fonts   <project> --fetch         download free display/body fonts to brand/fonts
    promo.py analyze <project> [--product id]  assets → analysis.json + contact sheets
    promo.py draft   <project> [--product id]  baseline scripts A/B (agent then rewrites)
    promo.py plan    <project> --product id [--variant A]   timeline + storyboard.md
    promo.py render  <project> [--product id] [--variant A|all] [--platforms tiktok,...] [--preview]
    promo.py thumbnails <project> [--product id] [--variant A]   designed cover images only
    promo.py post    <project> [--product id]  rewrite post.md + description.txt (no render)
    promo.py review  <project> --product id [--variant A]   contact sheets + safe-zone guides
    promo.py all     <project>                 analyze → draft (if missing) → render everything

Platforms: tiktok, instagram-reels, youtube-shorts, facebook-reels,
instagram-feed, facebook-feed (default set) and square.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PIL import Image, ImageDraw  # noqa: E402

import analyze as AN  # noqa: E402
import draft as DR  # noqa: E402
import prepare as PR  # noqa: E402
import thumbnail as TH  # noqa: E402
import footage as FT  # noqa: E402
import overlay as OV  # noqa: E402
import timeline as TL  # noqa: E402
from common import FPS, Project, die, load_json, need, save_json  # noqa: E402
from fonts import Fonts, fetch  # noqa: E402
from platforms import PLATFORMS, aspect_key, parse_platforms, scaled, union_safe  # noqa: E402

TEMPLATES = HERE.parent / "templates" / "project"
DEFAULT_COLORS = {"background": "#0f0f10", "accent": "#ff4d2e", "text": "#ffffff"}


def colors(brand: dict) -> dict:
    c = dict(DEFAULT_COLORS)
    c.update({k: v for k, v in (brand.get("colors") or {}).items() if k in DEFAULT_COLORS and v})
    return c


# ------------------------------------------------------------------ init / check
def cmd_init(a):
    root = Path(a.project)
    root.mkdir(parents=True, exist_ok=True)
    for d in ("brand/fonts", "music", "products"):
        (root / d).mkdir(parents=True, exist_ok=True)
    ids = [x.strip() for x in (a.products or "01-example-product").split(",") if x.strip()]
    for pid in ids:
        for sub in ("photos", "packaging", "clips", "music"):
            (root / "products" / pid / sub).mkdir(parents=True, exist_ok=True)
        pj = root / "products" / pid / "product.json"
        if not pj.exists():
            shutil.copy(TEMPLATES / "product.json", pj)
    for src, dst in (("brand.json", "brand/brand.json"), ("ASSETS.md", "ASSETS.md")):
        if not (root / dst).exists():
            shutil.copy(TEMPLATES / src, root / dst)
    print(f"scaffolded {root}:\n")
    print((TEMPLATES / "tree.txt").read_text())
    print("next: drop assets in, fill brand/brand.json + products/<id>/product.json, then "
          f"`promo.py check {root}`")


def cmd_check(a):
    need("ffmpeg")
    need("ffprobe")
    proj = Project(Path(a.project))
    ok = True
    b = proj.brand
    print(f"brand: {b.get('name') or '(brand.json missing name)'}  colors={colors(b)}")
    f = Fonts(proj.brand_dir, b)
    fd = proj.brand_dir / "fonts"
    has_fonts = fd.is_dir() and any(x.suffix.lower() in (".ttf", ".otf") for x in fd.iterdir())
    print(f"fonts: {f.describe()}" + ("" if has_fonts else "  (tip: `promo.py fonts <project> --fetch`)"))
    print(f"logo:  {proj.logo() or '— none (end card shows the brand name only)'}")
    print(f"shared music: {[p.name for p in proj.shared_music()] or '—'}")
    prods = proj.products(a.product)
    if not prods:
        die("no product folders in products/")
    for p in prods:
        ph, pk, cl, mu = p.photos(), p.packaging(), p.clips(), p.music()
        flag = []
        if len(ph) + len(cl) < 3:
            flag.append("needs ≥3 photos/clips")
        if not mu:
            flag.append("no music")
        if p.heic():
            flag.append(f"{len(p.heic())} HEIC/AVIF (run `promo.py prepare`)")
        if not (p.dir / "product.json").exists():
            flag.append("no product.json (name from folder)")
        ok &= not any("needs" in x for x in flag)
        print(f"  {p.id:<28} photos={len(ph):<3} packaging={len(pk):<3} clips={len(cl):<3} "
              f"music={mu.name if mu else '—':<22} {'; '.join(flag)}")
    print("OK" if ok else "fix the items above")


def cmd_prepare(a):
    proj = Project(Path(a.project))
    for p in proj.products(a.product):
        try:
            r = PR.prepare_product(p, a.stills, a.min_visuals)
        except RuntimeError as e:
            die(f"[{p.id}] {e}")
        for src, dst in r["converted"]:
            print(f"[{p.id}] {p.rel(dst)}  ← {src.name} (HEIC, original kept in _originals/)")
        if r["stills"]:
            print(f"[{p.id}] {len(r['stills'])} stills → {p.rel(r['stills'][0].parent)}/")
        if not r["converted"] and not r["stills"]:
            print(f"[{p.id}] nothing to do")


def cmd_fonts(a):
    proj = Project(Path(a.project))
    if a.fetch:
        fetch(proj.brand_dir / "fonts")
    print(Fonts(proj.brand_dir, proj.brand).describe())


# ------------------------------------------------------------------ analyze / draft / plan
def cmd_analyze(a):
    need("ffmpeg")
    proj = Project(Path(a.project))
    for p in proj.products(a.product):
        t = time.time()
        r = AN.analyze_product(p)
        m = r.get("music")
        print(f"[{p.id}] {len(r['photos'])} images, {len(r['clips'])} clips"
              + (f", music {m['bpm']:.0f} BPM, drop @{m['suggested_start']:.1f}s" if m else ", no music")
              + f"  ({time.time() - t:.1f}s)")
        for w in r["warnings"]:
            print(f"   ! {w}")
        for k, v in r.get("sheets", {}).items():
            print(f"   sheet {k}: {v}")


def cmd_draft(a):
    proj = Project(Path(a.project))
    for p in proj.products(a.product):
        DR.write_drafts(p, AN.load(p), a.force)


def storyboard(plan: dict, script: dict) -> str:
    L = [f"# {script.get('title') or plan['variant']}", ""]
    if script.get("concept"):
        L += [f"**Concept:** {script['concept']}", ""]
    if script.get("hook"):
        L += [f"**Hook (first second):** {script['hook']}", ""]
    m = plan["music"]
    L += [f"**Music:** {Path(m['file']).name if m['file'] else 'none'} from {m['start']:.2f}s · "
          f"{m['bpm']:.0f} BPM · length {plan['duration']:.1f}s · grade `{plan['style']['grade']}`", "",
          "| # | time | shot | motion / fx | transition in | on-screen text |",
          "|---|---|---|---|---|---|"]
    for s in plan["shots"]:
        if s["kind"] == "end":
            txt = " · ".join(x for x in (s.get("title"), s.get("price"), s.get("cta"), s.get("sub")) if x)
            L.append(f"| end | {s['t0']:.1f}–{s['t1']:.1f}s | end card{(' + ' + Path(s['src']).name) if s.get('src') else ''} "
                     f"| — | {s['transition']} | {txt} |")
            continue
        extra = []
        if s.get("sticker"):
            extra.append(f"sticker “{s['sticker'].get('text')}”")
        if s.get("price"):
            extra.append(f"price {s['price'].get('now')}" + (f" (was {s['price']['was']})" if s['price'].get('was') else ""))
        text = (s["text"] + (f" / {s['sub']}" if s.get("sub") else "")).replace("|", "/")
        L.append(f"| {s['i'] + 1} | {s['t0']:.1f}–{s['t1']:.1f}s | `{s['asset']}` | {s['motion']}"
                 f"{' + ' + ', '.join(s['fx']) if s['fx'] else ''} | {s['transition']} | "
                 f"{text}{' · ' + ', '.join(extra) if extra else ''} ({s['text_style']}) |")
    post = script.get("post") or {}
    if post:
        L += ["", "## Post", "", post.get("caption", ""), "", " ".join(post.get("hashtags", []))]
    return "\n".join(L) + "\n"


def get_plan(p, variant):
    analysis = AN.load(p)
    script = load_json(p.script_path(variant))
    if script is None:
        die(f"[{p.id}] no script {p.script_path(variant).relative_to(p.project.root)} — "
            "write one or run `promo.py draft`")
    plan = TL.build(p, script, analysis)
    (p.out / "scripts" / f"{variant}.md").write_text(storyboard(plan, script))
    return plan, script


def cmd_plan(a):
    proj = Project(Path(a.project))
    for p in proj.products(a.product):
        for v in variants(p, a.variant):
            plan, _ = get_plan(p, v)
            print(TL.describe(plan))
            print(f"  storyboard: {(p.out / 'scripts' / f'{v}.md').relative_to(proj.root)}")


def variants(p, arg):
    if arg and arg != "all":
        return [arg]
    vs = [s.stem for s in p.scripts()]
    if not vs:
        die(f"[{p.id}] no scripts in {p.out / 'scripts'} — run `promo.py draft` or write one")
    return vs


# ------------------------------------------------------------------ render
def compose(plan, brand, base: Path, out: Path, W, H, safe, fonts, logo, fast: bool):
    ctx = OV.Ctx(W, H, safe, fonts, colors(brand), plan["beats"], logo)
    n = int(round(plan["duration"] * FPS))
    dur = n / FPS
    m = plan["music"]
    inputs = ["-i", str(base), "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if m["file"]:
        inputs += ["-ss", f"{m['start']:.3f}", "-i", m["file"]]
        fade = min(1.2, dur * 0.15)
        af = (f"[2:a]atrim=0:{dur:.3f},asetpts=N/SR/TB,volume={m['volume']},"
              f"afade=t=out:st={dur - fade:.3f}:d={fade:.3f},"
              f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,apad[a]")
    else:
        inputs += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        af = "[2:a]anull[a]"
    fc = f"[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[v];{af}"
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
         "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "veryfast" if fast else "slow",
         "-crf", "23" if fast else "18", "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)],
        stdin=subprocess.PIPE)
    try:
        for fr in OV.render_overlay_frames(ctx, plan, brand, n, FPS):
            proc.stdin.write(fr)
    except BrokenPipeError:
        pass
    proc.stdin.close()
    proc.wait()
    if proc.returncode:
        die(f"compose failed for {out}")


def grab(video: Path, t: float, out: Path, width: int | None = None):
    vf = ["-vf", f"scale={width}:-2"] if width else []
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                    *vf, "-q:v", "2", str(out)], check=True)


def review_sheets(plan, vdir: Path, plats):
    rdir = vdir / "review"
    rdir.mkdir(parents=True, exist_ok=True)
    times = [(s["t0"] + 0.62 * s["dur"], s) for s in plan["shots"]]
    for name in plats:
        v = vdir / f"{name}.mp4"
        if not v.exists():
            continue
        tiles = []
        for i, (t, s) in enumerate(times):
            tmp = rdir / f".f{i}.jpg"
            grab(v, min(t, plan["duration"] - 0.05), tmp, 270)
            im = Image.open(tmp).convert("RGB")
            AN._label(im, f"{i + 1} {t:.1f}s", 16)
            tiles.append(im)
            tmp.unlink()
        cols = min(6, len(tiles))
        rows = (len(tiles) + cols - 1) // cols
        tw, th = tiles[0].size
        sheet = Image.new("RGB", (cols * (tw + 6) + 6, rows * (th + 6) + 6), (10, 10, 10))
        for i, im in enumerate(tiles):
            sheet.paste(im, (6 + (i % cols) * (tw + 6), 6 + (i // cols) * (th + 6)))
        sheet.save(rdir / f"{name}-shots.jpg", quality=86)
        # safe-zone guides over the hook frame
        spec = PLATFORMS[name]
        g = rdir / f"{name}-guides.jpg"
        grab(v, min(1.0, plan["duration"] / 2), g)
        im = Image.open(g).convert("RGBA")
        k = im.width / spec["size"][0]
        sf = spec["safe"]
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        red = (255, 40, 40, 90)
        d.rectangle([0, 0, im.width, sf["top"] * k], fill=red)
        d.rectangle([0, im.height - sf["bottom"] * k, im.width, im.height], fill=red)
        d.rectangle([im.width - sf["right"] * k, 0, im.width, im.height], fill=red)
        d.rectangle([0, 0, sf["left"] * k, im.height], fill=red)
        if name == "instagram-reels":       # 3:4 profile-grid crop
            y0 = (im.height - im.width * 4 / 3) / 2
            d.rectangle([0, y0, im.width, im.height - y0], outline=(255, 220, 0, 255), width=3)
        Image.alpha_composite(im, lay).convert("RGB").save(g, quality=86)


def write_post(script, plan, vdir: Path, plats):
    post = script.get("post") or {}
    cap = post.get("caption", "")
    tags = post.get("hashtags", [])
    L = [f"# Posting kit — {script.get('title', plan['variant'])}", "",
         f"Length {plan['duration']:.1f}s · music from {plan['music']['start']:.1f}s", ""]
    for name in plats:
        pp = (post.get("per_platform") or {}).get(name, {})
        n = pp.get("hashtags", 5)
        t = (pp.get("extra", []) + tags)[:n]
        L += [f"## {PLATFORMS[name]['label']} — `{name}.mp4`", "", pp.get("caption", cap), "", " ".join(t)]
        if pp.get("note"):
            L += ["", f"_{pp['note']}_"]
        L.append("")
    (vdir / "post.md").write_text("\n".join(L))
    (vdir / "description.txt").write_text(description(post) + "\n")


def description(post: dict, platform: str = "tiktok") -> str:
    """Ready-to-paste video description: post.description if the script has one,
    else caption + shop link + that platform's hashtags. Emoji are fine here."""
    if post.get("description"):
        return post["description"].strip()
    pp = (post.get("per_platform") or {}).get(platform, {})
    cap = pp.get("caption", post.get("caption", ""))
    link = post.get("link", "")
    tags = (pp.get("extra", []) + post.get("hashtags", []))[: pp.get("hashtags", 5)]
    parts = [cap]
    if link and link not in cap:
        parts.append(f"Shop: {link}")
    if tags:
        parts.append(" ".join(tags))
    return "\n\n".join(x for x in parts if x)


def cmd_post(a):
    """Rewrite post.md + description.txt from the scripts without re-rendering."""
    proj = Project(Path(a.project))
    plats = parse_platforms(a.platforms)
    for p in proj.products(a.product):
        for v in variants(p, a.variant):
            plan, script = get_plan(p, v)
            vdir = p.out / v / ("preview" if a.preview else "")
            vdir.mkdir(parents=True, exist_ok=True)
            write_post(script, plan, vdir, plats)
            print(f"  {(vdir / 'description.txt').relative_to(proj.root)}")


def render_variant(p, variant, plats, preview: bool, force: bool):
    proj = p.project
    brand = proj.brand
    plan, script = get_plan(p, variant)
    print(TL.describe(plan))
    fonts = Fonts(proj.brand_dir, brand)
    logo = proj.logo()
    factor = 0.5 if preview else 1.0
    vdir = p.out / variant / ("preview" if preview else "")
    build = p.out / "build" / variant
    groups: dict[str, list[str]] = {}
    for name in plats:
        groups.setdefault(aspect_key(PLATFORMS[name]["size"]), []).append(name)
    cols = {**colors(brand)}
    for ak, names in groups.items():
        size0 = PLATFORMS[names[0]]["size"]
        (W, H), _ = scaled(size0, union_safe(size0), factor)
        key = hashlib.sha1(json.dumps([plan, cols, W, H, preview], sort_keys=True).encode()).hexdigest()[:16]
        base = build / f"base-{ak}{'-preview' if preview else ''}.mp4"
        keyf = base.with_suffix(".key")
        if force or not base.exists() or not keyf.exists() or keyf.read_text() != key:
            t = time.time()
            print(f"  footage {ak} {W}x{H}")
            FT.render_base(plan, W, H, cols, base, fast=preview)
            keyf.write_text(key)
            print(f"    done in {time.time() - t:.0f}s")
        done = {}
        for name in names:
            spec = PLATFORMS[name]
            (W, H), safe = scaled(spec["size"], spec["safe"], factor)
            out = vdir / f"{name}.mp4"
            sig = json.dumps(safe, sort_keys=True)
            if sig in done:                    # identical canvas + safe zone → same file
                shutil.copy(done[sig], out)
                print(f"  {name}: same layout as {done[sig].name}, copied")
                continue
            t = time.time()
            compose(plan, brand, base, out, W, H, safe, fonts, logo, preview)
            done[sig] = out
            print(f"  -> {out.relative_to(proj.root)}  ({time.time() - t:.0f}s)")
    covers = vdir / "covers"
    covers.mkdir(parents=True, exist_ok=True)
    s0 = plan["shots"][0]
    for name in plats:
        grab(vdir / f"{name}.mp4", min(1.0, s0["t1"] - 0.1), covers / f"{name}.jpg")
    make_thumbnails(p, script, plats, vdir, factor)
    review_sheets(plan, vdir, plats)
    write_post(script, plan, vdir, plats)
    shutil.copy(p.out / "scripts" / f"{variant}.md", vdir / "script.md")
    print(f"  review: {(vdir / 'review').relative_to(proj.root)}/  posting kit: "
          f"{(vdir / 'post.md').relative_to(proj.root)}")


def make_thumbnails(p, script, plats, vdir: Path, factor: float = 1.0):
    """Designed cover per platform → <variant>/thumbnails/<platform>.jpg (see thumbnail.py)."""
    proj = p.project
    spec = TH.default_spec(p, script, AN.load(p))
    fonts = Fonts(proj.brand_dir, proj.brand)
    done = {}
    for name in plats:
        pspec = PLATFORMS[name]
        (W, H), safe = scaled(pspec["size"], pspec["safe"], factor)
        out = vdir / "thumbnails" / f"{name}.jpg"
        sig = json.dumps([W, H, safe], sort_keys=True)
        if sig in done:
            shutil.copy(done[sig], out)
            continue
        cover = vdir / "covers" / f"{name}.jpg"
        TH.render(p, spec, colors(proj.brand), fonts, proj.logo(), W, H, safe, out,
                  cover if cover.exists() else None)
        done[sig] = out
    print(f"  thumbnails: {(vdir / 'thumbnails').relative_to(proj.root)}/")


def cmd_thumbnails(a):
    proj = Project(Path(a.project))
    plats = parse_platforms(a.platforms)
    for p in proj.products(a.product):
        for v in variants(p, a.variant):
            script = load_json(p.script_path(v))
            vdir = p.out / v / ("preview" if a.preview else "")
            make_thumbnails(p, script, plats, vdir, 0.5 if a.preview else 1.0)


def cmd_render(a):
    need("ffmpeg")
    proj = Project(Path(a.project))
    plats = parse_platforms(a.platforms)
    for p in proj.products(a.product):
        for v in variants(p, a.variant):
            print(f"[{p.id}/{v}] → {', '.join(plats)}{' (preview)' if a.preview else ''}")
            render_variant(p, v, plats, a.preview, a.force)


def cmd_review(a):
    proj = Project(Path(a.project))
    plats = parse_platforms(a.platforms)
    for p in proj.products(a.product):
        for v in variants(p, a.variant):
            plan, _ = get_plan(p, v)
            vdir = p.out / v / ("preview" if a.preview else "")
            review_sheets(plan, vdir, plats)
            print(f"  {(vdir / 'review').relative_to(proj.root)}/")


def cmd_all(a):
    need("ffmpeg")
    proj = Project(Path(a.project))
    plats = parse_platforms(a.platforms)
    for p in proj.products(a.product):
        print(f"== {p.id}")
        AN.analyze_product(p)
        if not p.scripts():
            DR.write_drafts(p, AN.load(p))
        for v in variants(p, "all"):
            render_variant(p, v, plats, a.preview, a.force)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["init", "check", "prepare", "fonts", "analyze", "draft", "plan", "render", "thumbnails", "post", "review", "all"])
    ap.add_argument("project", help="brand project folder (holds brand/ and products/)")
    ap.add_argument("--product", help="one product folder name (default: all)")
    ap.add_argument("--products", help="init: comma-separated product folder names to create")
    ap.add_argument("--variant", default="all", help="script variant (file stem in output/<id>/scripts), or all")
    ap.add_argument("--platforms", help="comma list or 'all' (default: the six main platforms)")
    ap.add_argument("--preview", action="store_true", help="half-resolution fast render")
    ap.add_argument("--force", action="store_true", help="re-render footage / overwrite drafts")
    ap.add_argument("--stills", type=int, default=0,
                    help="prepare: sharp stills to extract per clip into photos/stills/ (default 0)")
    ap.add_argument("--min-visuals", type=int, default=0,
                    help="prepare: only extract stills when photos+clips < this (default: always)")
    ap.add_argument("--fetch", action="store_true", help="fonts: download the curated OFL fonts")
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()

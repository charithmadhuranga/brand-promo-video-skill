"""Script (scripts/<variant>.json) → resolved plan with exact times.

Shots are measured in BEATS of the chosen music window, so every cut lands
on the beat. `beats` may be fractional (0.5 = a half-beat flurry cut) and
`dur` (seconds) overrides beats. A transition into a shot is centred on the
cut: it runs from t0 - d/2 to t0 + d/2, so the whoosh/flash peaks on the beat.
"""

from __future__ import annotations

from pathlib import Path

import music as M
from common import Product, die, load_json, media_info
from platforms import MAX_SECONDS

TRANSITIONS = {"cut": 0.0, "fade": 0.35, "flash": 0.22, "whip-left": 0.26, "whip-right": 0.26,
               "whip-up": 0.26, "whip-down": 0.26, "slide-left": 0.3, "slide-right": 0.3,
               "zoom": 0.3, "glitch": 0.2, "wipe": 0.36}
MOTIONS = {"none", "push-in", "pull-out", "snap-zoom", "beat-zoom", "pan-left", "pan-right",
           "pan-up", "pan-down", "shake", "tilt", "drift", "float"}
FX = {"flash", "glitch", "bw", "blur-in", "strobe"}
LAYOUTS = {"auto", "fill", "fit", "card"}
TEXT_STYLES = {"pop", "box", "outline", "beat", "minimal", "type"}
GRADES = {"none", "clean", "warm", "cool", "film", "moody", "vivid", "bw"}
RAMPS = {"fast-slow", "slow-fast", "slow-mo"}


def _beat_time(grid: list[float], b: float) -> float:
    """Time of (possibly fractional) beat index b on the grid."""
    i = int(b)
    frac = b - i
    if i + 1 >= len(grid):
        step = grid[-1] - grid[-2]
        return grid[-1] + (b - (len(grid) - 1)) * step
    return grid[i] + frac * (grid[i + 1] - grid[i])


def build(prod: Product, script: dict, analysis: dict) -> dict:
    style = {"grade": "clean", "text_style": "pop", "transition": "cut", "beat_pulse": True,
             "vignette": 0.18, "grain": 0.0, "text_align": "center", "logo_bug": None,
             **(script.get("style") or {})}
    if style["grade"] not in GRADES:
        die(f"style.grade {style['grade']!r} not in {sorted(GRADES)}")

    mus = analysis.get("music")
    mcfg = script.get("music") or {}
    music_path = None
    if mcfg.get("file"):
        music_path = prod.resolve(mcfg["file"])
        if not mus or Path(mus["file"]).name != music_path.name:
            mus = M.analyze(music_path)
    elif mus:
        music_path = prod.resolve(mus["file"])
    start = mcfg.get("start", mus["suggested_start"] if mus else 0.0)
    if mus and mcfg.get("snap", True):
        start = M.snap_start(mus, float(start))
    grid = M.grid_from(mus, start, MAX_SECONDS + 10)

    shots = list(script.get("shots") or [])
    if not shots:
        die("script has no shots")
    out, beat = [], 0.0
    photos = {p["file"]: p for p in analysis.get("photos", [])}
    clips = {c["file"]: c for c in analysis.get("clips", [])}

    for i, s in enumerate(shots):
        asset = s.get("asset")
        if not asset:
            die(f"shot {i}: missing asset")
        src = prod.resolve(asset)
        if "dur" in s:
            t0 = _beat_time(grid, beat)
            t1 = t0 + float(s["dur"])
            # continue counting beats from the nearest grid point after t1
            beat = min(range(len(grid)), key=lambda k: abs(grid[k] - t1))
            t1 = grid[beat] if abs(grid[beat] - t1) < 0.12 else t1
        else:
            n = float(s.get("beats", 2))
            if n <= 0:
                die(f"shot {i}: beats must be > 0")
            t0, t1 = _beat_time(grid, beat), _beat_time(grid, beat + n)
            beat += n
        tr = s.get("transition", style["transition"] if i else "cut")
        if tr not in TRANSITIONS:
            die(f"shot {i}: transition {tr!r} not in {sorted(TRANSITIONS)}")
        motion = s.get("motion", "drift" if src.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else "push-in")
        if motion not in MOTIONS:
            die(f"shot {i}: motion {motion!r} not in {sorted(MOTIONS)}")
        bad_fx = [f for f in s.get("fx", []) if f not in FX]
        if bad_fx:
            die(f"shot {i}: fx {bad_fx} not in {sorted(FX)}")
        layout = s.get("layout", "auto")
        if layout not in LAYOUTS:
            die(f"shot {i}: layout {layout!r} not in {sorted(LAYOUTS)}")
        ts = s.get("text_style", style["text_style"])
        if s.get("text") and ts not in TEXT_STYLES:
            die(f"shot {i}: text_style {ts!r} not in {sorted(TEXT_STYLES)}")
        is_clip = src.suffix.lower() in {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
        info = clips.get(asset) or (media_info(src) if is_clip else photos.get(asset, {}))
        shot = {"i": i, "asset": asset, "src": str(src), "kind": "clip" if is_clip else "photo",
                "t0": round(t0, 4), "t1": round(t1, 4), "dur": round(t1 - t0, 4),
                "transition": tr, "d_in": TRANSITIONS[tr], "motion": motion,
                "fx": list(s.get("fx", [])), "layout": layout, "focus": s.get("focus"),
                "subject": (info or {}).get("subject"),
                "brightness": (info or {}).get("brightness"), "scrim": s.get("scrim"),
                "text": s.get("text", ""), "sub": s.get("sub", ""), "text_style": ts,
                "text_pos": s.get("text_pos", "center"), "text_span": int(s.get("text_span", 1)),
                "text_size": s.get("text_size"), "align": s.get("align", style["text_align"]),
                "sticker": s.get("sticker"), "price": s.get("price"),
                "grade": s.get("grade")}
        if is_clip:
            speed = float(s.get("speed", 1.0))
            ramp = s.get("ramp")
            if ramp and ramp not in RAMPS:
                die(f"shot {i}: ramp {ramp!r} not in {sorted(RAMPS)}")
            cin = s.get("in")
            if cin is None:
                best = (info or {}).get("best_windows") or []
                cin = best[0]["from"] if best else 0.0
            shot.update({"in": float(cin), "speed": speed, "ramp": ramp,
                         "src_duration": float((info or {}).get("duration") or media_info(src)["duration"]),
                         "src_w": (info or {}).get("w"), "src_h": (info or {}).get("h")})
        out.append(shot)

    end = script.get("end")
    if end:
        n = float(end.get("beats", 4))
        t0, t1 = _beat_time(grid, beat), _beat_time(grid, beat + n)
        if "dur" in end:
            t1 = t0 + float(end["dur"])
        meta = prod.meta
        tr = end.get("transition", "flash")
        e = {"i": len(out), "kind": "end", "t0": round(t0, 4), "t1": round(t1, 4),
             "dur": round(t1 - t0, 4), "transition": tr, "d_in": TRANSITIONS.get(tr, 0.2),
             "motion": "none", "fx": [], "layout": "fill",
             "bg": end.get("bg", "blur"),
             "asset": end.get("asset"), "src": str(prod.resolve(end["asset"])) if end.get("asset") else None,
             "title": end.get("title", prod.name),
             "price": end.get("price", meta.get("price", "")),
             "was": end.get("was", meta.get("compare_at", "")),
             "cta": end.get("cta", meta.get("cta") or prod.project.brand.get("cta") or "Shop now"),
             "sub": end.get("sub", prod.project.brand.get("handle", "")),
             "logo": end.get("logo", True)}
        out.append(e)

    # clamp transitions so each shot keeps a clean middle
    for k in range(1, len(out)):
        d = out[k]["d_in"]
        lim = 0.6 * min(out[k - 1]["dur"], out[k]["dur"])
        out[k]["d_in"] = round(min(d, lim), 3)
    out[0]["d_in"] = 0.0
    for k, s in enumerate(out):
        s["d_out"] = out[k + 1]["d_in"] if k + 1 < len(out) else 0.0
        s["vis0"] = round(s["t0"] - s["d_in"] / 2, 4)      # first frame where the shot is seen
        s["vis1"] = round(s["t1"] + s["d_out"] / 2, 4)

    total = out[-1]["t1"]
    for s in out:          # clips: make sure the source window exists
        if s["kind"] != "clip":
            continue
        need = (s["vis1"] - s["vis0"]) * s["speed"] * (1.3 if s.get("ramp") == "slow-fast" or
                                                         s.get("ramp") == "fast-slow" else 1.0)
        if s["in"] + need > s["src_duration"]:
            s["in"] = round(max(0.0, s["src_duration"] - need), 3)
            if s["src_duration"] < need:
                s["warn"] = (f"clip is {s['src_duration']:.1f}s but the shot needs {need:.1f}s: "
                             "last frame holds (lower beats or raise speed)")
    return {"product": prod.id, "variant": script.get("variant", "A"), "title": script.get("title", ""),
            "duration": round(total, 3), "style": style,
            "music": {"file": str(music_path) if music_path else None, "start": round(start, 3),
                      "bpm": mus["bpm"] if mus else 120.0, "volume": float(mcfg.get("volume", 1.0))},
            "beats": [b for b in grid if b <= total + 0.01],
            "shots": out}


def load_plan(prod: Product, variant: str, analysis: dict) -> dict:
    sp = prod.script_path(variant)
    script = load_json(sp)
    if script is None:
        die(f"no script {sp} — write one (references/script-format.md) or run `promo.py draft`")
    return build(prod, script, analysis)


def describe(plan: dict) -> str:
    lines = [f"{plan['product']} / {plan['variant']}  {plan['duration']:.2f}s  "
             f"music @{plan['music']['start']:.2f}s {plan['music']['bpm']:.1f} BPM"]
    for s in plan["shots"]:
        if s["kind"] == "end":
            lines.append(f"  {s['t0']:6.2f}-{s['t1']:6.2f}  END   {s['title']} | {s['cta']} | {s['sub']}")
            continue
        extra = f" in={s['in']:.2f} x{s['speed']}" if s["kind"] == "clip" else ""
        lines.append(f"  {s['t0']:6.2f}-{s['t1']:6.2f}  {s['transition']:<10} {s['asset'][:28]:<28} "
                     f"{s['motion']:<9}{extra}  {s['text'][:40]}")
        if s.get("warn"):
            lines.append(f"     ! {s['warn']}")
    if plan["duration"] > MAX_SECONDS:
        lines.append(f"  ! {plan['duration']:.1f}s is over {MAX_SECONDS:.0f}s: cut shots")
    return "\n".join(lines)

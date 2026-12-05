"""Font resolution: brand fonts first, then fetched OFL fonts, then the system.

brand.json → "fonts": {"display": "fonts/Anton-Regular.ttf", "body": "fonts/Poppins-Medium.ttf"}
Paths are relative to brand/. With no brand fonts, brand/fonts/*.ttf is
scanned (display = the heaviest/condensed-looking name). `promo.py fonts
--fetch` downloads a small curated set of free (SIL OFL) Google Fonts into
brand/fonts/ — always better than the system fallback for promo typography.
"""

from __future__ import annotations

import shutil
import subprocess
import urllib.request
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

GF = "https://github.com/google/fonts/raw/main/ofl"
CURATED = {
    # display (headlines, big beat words)
    "Anton-Regular.ttf": f"{GF}/anton/Anton-Regular.ttf",
    "BebasNeue-Regular.ttf": f"{GF}/bebasneue/BebasNeue-Regular.ttf",
    "ArchivoBlack-Regular.ttf": f"{GF}/archivoblack/ArchivoBlack-Regular.ttf",
    "DMSerifDisplay-Regular.ttf": f"{GF}/dmserifdisplay/DMSerifDisplay-Regular.ttf",
    # body (subs, CTA, prices)
    "Poppins-Bold.ttf": f"{GF}/poppins/Poppins-Bold.ttf",
    "Poppins-SemiBold.ttf": f"{GF}/poppins/Poppins-SemiBold.ttf",
    "Poppins-Medium.ttf": f"{GF}/poppins/Poppins-Medium.ttf",
}

# Ranked by how good they look as the headline font of a fashion promo.
DISPLAY_PREF = ("anton", "bebas", "archivo", "oswald", "league", "montserrat-black", "black",
                "extrabold", "heavy", "condensed", "bold", "serifdisplay", "display")
BODY_PREF = ("poppins-semibold", "poppins-medium", "inter", "semibold", "medium", "poppins",
             "regular", "bold")

SYSTEM_BOLD = ["DejaVu Sans:bold", "Liberation Sans:bold", "Arial:bold", "Helvetica:bold", "sans:bold"]
SYSTEM_REG = ["DejaVu Sans", "Liberation Sans", "Arial", "Helvetica", "sans"]


def fetch(dest: Path) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    got = []
    for name, url in CURATED.items():
        p = dest / name
        if not p.exists():
            try:
                with urllib.request.urlopen(url, timeout=30) as r, open(p, "wb") as f:
                    shutil.copyfileobj(r, f)
                print(f"  fetched {name}")
            except Exception as e:     # network down etc.: keep going with what we have
                print(f"  could not fetch {name}: {e}")
                p.unlink(missing_ok=True)
                continue
        got.append(p)
    return got


def _fc(pattern: str) -> Path | None:
    if not shutil.which("fc-match"):
        return None
    r = subprocess.run(["fc-match", "-f", "%{file}", pattern], capture_output=True, text=True)
    p = Path(r.stdout.strip())
    return p if r.returncode == 0 and p.suffix.lower() in (".ttf", ".otf", ".ttc") and p.exists() else None


def _rank(paths: list[Path], prefs) -> Path | None:
    def score(p: Path):
        n = p.stem.lower()
        for i, key in enumerate(prefs):
            if key in n:
                return i
        return len(prefs)
    paths = [p for p in paths if "italic" not in p.stem.lower()]
    return min(paths, key=score) if paths else None


class Fonts:
    def __init__(self, brand_dir: Path, brand: dict):
        cfg = brand.get("fonts", {}) or {}
        found = sorted(p for p in (brand_dir / "fonts").glob("*") if p.suffix.lower() in (".ttf", ".otf")) \
            if (brand_dir / "fonts").is_dir() else []

        def pick(key, prefs, system):
            if cfg.get(key):
                p = brand_dir / cfg[key]
                if p.exists():
                    return p
                print(f"  warning: brand font {cfg[key]} not found, falling back")
            p = _rank(found, prefs)
            if p:
                return p
            for pat in system:
                p = _fc(pat)
                if p:
                    return p
            return None

        self.display_path = pick("display", DISPLAY_PREF, SYSTEM_BOLD)
        self.body_path = pick("body", BODY_PREF, SYSTEM_BOLD)
        self.uppercase_display = bool(self.display_path and any(
            k in self.display_path.stem.lower() for k in ("anton", "bebas", "oswald", "league")))

    @lru_cache(maxsize=256)
    def get(self, kind: str, size: int) -> ImageFont.FreeTypeFont:
        path = self.display_path if kind == "display" else self.body_path
        size = max(6, int(size))
        if path:
            return ImageFont.truetype(str(path), size)
        return ImageFont.load_default(size)

    def describe(self) -> str:
        d = self.display_path.name if self.display_path else "Pillow default"
        b = self.body_path.name if self.body_path else "Pillow default"
        return f"display={d} body={b}"

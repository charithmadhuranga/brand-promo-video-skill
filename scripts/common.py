"""Shared helpers: project discovery, asset classification, ffmpeg/ffprobe wrappers."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

FPS = 30

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
HEIC_EXT = {".heic", ".heif", ".avif"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".opus"}

# ISO-BMFF brands of HEIC/HEIF/AVIF stills (bytes 8-12 after "ftyp").
HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1", b"avif", b"avis"}

# Words in a loose image's filename that mark it as packaging, not product.
PACKAGING_HINTS = ("pack", "box", "bag", "tag", "label", "unbox", "parcel", "wrap", "mailer")


def is_heif(p: Path) -> bool:
    """True for HEIC/HEIF/AVIF content whatever the file is called (phones
    save HEIC, and renamed files like `package.png` are common)."""
    if p.suffix.lower() in HEIC_EXT:
        return True
    try:
        with open(p, "rb") as f:
            head = f.read(12)
    except OSError:
        return False
    return len(head) == 12 and head[4:8] == b"ftyp" and head[8:12] in HEIF_BRANDS


def die(msg: str) -> None:
    sys.exit(f"error: {msg}")


def need(tool: str) -> None:
    if not shutil.which(tool):
        die(f"{tool} not found on PATH (install ffmpeg)")


def run(cmd, quiet: bool = True, **kw):
    cmd = [str(c) for c in cmd]
    if not quiet:
        print("  $", " ".join(cmd)[:240])
    r = subprocess.run(cmd, **kw)
    if r.returncode:
        die(f"command failed (exit {r.returncode}): {' '.join(cmd)[:300]}")
    return r


def load_json(p: Path, default=None):
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError as e:
        die(f"{p}: invalid JSON ({e})")


def save_json(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def ffprobe(p: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format",
                        "-show_streams", str(p)], capture_output=True, text=True)
    if r.returncode:
        return {}
    return json.loads(r.stdout or "{}")


def media_info(p: Path) -> dict:
    """Duration, display size (rotation applied), fps, has_audio."""
    info = ffprobe(p)
    out = {"duration": float(info.get("format", {}).get("duration", 0) or 0),
           "has_audio": False, "w": 0, "h": 0, "fps": 0.0}
    for s in info.get("streams", []):
        if s.get("codec_type") == "audio":
            out["has_audio"] = True
        if s.get("codec_type") == "video" and not out["w"]:
            w, h = int(s.get("width", 0)), int(s.get("height", 0))
            rot = 0
            for sd in s.get("side_data_list", []) or []:
                if "rotation" in sd:
                    rot = int(float(sd["rotation"]))
            rot = int(float(s.get("tags", {}).get("rotate", rot)))
            if abs(rot) % 180 == 90:
                w, h = h, w
            out["w"], out["h"] = w, h
            num, _, den = (s.get("avg_frame_rate") or "0/1").partition("/")
            try:
                out["fps"] = round(float(num) / float(den or 1), 3)
            except (ValueError, ZeroDivisionError):
                out["fps"] = 0.0
            if s.get("duration"):
                out["duration"] = float(s["duration"])
    return out


# ------------------------------------------------------------------ project
class Project:
    """A brand project folder:

        <root>/brand/brand.json, logo.png, fonts/
        <root>/music/                     shared tracks (optional)
        <root>/products/<id>/             one folder per product
        <root>/output/<id>/               everything generated
    """

    def __init__(self, root: Path):
        self.root = root.resolve()
        if not (self.root / "products").is_dir():
            die(f"{self.root} has no products/ folder — run `promo.py init {root}` first "
                "or check the path")
        self.brand_dir = self.root / "brand"
        self.brand = load_json(self.brand_dir / "brand.json", {}) or {}

    def products(self, only: str | None = None) -> list["Product"]:
        dirs = sorted(d for d in (self.root / "products").iterdir()
                      if d.is_dir() and not d.name.startswith((".", "_")))
        if only:
            dirs = [d for d in dirs if d.name == only]
            if not dirs:
                die(f"no product folder products/{only}")
        return [Product(self, d) for d in dirs]

    def logo(self) -> Path | None:
        name = self.brand.get("logo")
        cands = [self.brand_dir / name] if name else []
        cands += sorted(p for p in self.brand_dir.glob("logo*") if p.suffix.lower() in IMAGE_EXT)
        return next((p for p in cands if p.exists()), None)

    def shared_music(self) -> list[Path]:
        d = self.root / "music"
        return sorted(p for p in d.iterdir() if p.suffix.lower() in AUDIO_EXT) if d.is_dir() else []


class Product:
    def __init__(self, project: Project, folder: Path):
        self.project = project
        self.dir = folder
        self.id = folder.name
        self.meta = load_json(folder / "product.json", {}) or {}
        self.out = project.root / "output" / self.id

    @property
    def name(self) -> str:
        if self.meta.get("name"):
            return self.meta["name"]
        stem = self.id
        if stem[:2].isdigit() and "-" in stem:       # "01-linen-shirt" → "Linen Shirt"
            stem = stem.split("-", 1)[1]
        return stem.replace("-", " ").replace("_", " ").title()

    def _files(self, sub: str, exts) -> list[Path]:
        d = self.dir / sub
        if not d.is_dir():
            return []
        return sorted(p for p in d.rglob("*") if p.is_file() and p.suffix.lower() in exts
                      and not p.name.startswith(".") and not (exts is IMAGE_EXT and is_heif(p)))

    def _loose(self, exts) -> list[Path]:
        return sorted(p for p in self.dir.iterdir() if p.is_file() and p.suffix.lower() in exts
                      and not (exts is IMAGE_EXT and is_heif(p)))

    def photos(self) -> list[Path]:
        loose = [p for p in self._loose(IMAGE_EXT) if not any(h in p.stem.lower() for h in PACKAGING_HINTS)]
        return self._files("photos", IMAGE_EXT) + loose

    def packaging(self) -> list[Path]:
        loose = [p for p in self._loose(IMAGE_EXT) if any(h in p.stem.lower() for h in PACKAGING_HINTS)]
        return self._files("packaging", IMAGE_EXT) + loose

    def clips(self) -> list[Path]:
        return self._files("clips", VIDEO_EXT) + self._loose(VIDEO_EXT)

    def heic(self) -> list[Path]:
        """HEIC/AVIF images (by content) not yet converted by `promo.py prepare`."""
        return [p for p in self.dir.rglob("*") if p.is_file() and "_originals" not in p.parts
                and p.suffix.lower() in IMAGE_EXT | HEIC_EXT and is_heif(p)]

    def music(self) -> Path | None:
        if self.meta.get("music"):
            for base in (self.dir, self.project.root):
                p = base / self.meta["music"]
                if p.exists():
                    return p
        own = self._files("music", AUDIO_EXT) + self._loose(AUDIO_EXT)
        if own:
            return own[0]
        if self.project.brand.get("music"):
            p = self.project.root / self.project.brand["music"]
            if p.exists():
                return p
        shared = self.project.shared_music()
        return shared[0] if shared else None

    def rel(self, p: Path) -> str:
        """Asset path as written in scripts: relative to the product folder,
        or to the project root for shared files (prefixed with '/')."""
        # Symlinked assets (e.g. linked from a shared media folder) keep their
        # link path: resolving would point outside the project.
        p = Path(os.path.abspath(p))
        for base, pre in ((Path(os.path.abspath(self.dir)), ""), (Path(os.path.abspath(self.project.root)), "/")):
            try:
                return pre + str(p.relative_to(base))
            except ValueError:
                pass
        for base, pre in ((self.dir.resolve(), ""), (self.project.root, "/")):
            try:
                return pre + str(p.resolve().relative_to(base))
            except ValueError:
                pass
        return str(p)

    def resolve(self, ref: str) -> Path:
        p = (self.project.root / ref[1:]) if ref.startswith("/") else (self.dir / ref)
        if not p.exists():
            die(f"[{self.id}] asset not found: {ref}")
        return p

    def scripts(self) -> list[Path]:
        d = self.out / "scripts"
        return sorted(d.glob("*.json")) if d.is_dir() else []

    def script_path(self, variant: str) -> Path:
        return self.out / "scripts" / f"{variant}.json"

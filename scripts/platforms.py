"""Output presets per platform: canvas size and the UI safe zones.

Safe-zone margins are pixels at 1080-wide resolution where the platform's
own interface (top tabs, right-hand action rail, bottom caption/username/
audio strip) covers the video. Text and key graphics stay inside them.
Values are deliberately conservative (union of current iOS/Android layouts).
"""

from __future__ import annotations

PLATFORMS: dict[str, dict] = {
    "tiktok": {
        "label": "TikTok", "size": (1080, 1920),
        "safe": {"top": 160, "bottom": 440, "left": 64, "right": 150},
        "ideal": (9, 34),
    },
    "instagram-reels": {
        # top 250 also keeps text inside the 3:4 profile-grid crop (y 240-1680)
        "label": "Instagram Reels", "size": (1080, 1920),
        "safe": {"top": 250, "bottom": 440, "left": 64, "right": 140},
        "ideal": (7, 30),
    },
    "youtube-shorts": {
        "label": "YouTube Shorts", "size": (1080, 1920),
        "safe": {"top": 170, "bottom": 400, "left": 64, "right": 150},
        "ideal": (15, 45),
    },
    "facebook-reels": {
        "label": "Facebook Reels", "size": (1080, 1920),
        "safe": {"top": 250, "bottom": 480, "left": 64, "right": 140},
        "ideal": (9, 30),
    },
    "instagram-feed": {
        "label": "Instagram feed (4:5)", "size": (1080, 1350),
        "safe": {"top": 70, "bottom": 90, "left": 64, "right": 64},
        "ideal": (6, 30),
    },
    "facebook-feed": {
        "label": "Facebook feed (4:5)", "size": (1080, 1350),
        "safe": {"top": 70, "bottom": 90, "left": 64, "right": 64},
        "ideal": (6, 30),
    },
    "square": {
        "label": "Square 1:1 (feed/ads)", "size": (1080, 1080),
        "safe": {"top": 60, "bottom": 70, "left": 60, "right": 60},
        "ideal": (6, 30),
    },
}

DEFAULT_PLATFORMS = ["tiktok", "instagram-reels", "youtube-shorts", "facebook-reels",
                     "instagram-feed", "facebook-feed"]
MAX_SECONDS = 59.0   # under 60 s every platform treats it as a short/reel


def aspect_key(size: tuple[int, int]) -> str:
    w, h = size
    return {(1080, 1920): "9x16", (1080, 1350): "4x5", (1080, 1080): "1x1"}.get((w, h), f"{w}x{h}")


def union_safe(size: tuple[int, int]) -> dict:
    """Largest margins of every platform sharing this canvas size (used for
    graphics baked into the shared footage layer)."""
    keys = ("top", "bottom", "left", "right")
    same = [p["safe"] for p in PLATFORMS.values() if p["size"] == tuple(size)]
    return {k: max(s[k] for s in same) for k in keys} if same else dict.fromkeys(keys, 64)


def parse_platforms(arg: str | None) -> list[str]:
    if not arg or arg == "all":
        return list(DEFAULT_PLATFORMS)
    names = [x.strip() for x in arg.split(",") if x.strip()]
    bad = [n for n in names if n not in PLATFORMS]
    if bad:
        raise SystemExit(f"unknown platform(s) {bad}; choose from {list(PLATFORMS)}")
    return names


def scaled(size: tuple[int, int], safe: dict, factor: float) -> tuple[tuple[int, int], dict]:
    """Preview renders run at a fraction of full size."""
    w, h = size
    return ((int(w * factor) // 2 * 2, int(h * factor) // 2 * 2),
            {k: v * factor for k, v in safe.items()})

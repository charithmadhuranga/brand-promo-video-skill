# Platforms: outputs, safe zones, lengths

Every variant renders these files (pick others with `--platforms`):

| file | canvas | safe zone (px from top / bottom / left / right) | sweet-spot length |
|---|---|---|---|
| `tiktok.mp4` | 1080×1920 (9:16) | 160 / 440 / 64 / 150 | 9–34 s |
| `instagram-reels.mp4` | 1080×1920 | 250 / 440 / 64 / 140 (also inside the 3:4 profile-grid crop) | 7–30 s |
| `youtube-shorts.mp4` | 1080×1920 | 170 / 400 / 64 / 150 | 15–45 s |
| `facebook-reels.mp4` | 1080×1920 | 250 / 480 / 64 / 140 | 9–30 s |
| `instagram-feed.mp4` | 1080×1350 (4:5) | 70 / 90 / 64 / 64 | 6–30 s |
| `facebook-feed.mp4` | 1080×1350 (4:5) | 70 / 90 / 64 / 64 | 6–30 s |
| `square.mp4` (opt-in) | 1080×1080 | 60 / 70 / 60 / 60 | ads, marketplace |

The safe-zone margins are where the app's own UI sits (tabs, the right-hand
like/share rail, the caption/username/audio strip). They are conservative
unions of current iOS/Android layouts. Edit `scripts/platforms.py` if a
platform changes its UI.

How rendering is shared: footage is rendered once per canvas size (9:16 and
4:5), then text/graphics are laid out per platform inside that platform's
safe zone. Platforms with identical canvas and safe zone (Instagram and Facebook feed)
are rendered once and copied.

Encoding: H.264 High, yuv420p, 30 fps, CRF 18, AAC 192 kb/s 48 kHz, music
loudness-normalised to −14 LUFS (what the apps normalise to), `+faststart`.
Under 60 s so every app treats it as a short/reel.

## Posting tips (put the relevant ones in post.md notes)

- **TikTok**: caption 1 line + 3–5 hashtags. If you post with your own audio, the
  track plays as "original sound"; licensed tracks only.
- **Instagram Reels**: upload `thumbnails/instagram-reels.jpg` as the cover (or pick `covers/instagram-reels.jpg`).
  The grid crops it to 3:4, so key text stays in the middle band (already done).
  Turn on "Also share to feed" only if you are not posting the 4:5 version.
- **YouTube Shorts**: the title is the hook line; add `#shorts`.
- **Facebook**: Reels for reach, the 4:5 feed version for boosted posts/ads; put
  the shop link in the caption.
- Post the A and B variants on different days (or as an A/B ad test) and keep
  the one with better 3-second retention.

# Brand promo videos (agent instructions)

Paste into a repo's AGENTS.md / CLAUDE.md / GEMINI.md, or point your agent at
`SKILL.md` in this skill. The skill lives at `<skill>` (e.g.
`~/.agents/skills/brand-promo-video-skill`).

Goal: short beat-synced promo videos for TikTok, Instagram Reels/feed,
Facebook Reels/feed and YouTube Shorts from a brand's music, photos,
packaging photos and clips.

1. The user's project folder must look like this (create with `promo.py init`):
   `brand/{brand.json,logo.png,fonts/}`, `music/`, `products/<id>/{product.json,music/,photos/,packaging/,clips/}`.
2. `python <skill>/scripts/promo.py check <project>` → fix flagged items
   (`promo.py prepare <project> [--stills 6]` converts HEIC and adds stills from clips).
3. `promo.py analyze <project>` → LOOK at `output/<id>/analysis/{photos.jpg,clips.jpg,music.png}`.
4. Write `output/<id>/scripts/A.json` and `B.json` following
   `<skill>/references/script-writing.md` + `script-format.md` (or start from `promo.py draft`).
5. `promo.py plan <project> --product <id>` → show the user `scripts/<v>.md`.
6. `promo.py render <project> --product <id> --preview` → check `review/*.jpg`.
7. `promo.py render <project>` → deliver `output/<id>/<v>/*.mp4`, `covers/`, `post.md`.

Rules: script before render; only true claims from product.json/brand.json;
hook in the first second on the drop; shots in beats; headlines ≤ 6 words with
one *emphasis*; no emoji on screen; licensed music only; 9–30 s; end card ≥ 2.5 s.

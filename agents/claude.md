# Claude Code

Claude Code discovers skills in `~/.claude/skills/<name>/SKILL.md` (personal)
or `<project>/.claude/skills/<name>/SKILL.md` (project).

```bash
./install.sh                 # personal (+ ~/.agents/skills)
./install.sh --project .     # also project-level
```

Start a new session and ask "what skills are available?":
`brand-promo-video-skill` should be listed. It triggers on requests like
"make TikTok/Reels promo videos for my brand from these photos and this song".

Tips:
- Claude can view images: it must open the contact sheets in
  `output/<id>/analysis/` and the review sheets before and after rendering.
- Run full renders with `run_in_background` for many products; iterate
  with `--preview`.

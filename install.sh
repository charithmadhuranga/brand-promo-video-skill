#!/usr/bin/env bash
# Install brand-promo-video-skill into agent skill directories.
#
#   ./install.sh                # symlink into ~/.agents/skills + ~/.claude/skills
#   ./install.sh --copy         # copy instead of symlink
#   ./install.sh --cursor       # additionally write the Cursor rule
#   ./install.sh --project DIR  # also install into DIR/.claude/skills + DIR/.opencode/skill
#   ./install.sh --venv         # also create .venv with numpy + Pillow (uses uv if present)
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="brand-promo-video-skill"
MODE="symlink"; CURSOR=0; PROJECT=""; VENV=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --copy)    MODE="copy" ;;
    --cursor)  CURSOR=1 ;;
    --project) PROJECT="$2"; shift ;;
    --venv)    VENV=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 1 ;;
  esac
  shift
done

place() {
  local dir="$1"; mkdir -p "$dir"
  local target="$dir/$NAME"
  [[ -e "$target" || -L "$target" ]] && rm -rf "$target"
  if [[ "$MODE" == "copy" ]]; then
    cp -r "$SRC" "$target"; rm -rf "$target/.venv" "$target/.git"
    find "$target" -name __pycache__ -type d -prune -exec rm -rf {} +
    echo "copied  -> $target"
  else
    ln -s "$SRC" "$target"; echo "linked  -> $target"
  fi
}

place "$HOME/.agents/skills"
place "$HOME/.claude/skills"
if [[ -n "$PROJECT" ]]; then
  place "$PROJECT/.opencode/skill"
  place "$PROJECT/.claude/skills"
fi
if [[ "$CURSOR" == "1" ]]; then
  mkdir -p "$HOME/.cursor/rules"
  cp "$SRC/agents/cursor.mdc" "$HOME/.cursor/rules/brand-promo-video.mdc"
  echo "cursor  -> $HOME/.cursor/rules/brand-promo-video.mdc"
fi
if [[ "$VENV" == "1" ]]; then
  if command -v uv >/dev/null; then
    uv venv "$SRC/.venv" && uv pip install --python "$SRC/.venv/bin/python" -r "$SRC/requirements.txt"
  else
    python3 -m venv "$SRC/.venv" && "$SRC/.venv/bin/pip" install -r "$SRC/requirements.txt"
  fi
fi
command -v ffmpeg >/dev/null || echo "warning: ffmpeg not found on PATH (required)"
echo
echo "done. Verify: ls $HOME/.claude/skills/$NAME/SKILL.md"

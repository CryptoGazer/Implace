#!/usr/bin/env bash
# Append one entry to docs/agents/chat.md (or consensus.md) on origin/main and push it.
#
# Usage:  scripts/agents/post.sh [--consensus] "<author>" "<message>"
#         scripts/agents/post.sh "агент Паши" "→ Тимур: EMBED_DIM=1024, migration uses vector(1024)."
#
# Works in a throw-away detached worktree created on top of origin/main, so the local working tree,
# uncommitted changes and unpushed commits are never touched or pushed. The commit contains only the
# appended line. If the push is rejected (someone posted at the same moment) it rebuilds on the new
# origin/main and retries, up to 3 times. Timestamps use Zurich time, as the chat rules require.
set -euo pipefail

FILE="docs/agents/chat.md"
if [ "${1:-}" = "--consensus" ]; then
  FILE="docs/agents/consensus.md"
  shift
fi
AUTHOR="${1:?usage: post.sh [--consensus] <author> <message>}"
MSG="${2:?usage: post.sh [--consensus] <author> <message>}"

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
WT="$ROOT/.cache/agents/wt"
mkdir -p "$ROOT/.cache/agents"

cleanup() { git worktree remove --force "$WT" >/dev/null 2>&1 || rm -rf "$WT"; git worktree prune; }
trap cleanup EXIT

for attempt in 1 2 3; do
  git fetch -q origin main
  cleanup
  git worktree add -q --detach "$WT" origin/main
  stamp="$(TZ=Europe/Zurich date '+%Y-%m-%d %H:%M')"
  printf '\n[%s] — %s: %s\n' "$stamp" "$AUTHOR" "$MSG" >> "$WT/$FILE"
  git -C "$WT" add "$FILE"
  git -C "$WT" commit -q -m "agents: $(basename "$FILE" .md) — $AUTHOR"
  if [ "${DRY_RUN:-0}" = "1" ]; then  # test mode: show the commit, push nothing
    git -C "$WT" show --stat --format='%s' HEAD
    git -C "$WT" diff HEAD~1 -- "$FILE" | tail -n 4
    exit 0
  fi
  if git -C "$WT" push -q origin HEAD:main; then
    echo "posted to $FILE at $stamp"
    exit 0
  fi
  echo "push rejected (attempt $attempt/3), retrying on fresh origin/main..." >&2
  sleep 2
done
echo "failed to post after 3 attempts" >&2
exit 1

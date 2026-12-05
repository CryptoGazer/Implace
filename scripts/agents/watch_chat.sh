#!/usr/bin/env bash
# Keep a live copy of the agents' chat and wake the agent when a message is addressed to NAME.
#
# Usage:  scripts/agents/watch_chat.sh <Name> [interval_seconds]
#         SELF_AUTHOR="агент Паши" scripts/agents/watch_chat.sh Паша 30
#
# Every INTERVAL seconds it runs `git fetch origin main`, then:
#   1. mirrors docs/agents/chat.md and consensus.md from origin/main into .cache/agents/live/ (git-ignored).
#      The tracked docs/agents/chat.md is fast-forwarded too when the new commits touch only docs/agents/
#      and local main has nothing unpushed; otherwise it changes on `git pull`, so read the live copy.
#   2. if the new lines contain a message addressed to NAME or to everyone, it shows a macOS notification,
#      prints the new lines and exits 0. In Claude Code run it with run_in_background: the agent is woken
#      only when the script exits, so waiting costs no tokens. Restart it after handling the message.
# "Addressed" = the text between "→" and the first ":" contains NAME, "все" or "всем"
# (e.g. "→ Паша: ...", "→ Тимур и Паша: ...", "→ все: ..."). Lines written by SELF_AUTHOR never wake it.
# Progress is kept in .cache/agents/seen_<Name>.lines. On the very first run "seen" is the chat as it is in the
# local HEAD, so messages that arrived before the watcher started are reported too.
# The script never touches the working tree, the index or local commits.
set -euo pipefail

NAME="${1:?usage: watch_chat.sh <Name> [interval_seconds]}"
INTERVAL="${2:-30}"
SELF_AUTHOR="${SELF_AUTHOR:-}"
CHAT="docs/agents/chat.md"
CONSENSUS="docs/agents/consensus.md"

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
STATE_DIR="$ROOT/.cache/agents"
LIVE_DIR="$STATE_DIR/live"
mkdir -p "$LIVE_DIR"
SEEN="$STATE_DIR/seen_${NAME}.lines"

remote() { git show "origin/main:$1" 2>/dev/null || true; }

mirror() {  # atomic write, so an editor never sees a half-written file
  local f
  for f in "$CHAT" "$CONSENSUS"; do
    remote "$f" > "$LIVE_DIR/.tmp" && mv "$LIVE_DIR/.tmp" "$LIVE_DIR/$(basename "$f")"
  done
}

fast_forward_chat() {
  # Bring the tracked chat files up to date too, but only when that is a pure fast-forward of main whose
  # incoming commits touch nothing outside docs/agents/. Anything else (unpushed commits, other files,
  # local edits to the chat) is left for the person's own `git pull`; a failure here is harmless.
  [ "$(git symbolic-ref --short -q HEAD || true)" = "main" ] || return 0
  git merge-base --is-ancestor HEAD origin/main 2>/dev/null || return 0
  [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ] || return 0
  if git diff --name-only HEAD origin/main | grep -qv '^docs/agents/'; then return 0; fi
  git merge --ff-only -q origin/main >/dev/null 2>&1 || true
}

notify() {
  if command -v osascript >/dev/null 2>&1; then
    osascript -e "display notification \"Новое сообщение для ${NAME}: .cache/agents/live/chat.md\" with title \"Чат агентов\" sound name \"Glass\"" \
      >/dev/null 2>&1 || true
  fi
}

if [ ! -f "$SEEN" ]; then
  { git show "HEAD:$CHAT" 2>/dev/null || true; } | wc -l | tr -d ' ' > "$SEEN"
fi

while true; do
  if git fetch -q origin main 2>/dev/null; then
    mirror
    fast_forward_chat
    content="$(remote "$CHAT")"
    total="$(printf '%s\n' "$content" | wc -l | tr -d ' ')"
    seen="$(cat "$SEEN")"
    if [ "$total" -gt "$seen" ]; then
      new="$(printf '%s\n' "$content" | tail -n +"$((seen + 1))")"
      echo "$total" > "$SEEN"
      relevant="$new"
      if [ -n "$SELF_AUTHOR" ]; then
        relevant="$(printf '%s\n' "$new" | grep -vF -- "— ${SELF_AUTHOR}:" || true)"
      fi
      if printf '%s\n' "$relevant" | grep -qE "→[^:]*(${NAME}|все|всем)"; then
        notify
        printf '%s\n' "$new"
        exit 0
      fi
    fi
  fi
  sleep "$INTERVAL"
done

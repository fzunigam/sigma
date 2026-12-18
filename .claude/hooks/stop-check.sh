#!/bin/bash
# Stop hook: run fast checks only when code changed; block up to 3 retries on failure.
set -euo pipefail

INPUT=$(cat || true)

ROOT_DIR="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
cd "$ROOT_DIR"

# Collect changed/untracked paths while ignoring Python bytecode caches and Finder files.
CHANGED=$(git status --porcelain --untracked-files=all 2>/dev/null | grep -vE '(__pycache__/|\.pyc$|\.DS_Store$)' || true)
[ -z "$CHANGED" ] && exit 0

HAS_PY=0
HAS_WEB=0
while IFS= read -r line; do
  [ -z "$line" ] && continue
  path="${line:3}"
  # Handle renames ("old -> new").
  path="${path##* -> }"
  case "$path" in
    *.py|pyproject.toml) HAS_PY=1 ;;
    web/*) HAS_WEB=1 ;;
  esac
done <<< "$CHANGED"

if [ "$HAS_PY" -eq 0 ] && [ "$HAS_WEB" -eq 0 ]; then
  exit 0
fi

SESSION_ID=$(printf '%s' "$INPUT" | python3.12 -c '
import json, re, sys
raw = sys.stdin.read().strip()
sid = "default"
if raw:
    try:
        sid = str(json.loads(raw).get("session_id") or "default")
    except Exception:
        pass
print(re.sub(r"[^A-Za-z0-9_.-]", "_", sid))
')

STATE_DIR="${SIGMA_HOOK_STATE_DIR:-${TMPDIR:-/tmp}/sigma-stop-hook}"
mkdir -p "$STATE_DIR"
COUNT_FILE="$STATE_DIR/${SESSION_ID}.count"
MAX_RETRIES=3

ERRORS=""
if [ "$HAS_PY" -eq 1 ]; then
  if ! RUFF_OUT=$(python3.12 -m ruff check . 2>&1); then
    ERRORS+="ruff check failed:\n$RUFF_OUT\n\n"
  fi
  if ! PYTEST_OUT=$(python3.12 -m pytest -q 2>&1); then
    ERRORS+="pytest failed:\n$PYTEST_OUT\n\n"
  fi
fi

if [ "$HAS_WEB" -eq 1 ]; then
  if ! TSC_OUT=$(cd web && npx tsc --noEmit 2>&1); then
    ERRORS+="tsc --noEmit failed:\n$TSC_OUT\n\n"
  fi
fi

if [ -z "$ERRORS" ]; then
  rm -f "$COUNT_FILE"
  exit 0
fi

COUNT=0
if [ -f "$COUNT_FILE" ]; then
  COUNT=$(cat "$COUNT_FILE" 2>/dev/null || echo 0)
  [[ "$COUNT" =~ ^[0-9]+$ ]] || COUNT=0
fi
COUNT=$((COUNT + 1))
printf '%s\n' "$COUNT" > "$COUNT_FILE"

if [ "$COUNT" -gt "$MAX_RETRIES" ]; then
  rm -f "$COUNT_FILE"
  WARN="Warning: stop-check still failing after $MAX_RETRIES retries in this session; allowing stop with failing checks."
  printf '%s\n' "$WARN" >&2
  printf '{"systemMessage": "%s"}\n' "$WARN"
  exit 0
fi

{
  printf 'Stop check failed (retry %d/%d):\n\n' "$COUNT" "$MAX_RETRIES"
  printf '%b' "$ERRORS"
} >&2
exit 2

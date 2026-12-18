#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON="${PYTHON:-python3.12}"
FAILED=()

run_step() {
  local label="$1"
  shift
  echo "==> $label"
  if ! "$@"; then
    FAILED+=("$label")
  fi
}

run_step "ruff check" "$PYTHON" -m ruff check .
run_step "pytest" "$PYTHON" -m pytest -q
run_step "tsc --noEmit" bash -c "cd '$ROOT_DIR/web' && npx tsc --noEmit"
run_step "web build" bash -c "cd '$ROOT_DIR/web' && npm run build"

if [ "${#FAILED[@]}" -gt 0 ]; then
  echo ""
  echo "Failed checks: ${FAILED[*]}" >&2
  exit 1
fi

echo ""
echo "All checks passed."

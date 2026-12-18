---
name: verify
description: Verify Sigma changes from a fresh clone using isolated synthetic data, API checks, a failing case, and a UI screenshot.
---

# Verify Sigma

Verify changes end-to-end without ever touching the user's real `.db` or `settings.json`.

## Rules

- **Never** read, copy, or point `SIGMA_SETTINGS_DIR` at the user's real settings directory or real `.db` files.
- Use **synthetic data only** (demo account names, whole-peso integers, no real statements or PII).
- Exercise the specific endpoints/views touched by the change, **plus** at least one expected **failing case**.
- Show the command output and inspect the rendered screenshot before reporting success.

## 1. Fresh-clone install & static/test suite

```bash
make install
make check
```

(`make check` runs `ruff check .`, `tsc --noEmit`, `pytest -q`, and `npm run build` in `web/`.)

## 2. Isolated synthetic API + failing case + UI screenshot

Run the full isolated verification block from the repository root:

```bash
set -euo pipefail

TMP_DIR=$(mktemp -d)
API_PID=""
cleanup() {
  if [ -n "$API_PID" ]; then
    kill "$API_PID" 2>/dev/null || true
    wait "$API_PID" 2>/dev/null || true
  fi
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

export SIGMA_SETTINGS_DIR="$TMP_DIR/settings"
PORT=$(python3.12 -c "from sigma.main import free_port; print(free_port())")
BASE_URL="http://127.0.0.1:$PORT"

python3.12 -m uvicorn sigma.api:app --host 127.0.0.1 --port "$PORT" --log-level warning &
API_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "$BASE_URL/api/database" >/dev/null 2>&1; then
    break
  fi
  sleep 0.2
done

# 1. Create an isolated synthetic database
curl -fsS -X POST "$BASE_URL/api/database/create" \
  -H "Content-Type: application/json" \
  -d "{\"path\":\"$TMP_DIR/synthetic.db\"}" | python3.12 -m json.tool

# 2. Seed synthetic accounts and a movement (exercise happy path)
curl -fsS -X POST "$BASE_URL/api/accounts" \
  -H "Content-Type: application/json" \
  -d '{"id":"efectivo","name":"Efectivo Demo","kind":"debit","balance":100000}' >/dev/null

curl -fsS -X POST "$BASE_URL/api/movements" \
  -H "Content-Type: application/json" \
  -d '{"kind":"expense","amount":25000,"description":"Compra sintetica","account_id":"efectivo"}' \
  | python3.12 -m json.tool

SUMMARY=$(curl -fsS "$BASE_URL/api/summary")
echo "$SUMMARY" | python3.12 -c '
import json, sys
data = json.load(sys.stdin)
assert data["totals"]["available"] == 75000, data["totals"]
print("OK summary available =", data["totals"]["available"])
'

# 3. Failing case: spending more than available balance must return HTTP 400
FAIL_BODY="$TMP_DIR/fail.json"
FAIL_CODE=$(curl -sS -o "$FAIL_BODY" -w "%{http_code}" -X POST "$BASE_URL/api/movements" \
  -H "Content-Type: application/json" \
  -d '{"kind":"expense","amount":999999,"description":"Exceso sintetico","account_id":"efectivo"}')
echo "Failing case HTTP $FAIL_CODE: $(cat "$FAIL_BODY")"
[ "$FAIL_CODE" = "400" ]

# 4. Render compiled web UI and capture screenshot (macOS Google Chrome)
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
if [ -x "$CHROME" ]; then
  "$CHROME" --headless=new --disable-gpu --no-first-run \
    --window-size=1280,820 --virtual-time-budget=3000 \
    --screenshot="$TMP_DIR/verify.png" "$BASE_URL/" >/dev/null 2>&1
  ls -lh "$TMP_DIR/verify.png"
fi
```

## 3. Exercise the specific change

Before finishing verification for a task:
- Run targeted API requests or UI flows exercising the exact behavior you changed (happy path + an error/validation case).
- If the UI changed, open `$TMP_DIR/verify.png` (or copy it to your session scratch directory before `cleanup` runs) and inspect it visually in both dark and light themes (`PUT /api/theme` with `{"theme":"light"}` / `{"theme":"dark"}`).

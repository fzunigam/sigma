---
name: verify
description: Verify a Sigma behavior or UI change end to end with isolated synthetic data, API checks, a failing case, and a UI screenshot. Not needed for docs or comment-only changes.
---

# Verify Sigma

Verify changes end-to-end without ever touching the user's real `.db` or `settings.json`.

## Rules

- **Never** read, copy, or point `SIGMA_SETTINGS_DIR` at the user's real settings directory or real `.db` files.
- Use **synthetic data only** (demo account names, whole-peso integers, no real statements or PII).
- Exercise the specific endpoints/views touched by the change, **plus** at least one expected **failing case**.
- Report what you ran and its result, and inspect the rendered screenshot if the UI changed.

## How much to verify

| Change | Run |
|---|---|
| Docs, comments | Nothing here; read the diff |
| Logic in `sigma/db/`, `sigma/routers/` or `services/` | Sections 1 and 3, using the section 2 setup |
| UI | All sections, both themes |
| Schema, balances, imports, backups, release | All sections, plus whatever else the risk calls for |

One pass is enough. Repeat a step only if the code changed after it.

## 1. Static checks and test suite

```bash
make install   # only in a fresh clone, or if dependencies changed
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

# 4. Render compiled web UI and capture screenshot. It is saved outside TMP_DIR, which cleanup deletes.
# Set CHROME to your Chrome or Chromium binary when not on macOS.
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
SHOT="${SHOT:-${TMPDIR:-/tmp}/sigma-verify.png}"
if [ -x "$CHROME" ]; then
  "$CHROME" --headless=new --disable-gpu --no-first-run \
    --window-size=1280,820 --virtual-time-budget=3000 \
    --screenshot="$SHOT" "$BASE_URL/" >/dev/null 2>&1
  ls -lh "$SHOT"
else
  echo "Screenshot skipped: no Chrome at $CHROME (report it as not checked)"
fi
```

## 3. Exercise the specific change

Before finishing verification for a task:
- Run targeted API requests or UI flows exercising the exact behavior you changed (happy path + an error/validation case).
- If the UI changed, open the `$SHOT` image and inspect it visually in both dark and light themes (`PUT /api/theme` with `{"theme":"light"}` / `{"theme":"dark"}`).

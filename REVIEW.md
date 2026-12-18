# Code Review Guide

Focus on the two highest-severity failures first. Be concise; flag at most 5 nits.

## Worst Failures (Block Merge)

1. **Losing or corrupting financial data**
   - **Balances and sign conventions:** Account balances are stored denormalized (`accounts.balance`, where credit card debt is positive). Any write, edit, undo, transfer, or reconciliation adjustment must apply exact deltas inside a single `transaction(db_path)` (`src/sigma/db/connection.py:62-75`, `src/sigma/db/movements.py:38-47,129-151,246-265`, `src/sigma/db/transfers.py:95-102,158-177`).
   - **Synced-folder safety:** Never call `sqlite3.connect` outside `src/sigma/db/connection.py`. Keep `journal_mode = DELETE`, `synchronous = FULL`, and `foreign_keys = ON` (`src/sigma/db/connection.py:43-48`), and keep `PRAGMA foreign_keys = OFF` strictly scoped inside an atomic transaction (`src/sigma/db/accounts.py:150-176`, `src/sigma/db/schema.py:406-430`).
   - **Backups and schema upgrades:** Never overwrite a non-empty `.db` (`src/sigma/db/schema.py:174-182`), always take a SQLite API backup before upgrades or restores (`src/sigma/db/connection.py:94-126`, `src/sigma/database.py:53-57,165-178`), reject newer `SCHEMA_VERSION` files (`src/sigma/db/schema.py:459-470`), and add forward steps in `UPGRADES` rather than reverting shipped migrations.
   - **Imports and batch undo:** Statement commits (`src/sigma/services/importer/service.py:334-484`) and batch undo (`src/sigma/db/imports.py:38-86`) must stay atomic and reverse every balance change without breaking `import_hash` / `secondary_import_hash` deduplication (`src/sigma/db/schema.py:135-140`).

2. **Leaking personal data to this public repository**
   - Verify no real `.db`, backups, bank statements (`.xlsx`/`.pdf`/`.csv`/`.ofx`/`.qfx`), balances, account/card numbers, RUTs, emails, real names, or local user paths appear in code, docs, `MEMORY.md`, commit messages, or `tests/fixtures/` (note `.gitignore:34` un-ignores `tests/fixtures/**`). Tests and verification must use synthetic data and `SIGMA_SETTINGS_DIR` (`src/sigma/settings.py:31-34`).

## Skip (Covered by CI)

Do not spend review comments on items enforced by `.github/workflows/ci.yml:22-35`:
- Python lint/style (`ruff check .`)
- TypeScript type-checking (`tsc --noEmit`)
- Web production bundling (`npm run build`)
- Existing `pytest` suite passes

## Nits (Max 5)

1. User-facing text and `sigma.db.errors` messages must be actionable Spanish (`src/sigma/api.py:45-50`); code, identifiers, and comments must be English.
2. Render monetary amounts only with `<Money>` (`web/src/components/Money.tsx`), reserve green/red strictly for money sign, and use only palette tokens from `web/src/styles.css`.
3. Draw the brand mark only with `<Logo>` (`web/src/components/Logo.tsx`), never literal `Σ` or inline images.
4. Keep server state in React Query (`web/src/lib/queries.ts`) rather than copying it to local state.
5. Note user-visible changes under `[Unreleased]` in `CHANGELOG.md` (skip internal refactors).

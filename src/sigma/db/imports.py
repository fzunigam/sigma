"""Import batches history, atomic batch undo and saved CSV column mappings."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sigma.db.accounts import apply_balance_change
from sigma.db.connection import connect, now, transaction
from sigma.db.errors import NotFound
from sigma.db.movements import balance_delta
from sigma.db.transfers import _transfer_deltas

_BATCH_SELECT = """
    SELECT b.*, a.name AS account_name
    FROM import_batches b
    LEFT JOIN accounts a ON a.id = b.account_id
"""


def list_batches(db_path: Path, *, limit: int = 30) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute(
            f"{_BATCH_SELECT} ORDER BY b.created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_batch(db_path: Path, batch_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        row = conn.execute(f"{_BATCH_SELECT} WHERE b.id = ?", (batch_id,)).fetchone()
    if row is None:
        raise NotFound("El lote de importación no existe.")
    return dict(row)


def undo_batch(db_path: Path, batch_id: str) -> dict[str, int]:
    """Undo a complete import batch: soft-delete all its records and reverse balance changes."""
    get_batch(db_path, batch_id)
    stamp = now()
    removed_movements = 0
    removed_transfers = 0

    with transaction(db_path) as conn:
        movs = conn.execute(
            "SELECT m.id, m.kind, m.amount, m.account_id, a.kind AS account_kind"
            " FROM movements m JOIN accounts a ON a.id = m.account_id"
            " WHERE m.import_batch_id = ? AND m.deleted_at IS NULL",
            (batch_id,),
        ).fetchall()
        for m in movs:
            delta = balance_delta(m["kind"], m["account_kind"], m["amount"])
            apply_balance_change(conn, m["account_id"], -delta)
            removed_movements += 1

        conn.execute(
            "UPDATE movements SET deleted_at = COALESCE(deleted_at, ?), import_batch_id = NULL"
            " WHERE import_batch_id = ?",
            (stamp, batch_id),
        )

        trfs = conn.execute(
            "SELECT t.id, t.from_account, t.to_account, t.amount, d.kind AS to_kind"
            " FROM transfers t JOIN accounts d ON d.id = t.to_account"
            " WHERE t.import_batch_id = ? AND t.deleted_at IS NULL",
            (batch_id,),
        ).fetchall()
        for t in trfs:
            from_delta, to_delta = _transfer_deltas(t["to_kind"], t["amount"])
            apply_balance_change(conn, t["from_account"], -from_delta)
            apply_balance_change(conn, t["to_account"], -to_delta)
            removed_transfers += 1

        conn.execute(
            "UPDATE transfers SET deleted_at = COALESCE(deleted_at, ?), import_batch_id = NULL"
            " WHERE import_batch_id = ?",
            (stamp, batch_id),
        )

        conn.execute("DELETE FROM import_batches WHERE id = ?", (batch_id,))

    return {
        "removed_movements": removed_movements,
        "removed_transfers": removed_transfers,
    }


def load_csv_mapping(db_path: Path, account_id: str | None) -> dict[str, Any] | None:
    keys = [f"csv_mapping:{account_id}", "csv_mapping:default"] if account_id else [
        "csv_mapping:default"
    ]
    with connect(db_path) as conn:
        for key in keys:
            row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
            if row:
                try:
                    return json.loads(row["value"])
                except json.JSONDecodeError:
                    continue
    return None


def save_csv_mapping(db_path: Path, account_id: str | None, mapping: dict[str, Any]) -> None:
    payload = json.dumps(mapping, separators=(",", ":"))
    keys = [f"csv_mapping:{account_id}", "csv_mapping:default"] if account_id else [
        "csv_mapping:default"
    ]
    with transaction(db_path) as conn:
        for key in keys:
            conn.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, payload),
            )

"""Claims: movements set aside to ask someone else for the money back.

The person marks movements (``to_claim``) as they happen — a work lunch, a taxi,
an advance already received — and later closes everything marked into a claim:
a snapshot with its total that remembers which movements it took.

This is independent of reviewing and of reconciliation. A mark never changes a
balance, a review status or a report; it only answers "what do they owe me?".
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sigma.db.activity import list_activity
from sigma.db.connection import connect, now, today, transaction
from sigma.db.errors import NotFound, ValidationError
from sigma.db.schema import new_id

MAX_NAME = 80


def count_to_claim(db_path: Path) -> int:
    with connect(db_path) as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM movements WHERE deleted_at IS NULL AND to_claim = 1"
        ).fetchone()[0]


def create_claim(db_path: Path, name: str = "", date: str | None = None) -> dict[str, Any]:
    """Close every marked movement into a new claim.

    ``total`` is what to ask for: spending minus income, because a marked income
    is money already received towards it. It goes negative when the advance was
    larger than the spending.
    """
    claim_id = new_id()
    with transaction(db_path) as conn:
        # Take the write lock first, so the total and the rows it covers match.
        conn.execute(
            "INSERT INTO claims (id, name, total, movement_count, date, created_at)"
            " VALUES (?, ?, 0, 0, ?, ?)",
            (claim_id, " ".join(name.split())[:MAX_NAME], date or today(), now()),
        )
        taken = conn.execute(
            "UPDATE movements SET to_claim = 0, claim_id = ?"
            " WHERE deleted_at IS NULL AND to_claim = 1",
            (claim_id,),
        ).rowcount
        if taken == 0:
            raise ValidationError(
                "No hay movimientos por rendir. Marca al menos uno en Movimientos."
            )
        conn.execute(
            "UPDATE claims SET movement_count = ?, total ="
            " (SELECT SUM(CASE WHEN kind = 'expense' THEN amount ELSE -amount END)"
            "  FROM movements WHERE claim_id = ?)"
            " WHERE id = ?",
            (taken, claim_id, claim_id),
        )
    return get_claim(db_path, claim_id)


def list_claims(db_path: Path) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM claims WHERE deleted_at IS NULL ORDER BY date DESC, created_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def get_claim(db_path: Path, claim_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM claims WHERE id = ? AND deleted_at IS NULL", (claim_id,)
        ).fetchone()
    if row is None:
        raise NotFound("La rendición no existe.")
    return dict(row)


def claim_movements(db_path: Path, claim_id: str) -> list[dict[str, Any]]:
    get_claim(db_path, claim_id)
    return list_activity(db_path, claim_id=claim_id)


def undo_claim(db_path: Path, claim_id: str) -> None:
    """Drop a claim and put its movements back in the "por rendir" list."""
    if get_claim(db_path, claim_id)["movement_count"] == 0:
        raise ValidationError(
            "Esta rendición solo guarda el total, sin movimientos que devolver a la lista. "
            "Deshacerla la borraría."
        )
    with transaction(db_path) as conn:
        conn.execute("UPDATE claims SET deleted_at = ? WHERE id = ?", (now(), claim_id))
        conn.execute(
            "UPDATE movements SET claim_id = NULL, to_claim = 1"
            " WHERE claim_id = ? AND deleted_at IS NULL",
            (claim_id,),
        )

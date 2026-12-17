"""The user's verdicts on recurring expenses.

Recurring expenses are *detected* from the history, so nothing about them is
stored — except what the person decided: "yes, this one is a subscription" even
when the pattern is irregular, and "no, that is not" for a false positive. A
verdict is keyed by the merchant key of the description (see
:func:`sigma.services.reports.merchant_key`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sigma.db.connection import connect, now, transaction
from sigma.db.errors import ValidationError

STATUSES = ("confirmed", "dismissed")


def list_marks(db_path: Path) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT key, status, label, created_at FROM recurring_marks ORDER BY created_at"
        ).fetchall()
    return [dict(row) for row in rows]


def set_mark(db_path: Path, key: str, status: str, label: str = "") -> dict[str, Any]:
    key = " ".join(key.split())
    if not key:
        raise ValidationError("No se pudo identificar el gasto.")
    if status not in STATUSES:
        raise ValidationError("El estado debe ser 'confirmed' o 'dismissed'.")
    with transaction(db_path) as conn:
        conn.execute(
            "INSERT INTO recurring_marks (key, status, label, created_at) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(key) DO UPDATE SET status = excluded.status, label = excluded.label",
            (key, status, label.strip()[:200], now()),
        )
    return {"key": key, "status": status, "label": label.strip()[:200]}


def clear_mark(db_path: Path, key: str) -> None:
    """Forget a verdict: the expense goes back to being judged by its pattern."""
    with transaction(db_path) as conn:
        conn.execute("DELETE FROM recurring_marks WHERE key = ?", (key,))

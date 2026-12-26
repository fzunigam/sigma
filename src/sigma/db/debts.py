"""Money other people owe the person: a reminder, and nothing more.

A debt never touches an account, a movement or a report. It lives in its own
table with no link to the rest, so writing one down, settling it or deleting it
cannot change any other number in the app.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sigma.db.connection import connect, now, today, transaction
from sigma.db.errors import NotFound, ValidationError
from sigma.db.movements import check_amount
from sigma.db.schema import new_id

MAX_PERSON = 80
MAX_NOTE = 200


def _clean_person(person: str) -> str:
    person = " ".join(person.split())
    if not person:
        raise ValidationError("Escribe quién te debe.")
    return person[:MAX_PERSON]


def _clean_note(note: str) -> str:
    return " ".join(note.split())[:MAX_NOTE]


def list_debts(db_path: Path) -> list[dict[str, Any]]:
    """Every debt, settled or not, newest first. ``paid_at`` tells them apart."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM debts WHERE deleted_at IS NULL ORDER BY date DESC, created_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def get_debt(db_path: Path, debt_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM debts WHERE id = ? AND deleted_at IS NULL", (debt_id,)
        ).fetchone()
    if row is None:
        raise NotFound("Esa deuda ya no existe.")
    return dict(row)


def create_debt(
    db_path: Path, person: str, amount: int, note: str = "", date: str | None = None
) -> dict[str, Any]:
    person = _clean_person(person)
    check_amount(amount)
    debt_id = new_id()
    with transaction(db_path) as conn:
        conn.execute(
            "INSERT INTO debts (id, person, amount, note, date, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (debt_id, person, amount, _clean_note(note), date or today(), now()),
        )
    return get_debt(db_path, debt_id)


def update_debt(
    db_path: Path,
    debt_id: str,
    *,
    person: str | None = None,
    amount: int | None = None,
    note: str | None = None,
    date: str | None = None,
) -> dict[str, Any]:
    """Change only the fields that are given."""
    debt = get_debt(db_path, debt_id)
    if person is not None:
        debt["person"] = _clean_person(person)
    if amount is not None:
        check_amount(amount)
        debt["amount"] = amount
    if note is not None:
        debt["note"] = _clean_note(note)
    if date is not None:
        debt["date"] = date
    with transaction(db_path) as conn:
        conn.execute(
            "UPDATE debts SET person = ?, amount = ?, note = ?, date = ? WHERE id = ?",
            (debt["person"], debt["amount"], debt["note"], debt["date"], debt_id),
        )
    return get_debt(db_path, debt_id)


def set_paid(db_path: Path, debt_id: str, paid: bool) -> dict[str, Any]:
    """Settle a debt today, or put it back as owed. Settling twice keeps the first date."""
    get_debt(db_path, debt_id)
    with transaction(db_path) as conn:
        conn.execute(
            "UPDATE debts SET paid_at = CASE WHEN ? THEN COALESCE(paid_at, ?) END WHERE id = ?",
            (paid, today(), debt_id),
        )
    return get_debt(db_path, debt_id)


def delete_debt(db_path: Path, debt_id: str) -> None:
    get_debt(db_path, debt_id)
    with transaction(db_path) as conn:
        conn.execute("UPDATE debts SET deleted_at = ? WHERE id = ?", (now(), debt_id))

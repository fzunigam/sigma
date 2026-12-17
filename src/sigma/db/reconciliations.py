"""Reconciliations: closing one account against what the bank says it holds.

A reconciliation is a month-end close for a single account. The person types
the balance the bank reports, Sigma compares it with the balance it calculated
for the same day, and the difference is recorded next to both. Closing seals
every movement of that account up to the cut-off date — they stop being "to
review" and carry the reconciliation's id — so a past close can always be
opened to see exactly what it covered.

If the two balances disagree the person may let Sigma book an explicit
adjustment movement ("Ajuste de conciliación") inside the same transaction, so
the books match the bank and the reason for the gap stays visible.

Reconciliations written by Sigma 1.x were global: they closed whatever was
pending in every account and recorded no balances. They keep ``account_id`` and
the three balance columns empty and are still listed, unchanged.
"""

from __future__ import annotations

from datetime import date as date_type
from pathlib import Path
from sqlite3 import Connection
from typing import Any

from sigma.db.accounts import apply_balance_change, check_can_spend, require_account
from sigma.db.activity import list_activity
from sigma.db.connection import connect, now, today, transaction
from sigma.db.errors import NotFound, ValidationError
from sigma.db.movements import balance_delta
from sigma.db.schema import new_id

ADJUSTMENT_DESCRIPTION = "Ajuste de conciliación"

_SELECT = """
SELECT r.*, a.name AS account_name, a.kind AS account_kind,
       EXISTS (
           SELECT 1 FROM movements m
           WHERE m.reconciliation_id = r.id AND m.deleted_at IS NULL
             AND m.raw_description = ?
       ) AS adjusted
FROM reconciliations r
LEFT JOIN accounts a ON a.id = r.account_id
"""


# --- Balances ----------------------------------------------------------------


def adjustment_kind(account_kind: str, difference: int) -> str:
    """The movement kind whose effect on the balance is exactly ``difference``.

    For a debit account an income raises the balance; for a card the balance is
    debt, so an *expense* raises it. A positive difference means the bank
    reports more than Sigma, so the balance has to go up.
    """
    raises = difference > 0
    if account_kind == "credit":
        return "expense" if raises else "income"
    return "income" if raises else "expense"


def balance_as_of(conn: Connection, account: dict[str, Any], day: str) -> int:
    """What Sigma's balance for ``account`` was at the end of ``day``.

    Balances are stored as of now, so the past is rebuilt by undoing every
    movement and transfer dated after ``day``. Debt on a card follows the same
    sign convention as everywhere else: a card's balance is what is owed.
    """
    account_id = account["id"]
    movement_net = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN kind = 'income' THEN amount ELSE -amount END), 0)"
        " FROM movements WHERE account_id = ? AND deleted_at IS NULL AND date > ?",
        (account_id, day),
    ).fetchone()[0]
    sent = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM transfers"
        " WHERE from_account = ? AND deleted_at IS NULL AND date > ?",
        (account_id, day),
    ).fetchone()[0]
    received = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM transfers"
        " WHERE to_account = ? AND deleted_at IS NULL AND date > ?",
        (account_id, day),
    ).fetchone()[0]

    if account["kind"] == "credit":
        change_after = -movement_net - received
    else:
        change_after = movement_net - sent + received
    return account["balance"] - change_after


def _check_cutoff(day: str | None) -> str:
    day = day or today()
    try:
        parsed = date_type.fromisoformat(day)
    except ValueError as exc:
        raise ValidationError("La fecha de corte no es válida.") from exc
    if parsed > date_type.fromisoformat(today()):
        raise ValidationError("La fecha de corte no puede ser futura.")
    return day


# --- The guided flow -----------------------------------------------------------


def reconciliation_preview(
    db_path: Path, account_id: str, day: str | None = None
) -> dict[str, Any]:
    """Everything the assistant shows before the person types a number."""
    account = require_account(db_path, account_id)
    cutoff = _check_cutoff(day)

    with connect(db_path) as conn:
        calculated = balance_as_of(conn, account, cutoff)
        last = conn.execute(
            _SELECT + " WHERE r.account_id = ? ORDER BY r.date DESC, r.created_at DESC LIMIT 1",
            (ADJUSTMENT_DESCRIPTION, account_id),
        ).fetchone()
        to_review = conn.execute(
            "SELECT"
            " (SELECT COUNT(*) FROM movements WHERE account_id = :a AND deleted_at IS NULL"
            "  AND review_status = 'to_review' AND date <= :d)"
            " + (SELECT COUNT(*) FROM transfers WHERE (from_account = :a OR to_account = :a)"
            "  AND deleted_at IS NULL AND review_status = 'to_review' AND date <= :d)",
            {"a": account_id, "d": cutoff},
        ).fetchone()[0]
        unreconciled = conn.execute(
            "SELECT COUNT(*) FROM movements WHERE account_id = ? AND deleted_at IS NULL"
            " AND reconciliation_id IS NULL AND date <= ?",
            (account_id, cutoff),
        ).fetchone()[0]
        statement = conn.execute(
            "SELECT b.statement_balance AS balance, b.statement_end_date AS date,"
            " b.filename AS filename,"
            " EXISTS (SELECT 1 FROM reconciliations r WHERE r.account_id = b.account_id"
            "         AND b.statement_end_date IS NOT NULL"
            "         AND r.date >= b.statement_end_date) AS used"
            " FROM import_batches b"
            " WHERE b.account_id = ? AND b.statement_balance IS NOT NULL"
            " ORDER BY b.statement_end_date IS NULL, b.statement_end_date DESC,"
            " b.created_at DESC LIMIT 1",
            (account_id,),
        ).fetchone()

    return {
        "account": account,
        "date": cutoff,
        "calculated_balance": calculated,
        "last_reconciliation": _as_dict(last) if last else None,
        "to_review_count": to_review,
        "unreconciled_count": unreconciled,
        "statement": {**dict(statement), "used": bool(statement["used"])} if statement else None,
    }


def run_reconciliation(
    db_path: Path,
    account_id: str,
    statement_balance: int,
    day: str | None = None,
    *,
    adjust: bool = False,
    notes: str = "",
) -> dict[str, Any]:
    """Close ``account_id`` at ``day`` against the balance the bank reports.

    ``statement_balance`` is what the bank says the account holds; for a card,
    what it says is owed (the used credit line), matching how Sigma keeps it.
    With ``adjust`` a difference is booked as an adjustment movement dated at
    the cut-off, so afterwards the books match the statement.
    """
    account = require_account(db_path, account_id)
    cutoff = _check_cutoff(day)
    if statement_balance < 0:
        raise ValidationError("El saldo del banco no puede ser negativo.")

    reconciliation_id = new_id()
    with transaction(db_path) as conn:
        calculated = balance_as_of(conn, account, cutoff)
        difference = statement_balance - calculated

        if adjust and difference != 0:
            _book_adjustment(conn, account, difference, cutoff)

        closing = conn.execute(
            "SELECT COUNT(*) AS count,"
            " COALESCE(SUM(CASE WHEN kind = 'income' THEN amount ELSE -amount END), 0) AS net"
            " FROM movements WHERE account_id = ? AND deleted_at IS NULL"
            " AND reconciliation_id IS NULL AND date <= ?",
            (account_id, cutoff),
        ).fetchone()
        conn.execute(
            "INSERT INTO reconciliations"
            " (id, net_amount, movement_count, date, created_at, account_id,"
            "  statement_balance, calculated_balance, difference, notes)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                reconciliation_id,
                closing["net"],
                closing["count"],
                cutoff,
                now(),
                account_id,
                statement_balance,
                calculated,
                difference,
                notes.strip()[:1000],
            ),
        )
        conn.execute(
            "UPDATE movements SET pending = 0, review_status = 'confirmed',"
            " reconciliation_id = ?"
            " WHERE account_id = ? AND deleted_at IS NULL"
            " AND reconciliation_id IS NULL AND date <= ?",
            (reconciliation_id, account_id, cutoff),
        )
        # Transfers carry no reconciliation id, but closing the account is a
        # statement that what touched it is right.
        conn.execute(
            "UPDATE transfers SET review_status = 'confirmed'"
            " WHERE (from_account = ? OR to_account = ?) AND deleted_at IS NULL"
            " AND review_status = 'to_review' AND date <= ?",
            (account_id, account_id, cutoff),
        )

    return get_reconciliation(db_path, reconciliation_id)


def _book_adjustment(
    conn: Connection, account: dict[str, Any], difference: int, day: str
) -> None:
    """Insert the explicit movement that absorbs ``difference``, inside the close."""
    kind = adjustment_kind(account["kind"], difference)
    amount = abs(difference)
    current = conn.execute(
        "SELECT balance FROM accounts WHERE id = ?", (account["id"],)
    ).fetchone()["balance"]
    live = {**account, "balance": current}

    if kind == "expense":
        check_can_spend(live, amount)
    elif account["kind"] == "credit" and current < amount:
        raise ValidationError(
            f"El ajuste dejaría a '{account['name']}' con saldo a favor. "
            f"Deuda actual: {current}, ajuste: {amount}. Revisa el saldo que escribiste."
        )

    stamp = now()
    conn.execute(
        "INSERT INTO movements"
        " (id, kind, amount, description, raw_description, account_id, date, pending,"
        "  review_status, notes, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, 0, 'confirmed', ?, ?)",
        (
            new_id(),
            kind,
            amount,
            ADJUSTMENT_DESCRIPTION,
            ADJUSTMENT_DESCRIPTION,
            account["id"],
            day,
            "Diferencia entre el saldo del banco y el calculado por Sigma.",
            stamp,
        ),
    )
    apply_balance_change(conn, account["id"], balance_delta(kind, account["kind"], amount))


# --- History -------------------------------------------------------------------


def list_reconciliations(
    db_path: Path, limit: int | None = None, account_id: str | None = None
) -> list[dict[str, Any]]:
    sql = _SELECT
    params: list[Any] = [ADJUSTMENT_DESCRIPTION]
    if account_id:
        sql += " WHERE r.account_id = ?"
        params.append(account_id)
    sql += " ORDER BY r.date DESC, r.created_at DESC"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    with connect(db_path) as conn:
        return [_as_dict(row) for row in conn.execute(sql, params).fetchall()]


def get_reconciliation(db_path: Path, reconciliation_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        row = conn.execute(
            _SELECT + " WHERE r.id = ?", (ADJUSTMENT_DESCRIPTION, reconciliation_id)
        ).fetchone()
    if row is None:
        raise NotFound("La conciliación no existe.")
    return _as_dict(row)


def reconciliation_movements(db_path: Path, reconciliation_id: str) -> list[dict[str, Any]]:
    """The movements a reconciliation closed, as rows of the activity timeline."""
    get_reconciliation(db_path, reconciliation_id)
    return list_activity(db_path, reconciliation_id=reconciliation_id)


def last_reconciled(db_path: Path) -> dict[str, str]:
    """The day each account was last closed, for the accounts that ever were."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT account_id, MAX(date) AS date FROM reconciliations"
            " WHERE account_id IS NOT NULL GROUP BY account_id"
        ).fetchall()
    return {row["account_id"]: row["date"] for row in rows}


def _as_dict(row) -> dict[str, Any]:
    item = dict(row)
    item["adjusted"] = bool(item["adjusted"])
    return item

"""Movements — expenses and income — and the timeline that lists them.

Writing a movement updates its account's balance, editing one rebuilds that
change from scratch, and deleting one reverses exactly what it did. Amounts
are whole Chilean pesos.

The merged timeline the interface reads lives in :mod:`sigma.db.activity`; it is
re-exported here because that is where callers have always looked for it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sigma.db.accounts import apply_balance_change, check_can_spend, require_account
from sigma.db.activity import (  # noqa: F401  (re-exported)
    TRANSFER_LABEL,
    activity_counts,
    list_activity,
    month_summary,
)
from sigma.db.categories import require_category
from sigma.db.connection import connect, now, today, transaction
from sigma.db.errors import NotFound, ValidationError
from sigma.db.schema import new_id

MAX_DESCRIPTION = 200
MAX_NOTES = 1000

# Marks "this argument was not given", for fields where None is a real value
# (a movement can be taken *out* of its category).
UNSET: Any = object()

REVIEW_STATUSES = ("to_review", "confirmed")


def balance_delta(kind: str, account_kind: str, amount: int) -> int:
    """How a movement of ``kind`` changes the balance of an account.

    For credit accounts ``balance`` is debt, so the sign flips: an expense adds
    to what you owe, and income (a payment to the card) subtracts from it.
    """
    sign = -1 if kind == "expense" else 1
    if account_kind == "credit":
        sign = -sign
    return sign * amount


# --- Validation shared with sigma.db.transfers -------------------------------


def _check_kind(kind: str) -> None:
    if kind not in ("expense", "income"):
        raise ValidationError("El tipo de movimiento debe ser 'expense' o 'income'.")


def check_amount(amount: int) -> None:
    if amount <= 0:
        raise ValidationError("El monto debe ser mayor que cero.")


def clean_description(text: str, *, required: bool = True) -> str:
    text = " ".join(text.split())
    if required and not text:
        raise ValidationError("La descripción no puede estar vacía.")
    return text[:MAX_DESCRIPTION]


def clean_notes(text: str) -> str:
    return text.strip()[:MAX_NOTES]


def check_review_status(status: str) -> None:
    if status not in REVIEW_STATUSES:
        raise ValidationError("El estado de revisión debe ser 'to_review' o 'confirmed'.")


def resolve_review(
    current: str | None, review_status: str | None, pending: bool | None
) -> tuple[str, int]:
    """Settle ``review_status`` and its 1.x twin ``pending`` into one answer.

    Until reconciliation is reworked the two flags mean the same thing — a
    movement waiting to be looked at is a movement waiting to be reconciled — so
    they are kept in step. ``review_status`` wins when both are given.
    """
    if review_status is not None:
        check_review_status(review_status)
        status = review_status
    elif pending is not None:
        status = "to_review" if pending else "confirmed"
    else:
        status = current or "confirmed"
    return status, int(status == "to_review")


def _check_claimable(movement: Any) -> None:
    if movement["claim_id"]:
        raise ValidationError(
            f"'{movement['description']}' ya está en una rendición. "
            "Para sacarlo, deshaz esa rendición en Rendiciones."
        )


# --- Movements -------------------------------------------------------------


def create_movement(
    db_path: Path,
    kind: str,
    amount: int,
    description: str,
    account_id: str,
    date: str | None = None,
    pending: bool | None = None,
    *,
    category_id: str | None = None,
    notes: str = "",
    review_status: str | None = None,
    raw_description: str | None = None,
    to_claim: bool = False,
) -> dict[str, Any]:
    """Register a movement. ``raw_description`` is the text as it came in (a
    bank statement line); it defaults to what the person typed."""
    _check_kind(kind)
    check_amount(amount)
    description = clean_description(description)
    status, pending_flag = resolve_review(None, review_status, True if pending is None else pending)
    if category_id:
        require_category(db_path, category_id)

    account = require_account(db_path, account_id)
    if kind == "expense":
        check_can_spend(account, amount)

    movement_id = new_id()
    with transaction(db_path) as conn:
        conn.execute(
            "INSERT INTO movements"
            " (id, kind, amount, description, raw_description, account_id, date, pending,"
            "  review_status, category_id, notes, created_at, to_claim)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                movement_id,
                kind,
                amount,
                description,
                raw_description if raw_description is not None else description,
                account_id,
                date or today(),
                pending_flag,
                status,
                category_id or None,
                clean_notes(notes),
                now(),
                int(to_claim),
            ),
        )
        apply_balance_change(conn, account_id, balance_delta(kind, account["kind"], amount))

    return get_movement(db_path, movement_id)


def get_movement(db_path: Path, movement_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT m.*, a.name AS account_name, a.kind AS account_kind,"
            " c.name AS category_name, c.color AS category_color"
            " FROM movements m JOIN accounts a ON a.id = m.account_id"
            " LEFT JOIN categories c ON c.id = m.category_id"
            " WHERE m.id = ?",
            (movement_id,),
        ).fetchone()
    if row is None or row["deleted_at"]:
        raise NotFound("El movimiento no existe.")
    return dict(row)


def set_movement_review(db_path: Path, movement_id: str, review_status: str) -> dict[str, Any]:
    """Confirm a movement, or send it back to the review queue."""
    status, pending = resolve_review(None, review_status, None)
    movement = get_movement(db_path, movement_id)
    if movement["reconciliation_id"] and status == "to_review":
        raise ValidationError("Este movimiento ya fue conciliado.")
    with transaction(db_path) as conn:
        conn.execute(
            "UPDATE movements SET pending = ?, review_status = ? WHERE id = ?",
            (pending, status, movement_id),
        )
    return get_movement(db_path, movement_id)


def update_movement(
    db_path: Path,
    movement_id: str,
    kind: str | None = None,
    amount: int | None = None,
    description: str | None = None,
    account_id: str | None = None,
    date: str | None = None,
    pending: bool | None = None,
    *,
    category_id: Any = UNSET,
    notes: str | None = None,
    review_status: str | None = None,
    to_claim: bool | None = None,
) -> dict[str, Any]:
    """Correct a movement in place. Every field is optional; the rest stays put.

    The balance is rebuilt rather than patched: the effect the movement had is
    undone on the account it used to touch, and the new effect is applied to the
    account it touches now. When both are the same account the two changes land
    on the same row and net out, which is exactly right.
    """
    movement = get_movement(db_path, movement_id)

    new_kind = kind or movement["kind"]
    new_amount = movement["amount"] if amount is None else amount
    new_date = date or movement["date"]
    new_status, new_pending = resolve_review(movement["review_status"], review_status, pending)
    new_description = (
        movement["description"] if description is None else clean_description(description)
    )
    new_notes = movement["notes"] if notes is None else clean_notes(notes)
    new_category = movement["category_id"] if category_id is UNSET else (category_id or None)

    new_to_claim = movement["to_claim"] if to_claim is None else int(to_claim)

    _check_kind(new_kind)
    check_amount(new_amount)
    if new_to_claim:
        _check_claimable(movement)
    if movement["reconciliation_id"] and new_pending:
        raise ValidationError("Este movimiento ya fue conciliado.")
    # An archived category stays on the movements that have it; only a *new*
    # assignment has to be an active one.
    if new_category and new_category != movement["category_id"]:
        require_category(db_path, new_category)

    # A movement on a deleted account can still be corrected, but it cannot be
    # moved onto one.
    source = require_account(db_path, movement["account_id"], active=False)
    target = (
        source
        if account_id in (None, source["id"])
        else require_account(db_path, account_id)
    )

    old_delta = balance_delta(movement["kind"], source["kind"], movement["amount"])
    new_delta = balance_delta(new_kind, target["kind"], new_amount)

    if new_kind == "expense":
        # Check against the balance the account would have without this movement,
        # so raising an expense by a little does not need room for all of it.
        without = dict(target)
        if target["id"] == source["id"]:
            without["balance"] -= old_delta
        check_can_spend(without, new_amount)

    with transaction(db_path) as conn:
        conn.execute(
            "UPDATE movements SET kind = ?, amount = ?, description = ?, account_id = ?,"
            " date = ?, pending = ?, review_status = ?, category_id = ?, notes = ?,"
            " to_claim = ?"
            " WHERE id = ?",
            (
                new_kind,
                new_amount,
                new_description,
                target["id"],
                new_date,
                new_pending,
                new_status,
                new_category,
                new_notes,
                new_to_claim,
                movement_id,
            ),
        )
        apply_balance_change(conn, source["id"], -old_delta)
        apply_balance_change(conn, target["id"], new_delta)

    return get_movement(db_path, movement_id)


def delete_movement(db_path: Path, movement_id: str) -> None:
    """Soft-delete a movement and undo its effect on the account balance.

    A movement that was already reconciled can still be deleted — mistakes need
    fixing — but the reconciliation keeps the net amount it recorded at the
    time, because it is a snapshot of what was true then.
    """
    movement = get_movement(db_path, movement_id)
    with transaction(db_path) as conn:
        conn.execute(
            "UPDATE movements SET deleted_at = ? WHERE id = ?", (now(), movement_id)
        )
        apply_balance_change(
            conn,
            movement["account_id"],
            -balance_delta(movement["kind"], movement["account_kind"], movement["amount"]),
        )


# --- Several at once --------------------------------------------------------


def bulk_update(
    db_path: Path,
    ids: list[str],
    review_status: str | None = None,
    category_id: Any = UNSET,
    to_claim: bool | None = None,
) -> int:
    """Confirm, categorise and/or mark to claim many rows of the timeline in one step.

    ``ids`` may mix movements and transfers: a transfer takes the review status
    and ignores the category and the claim mark, which only movements have. Either everything is
    applied or nothing is, so a half-confirmed selection can never happen.
    Returns how many rows were touched.
    """
    ids = list(dict.fromkeys(ids))
    if not ids:
        raise ValidationError("Elige al menos un movimiento.")
    if review_status is None and category_id is UNSET and to_claim is None:
        raise ValidationError("No hay nada que cambiar.")
    if review_status is not None:
        check_review_status(review_status)
    if category_id is not UNSET and category_id:
        require_category(db_path, category_id)

    marks = ",".join("?" * len(ids))
    with transaction(db_path) as conn:
        movement_rows = conn.execute(
            f"SELECT id, description, reconciliation_id, claim_id FROM movements"
            f" WHERE deleted_at IS NULL AND id IN ({marks})",
            ids,
        ).fetchall()
        transfer_ids = [
            row["id"]
            for row in conn.execute(
                f"SELECT id FROM transfers WHERE deleted_at IS NULL AND id IN ({marks})", ids
            )
        ]
        found = {row["id"] for row in movement_rows} | set(transfer_ids)
        if found != set(ids):
            raise NotFound("Alguno de los movimientos elegidos ya no existe.")
        if review_status == "to_review" and any(r["reconciliation_id"] for r in movement_rows):
            raise ValidationError("Alguno de los movimientos ya fue conciliado.")
        if to_claim:
            if not movement_rows:
                raise ValidationError("Los traspasos no se rinden: elige gastos o ingresos.")
            for row in movement_rows:
                _check_claimable(row)

        movement_ids = [row["id"] for row in movement_rows]
        if movement_ids:
            sub = ",".join("?" * len(movement_ids))
            if review_status is not None:
                conn.execute(
                    f"UPDATE movements SET review_status = ?, pending = ? WHERE id IN ({sub})",
                    [review_status, int(review_status == "to_review"), *movement_ids],
                )
            if category_id is not UNSET:
                conn.execute(
                    f"UPDATE movements SET category_id = ? WHERE id IN ({sub})",
                    [category_id or None, *movement_ids],
                )
            if to_claim is not None:
                conn.execute(
                    f"UPDATE movements SET to_claim = ? WHERE id IN ({sub})",
                    [int(to_claim), *movement_ids],
                )
        if transfer_ids and review_status is not None:
            sub = ",".join("?" * len(transfer_ids))
            conn.execute(
                f"UPDATE transfers SET review_status = ? WHERE id IN ({sub})",
                [review_status, *transfer_ids],
            )
    return len(ids)

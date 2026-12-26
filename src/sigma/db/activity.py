"""The activity timeline: movements and transfers merged, filtered and counted.

This is what the interface reads. Everything that narrows the list — period,
kind, account, category, review status, search — is applied here in SQL, and
:func:`activity_counts` answers how many rows each tab would show.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sigma.db.connection import connect, fold
from sigma.db.errors import ValidationError

# How a transfer reads in the activity list. The note the user typed hangs off
# this word, so searching "transferencia" finds every one of them.
TRANSFER_LABEL = "Transferencia"

SORTS = {
    "date_desc": "date DESC, created_at DESC",
    "date_asc": "date ASC, created_at ASC",
    "amount_desc": "amount DESC, date DESC, created_at DESC",
    "amount_asc": "amount ASC, date DESC, created_at DESC",
}

_ACTIVITY_SQL = """
SELECT * FROM (
SELECT
    m.id            AS id,
    'movement'      AS record,
    m.kind          AS kind,
    m.amount        AS amount,
    m.description   AS description,
    m.raw_description AS raw_description,
    m.account_id    AS account_id,
    a.name          AS account_name,
    NULL            AS to_account_id,
    NULL            AS to_account_name,
    m.date          AS date,
    m.pending       AS pending,
    m.review_status AS review_status,
    m.reconciliation_id AS reconciliation_id,
    m.category_id   AS category_id,
    c.name          AS category_name,
    c.color         AS category_color,
    m.notes         AS notes,
    m.created_at    AS created_at,
    0               AS linked,
    m.to_claim      AS to_claim,
    m.claim_id      AS claim_id,
    r.name          AS claim_name,
    r.date          AS claim_date
FROM movements m
JOIN accounts a ON a.id = m.account_id
LEFT JOIN categories c ON c.id = m.category_id
LEFT JOIN claims r ON r.id = m.claim_id
WHERE m.deleted_at IS NULL {movement_filter}

UNION ALL

SELECT
    t.id            AS id,
    'transfer'      AS record,
    'transfer'      AS kind,
    t.amount        AS amount,
    t.description   AS description,
    ''              AS raw_description,
    t.from_account  AS account_id,
    f.name          AS account_name,
    t.to_account    AS to_account_id,
    d.name          AS to_account_name,
    t.date          AS date,
    0               AS pending,
    t.review_status AS review_status,
    NULL            AS reconciliation_id,
    NULL            AS category_id,
    NULL            AS category_name,
    NULL            AS category_color,
    t.notes         AS notes,
    t.created_at    AS created_at,
    t.linked        AS linked,
    0               AS to_claim,
    NULL            AS claim_id,
    NULL            AS claim_name,
    NULL            AS claim_date
FROM transfers t
JOIN accounts f ON f.id = t.from_account
JOIN accounts d ON d.id = t.to_account
WHERE t.deleted_at IS NULL {transfer_filter}
)
ORDER BY {order}
"""

# What a transfer reads as when it is being searched: the label the interface
# shows, with the user's note attached, so both halves are findable.
_TRANSFER_TEXT = (
    f"CASE WHEN t.description = '' THEN '{TRANSFER_LABEL}'"
    f" ELSE '{TRANSFER_LABEL}: ' || t.description END"
)

NEVER = " AND 0"  # a branch that cannot match the filter drops out entirely


def list_activity(
    db_path: Path,
    month: str | None = None,
    limit: int | None = None,
    search: str | None = None,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    kind: str | None = None,
    account_id: str | None = None,
    category_id: str | None = None,
    uncategorized: bool = False,
    review_status: str | None = None,
    reconciliation_id: str | None = None,
    to_claim: bool = False,
    claim_id: str | None = None,
    sort: str = "date_desc",
) -> list[dict[str, Any]]:
    """Movements and transfers on one timeline, newest first by default.

    ``month`` filters by ``YYYY-MM`` and ``date_from``/``date_to`` by day.
    ``kind`` is ``expense``, ``income`` or ``transfer``. ``account_id`` matches
    either end of a transfer. Categories only exist on movements, so filtering
    by one — or by "no category" — leaves transfers out. ``search`` matches the
    description, notes, category and account names ignoring case and accents.
    ``reconciliation_id`` lists what one reconciliation closed; only movements
    carry that link, so transfers drop out. The same goes for ``to_claim`` (what
    is marked to be paid back) and ``claim_id`` (what one claim took).
    """
    if sort not in SORTS:
        raise ValidationError("Ese orden no existe.")
    if kind not in (None, "expense", "income", "transfer"):
        raise ValidationError("El tipo debe ser gasto, ingreso o traspaso.")
    if review_status not in (None, "to_review", "confirmed"):
        raise ValidationError("El estado de revisión no es válido.")

    mov_sql, mov_args = "", []
    tr_sql, tr_args = "", []

    def both(movement: str, transfer: str, *args: Any) -> None:
        nonlocal mov_sql, tr_sql
        mov_sql += movement
        tr_sql += transfer
        mov_args.extend(args)
        tr_args.extend(args)

    if month:
        both(" AND substr(m.date, 1, 7) = ?", " AND substr(t.date, 1, 7) = ?", month)
    if date_from:
        both(" AND m.date >= ?", " AND t.date >= ?", date_from)
    if date_to:
        both(" AND m.date <= ?", " AND t.date <= ?", date_to)

    if kind == "transfer":
        mov_sql += NEVER
    elif kind:
        mov_sql += " AND m.kind = ?"
        mov_args.append(kind)
        tr_sql += NEVER

    if account_id:
        mov_sql += " AND m.account_id = ?"
        mov_args.append(account_id)
        tr_sql += " AND (t.from_account = ? OR t.to_account = ?)"
        tr_args += [account_id, account_id]

    if category_id:
        mov_sql += " AND m.category_id = ?"
        mov_args.append(category_id)
        tr_sql += NEVER
    elif uncategorized:
        mov_sql += " AND m.category_id IS NULL"
        tr_sql += NEVER

    if review_status:
        both(" AND m.review_status = ?", " AND t.review_status = ?", review_status)

    if reconciliation_id:
        mov_sql += " AND m.reconciliation_id = ?"
        mov_args.append(reconciliation_id)
        tr_sql += NEVER

    if to_claim:
        mov_sql += " AND m.to_claim = 1"
        tr_sql += NEVER
    if claim_id:
        mov_sql += " AND m.claim_id = ?"
        mov_args.append(claim_id)
        tr_sql += NEVER

    term = (search or "").strip()
    if term:
        pattern = f"%{fold(term)}%"
        mov_sql += (
            " AND (fold(m.description) LIKE ? OR fold(a.name) LIKE ?"
            " OR fold(c.name) LIKE ? OR fold(m.notes) LIKE ?)"
        )
        mov_args += [pattern] * 4
        tr_sql += (
            f" AND (fold({_TRANSFER_TEXT}) LIKE ? OR fold(f.name) LIKE ?"
            " OR fold(d.name) LIKE ? OR fold(t.notes) LIKE ?)"
        )
        tr_args += [pattern] * 4

    sql = _ACTIVITY_SQL.format(
        movement_filter=mov_sql, transfer_filter=tr_sql, order=SORTS[sort]
    )
    params = mov_args + tr_args
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)

    with connect(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def activity_counts(
    db_path: Path,
    month: str | None = None,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    account_id: str | None = None,
    category_id: str | None = None,
    search: str | None = None,
) -> dict[str, int]:
    """How many rows each tab holds for a period, account and search.

    The tab filters themselves (kind, review, category) are what is being
    counted, so they are not applied here.
    """
    rows = list_activity(
        db_path,
        month=month,
        search=search,
        date_from=date_from,
        date_to=date_to,
        account_id=account_id,
        category_id=category_id,
    )
    counts = {"all": len(rows), "expense": 0, "income": 0, "transfer": 0,
              "to_review": 0, "uncategorized": 0}
    for row in rows:
        counts[row["kind"]] += 1
        if row["review_status"] == "to_review":
            counts["to_review"] += 1
        if row["record"] == "movement" and row["category_id"] is None:
            counts["uncategorized"] += 1
    return counts


def month_summary(db_path: Path, month: str) -> dict[str, int]:
    """Income, expense and net for a ``YYYY-MM`` period. Transfers are excluded:
    moving money between your own accounts is not income or spending."""
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT"
            " COALESCE(SUM(CASE WHEN kind = 'income' THEN amount END), 0) AS income,"
            " COALESCE(SUM(CASE WHEN kind = 'expense' THEN amount END), 0) AS expense"
            " FROM movements"
            " WHERE deleted_at IS NULL AND substr(date, 1, 7) = ?",
            (month,),
        ).fetchone()
    income, expense = row["income"], row["expense"]
    return {"income": income, "expense": expense, "net": income - expense}

"""Recurring expenses and subscriptions, found in the confirmed history.

Nothing has to be set up: expenses are grouped by place (the same key the
merchants report uses) and a group counts as recurring when its latest charges
repeat about once a month for about the same amount:

* consecutive charges 25 to 35 days apart (a month, give or take a few days);
* every amount within 10 % of the latest one;
* at least two charges in that run, and the run still alive — the next charge
  is not more than :data:`GRACE_DAYS` overdue.

The person has the last word. A verdict stored in ``recurring_marks`` turns a
group on even if its pattern is irregular ("confirmed") or off for good
("dismissed", for the supermarket that happens to charge the same every month).
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from sigma.db import recurring as marks_db
from sigma.db.connection import connect
from sigma.db.reconciliations import ADJUSTMENT_DESCRIPTION
from sigma.services.reports import merchant_key

MIN_GAP_DAYS = 25
MAX_GAP_DAYS = 35
AMOUNT_TOLERANCE = 0.10
MIN_CHARGES = 2
LOOKBACK_DAYS = 400
GRACE_DAYS = 10


def add_month(day: date) -> date:
    """The same day next month, or its last day when next month is shorter."""
    year, month = (day.year, day.month + 1) if day.month < 12 else (day.year + 1, 1)
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def history_search(description: str) -> str:
    """The text that finds every charge of a place in the movements list.

    Statement lines carry store numbers that change (``JUMBO 0123``); the search
    stops at the first word that has a digit.
    """
    words = description.split()
    kept: list[str] = []
    for word in words:
        if any(char.isdigit() for char in word):
            break
        kept.append(word)
    return " ".join(kept) or description


def _load_charges(db_path: Path, since: date) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT m.id, m.description, m.amount, m.date, m.category_id, c.name AS category_name,"
            " c.color AS category_color, a.name AS account_name"
            " FROM movements m"
            " JOIN accounts a ON a.id = m.account_id"
            " LEFT JOIN categories c ON c.id = m.category_id"
            " WHERE m.deleted_at IS NULL AND m.kind = 'expense'"
            " AND m.review_status = 'confirmed' AND m.description <> ? AND m.date >= ?"
            " ORDER BY m.date, m.created_at",
            (ADJUSTMENT_DESCRIPTION, since.isoformat()),
        ).fetchall()
    return [dict(row) for row in rows]


def _latest_run(charges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The newest stretch of charges that keeps the monthly rhythm and amount."""
    run = [charges[-1]]
    reference = charges[-1]["amount"]
    for earlier in reversed(charges[:-1]):
        gap = (date.fromisoformat(run[0]["date"]) - date.fromisoformat(earlier["date"])).days
        close = abs(earlier["amount"] - reference) <= reference * AMOUNT_TOLERANCE
        if not (MIN_GAP_DAYS <= gap <= MAX_GAP_DAYS and close):
            break
        run.insert(0, earlier)
    return run


def _entry(
    key: str, charges: list[dict[str, Any]], run: list[dict[str, Any]], status: str, today: date
) -> dict[str, Any]:
    latest = charges[-1]
    next_date = add_month(date.fromisoformat(latest["date"]))
    return {
        "key": key,
        "name": latest["description"],
        "search": history_search(latest["description"]),
        "amount": latest["amount"],
        "yearly": latest["amount"] * 12,
        "last_date": latest["date"],
        "next_date": next_date.isoformat(),
        "overdue": today > next_date,
        "charges": len(run),
        "status": status,
        "category_id": latest["category_id"],
        "category_name": latest["category_name"],
        "category_color": latest["category_color"],
        "account_name": latest["account_name"],
    }


def detect(db_path: Path, today: date | None = None) -> dict[str, Any]:
    """Active recurring expenses, what they add up to, and the ones set aside."""
    today = today or date.today()
    verdicts = {mark["key"]: mark for mark in marks_db.list_marks(db_path)}

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for charge in _load_charges(db_path, today - timedelta(days=LOOKBACK_DAYS)):
        key = merchant_key(charge["description"])
        if key:
            groups[key].append(charge)

    items: list[dict[str, Any]] = []
    for key, charges in groups.items():
        verdict = verdicts.get(key, {}).get("status")
        if verdict == "dismissed":
            continue
        run = _latest_run(charges)
        if verdict == "confirmed":
            items.append(_entry(key, charges, run, "confirmed", today))
            continue
        if len(run) < MIN_CHARGES:
            continue
        next_date = add_month(date.fromisoformat(run[-1]["date"]))
        if today > next_date + timedelta(days=GRACE_DAYS):
            continue  # it stopped: a cancelled subscription is not a commitment
        items.append(_entry(key, charges, run, "detected", today))

    items.sort(key=lambda item: (item["next_date"], -item["amount"], item["key"]))
    monthly = sum(item["amount"] for item in items)

    dismissed = [
        {"key": key, "label": mark["label"] or key}
        for key, mark in verdicts.items()
        if mark["status"] == "dismissed"
    ]
    return {
        "items": items,
        "totals": {"monthly": monthly, "yearly": monthly * 12, "count": len(items)},
        "dismissed": dismissed,
    }


def mark(db_path: Path, status: str, *, key: str | None, description: str | None) -> dict[str, Any]:
    """Record a verdict for a place, named by its key or by one of its descriptions."""
    resolved = key or merchant_key(description or "")
    label = description or key or ""
    return marks_db.set_mark(db_path, resolved, status, label)

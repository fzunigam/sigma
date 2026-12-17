"""The overview the home screen is drawn from."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter

from sigma import database
from sigma.db import accounts, movements, preferences, reconciliations

router = APIRouter()


@router.get("/api/summary")
def summary(month: str | None = None) -> dict[str, Any]:
    db = database.require_current()
    month = month or date.today().strftime("%Y-%m")
    account_list = accounts.list_accounts(db)

    return {
        "accounts": account_list,
        "totals": _totals(account_list),
        "pending": reconciliations.pending_summary(db),
        "to_review": movements.activity_counts(db)["to_review"],
        "month": {"period": month, **movements.month_summary(db, month)},
        "recent": movements.list_activity(db, limit=8),
        "reconciliations": reconciliations.list_reconciliations(db, limit=6),
        "preferences": preferences.load_preferences(db),
    }


def _totals(account_list: list[dict[str, Any]]) -> dict[str, int]:
    """Cash on hand, card debt, and what is actually yours once debt is paid."""
    available = sum(a["balance"] for a in account_list if a["kind"] == "debit")
    debt = sum(a["balance"] for a in account_list if a["kind"] == "credit")
    return {"available": available, "debt": debt, "net": available - debt}

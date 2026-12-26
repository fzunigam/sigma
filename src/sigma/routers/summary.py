"""The overview the home screen is drawn from."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter

from sigma import database
from sigma.db import accounts, claims, movements, preferences, reconciliations
from sigma.services import reports

router = APIRouter()


@router.get("/api/summary")
def summary(month: str | None = None) -> dict[str, Any]:
    db = database.require_current()
    month = month or date.today().strftime("%Y-%m")
    previous = reports.shift_month(month, -1)
    account_list = accounts.list_accounts(db)

    return {
        "accounts": account_list,
        "totals": _totals(account_list),
        "to_review": movements.activity_counts(db)["to_review"],
        "to_claim": claims.count_to_claim(db),
        "month": {"period": month, **movements.month_summary(db, month)},
        "previous_month": {"period": previous, **movements.month_summary(db, previous)},
        "recent": movements.list_activity(db, limit=8),
        "last_reconciled": reconciliations.last_reconciled(db),
        "preferences": preferences.load_preferences(db),
    }


def _totals(account_list: list[dict[str, Any]]) -> dict[str, int]:
    """Cash on hand, card debt, and what is actually yours once debt is paid."""
    available = sum(a["balance"] for a in account_list if a["kind"] == "debit")
    debt = sum(a["balance"] for a in account_list if a["kind"] == "credit")
    return {"available": available, "debt": debt, "net": available - debt}

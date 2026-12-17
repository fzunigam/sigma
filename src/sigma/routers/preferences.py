"""Per-database preferences."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from sigma import database
from sigma.db import accounts, preferences

router = APIRouter()


class PreferencesUpdate(BaseModel):
    default_expense_account: str = ""
    default_income_account: str = ""


@router.get("/api/preferences")
def get_preferences() -> dict[str, str]:
    return preferences.load_preferences(database.require_current())


@router.put("/api/preferences")
def update_preferences(payload: PreferencesUpdate) -> dict[str, str]:
    db = database.require_current()
    for account_id in (payload.default_expense_account, payload.default_income_account):
        if account_id:
            accounts.require_account(db, account_id)
    return preferences.save_preferences(db, payload.model_dump())

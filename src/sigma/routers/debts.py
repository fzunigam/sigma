"""Debts: what other people owe, kept only as a reminder."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from sigma import database
from sigma.db import debts
from sigma.routers.common import DATE_PATTERN, NO_CONTENT

router = APIRouter()

# Empty names and amounts of zero are left to `sigma.db.debts`, whose messages
# are written for the person.
MAX_AMOUNT = 999_999_999_999  # twelve digits, as many as the amount field takes


class DebtCreate(BaseModel):
    person: str = Field(..., max_length=debts.MAX_PERSON)
    amount: int = Field(..., le=MAX_AMOUNT)
    note: str = Field(default="", max_length=debts.MAX_NOTE)
    date: str | None = Field(default=None, pattern=DATE_PATTERN)


class DebtUpdate(BaseModel):
    person: str | None = Field(default=None, max_length=debts.MAX_PERSON)
    amount: int | None = Field(default=None, le=MAX_AMOUNT)
    note: str | None = Field(default=None, max_length=debts.MAX_NOTE)
    date: str | None = Field(default=None, pattern=DATE_PATTERN)


class PaidPayload(BaseModel):
    paid: bool


@router.get("/api/debts")
def list_debts() -> list[dict[str, Any]]:
    return debts.list_debts(database.require_current())


@router.post("/api/debts", status_code=201)
def create_debt(payload: DebtCreate) -> dict[str, Any]:
    return debts.create_debt(database.require_current(), **payload.model_dump())


@router.patch("/api/debts/{debt_id}")
def update_debt(debt_id: str, payload: DebtUpdate) -> dict[str, Any]:
    return debts.update_debt(database.require_current(), debt_id, **payload.model_dump())


@router.put("/api/debts/{debt_id}/paid")
def set_paid(debt_id: str, payload: PaidPayload) -> dict[str, Any]:
    return debts.set_paid(database.require_current(), debt_id, payload.paid)


@router.delete("/api/debts/{debt_id}", **NO_CONTENT)
def delete_debt(debt_id: str) -> None:
    debts.delete_debt(database.require_current(), debt_id)

"""Movements, transfers and the timeline that lists them."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from sigma import database
from sigma.db import accounts, movements, preferences, transfers
from sigma.db.errors import ValidationError
from sigma.routers.common import DATE_PATTERN, NO_CONTENT

router = APIRouter()

REVIEW = "^(to_review|confirmed)$"


class MovementCreate(BaseModel):
    kind: str = Field(..., pattern="^(expense|income)$")
    amount: int = Field(..., gt=0)
    description: str = Field(..., min_length=1, max_length=200)
    account_id: str | None = None
    date: str | None = Field(default=None, pattern=DATE_PATTERN)
    pending: bool | None = None
    category_id: str | None = None
    notes: str = Field(default="", max_length=2000)
    review_status: str | None = Field(default=None, pattern=REVIEW)
    to_claim: bool = False


class MovementUpdate(BaseModel):
    """Every field optional: the interface sends only what the user changed."""

    kind: str | None = Field(default=None, pattern="^(expense|income)$")
    amount: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, min_length=1, max_length=200)
    account_id: str | None = Field(default=None, min_length=1)
    date: str | None = Field(default=None, pattern=DATE_PATTERN)
    pending: bool | None = None
    category_id: str | None = None
    notes: str | None = Field(default=None, max_length=2000)
    review_status: str | None = Field(default=None, pattern=REVIEW)
    to_claim: bool | None = None


class ReviewPayload(BaseModel):
    review_status: str = Field(..., pattern=REVIEW)


class BulkPayload(BaseModel):
    """Confirm, categorise and/or mark to claim several rows. ``category_id: null`` clears it."""

    ids: list[str] = Field(..., min_length=1, max_length=500)
    review_status: str | None = Field(default=None, pattern=REVIEW)
    category_id: str | None = None
    to_claim: bool | None = None


class TransferCreate(BaseModel):
    from_account: str = Field(..., min_length=1)
    to_account: str = Field(..., min_length=1)
    amount: int = Field(..., gt=0)
    description: str = Field(default="", max_length=200)
    date: str | None = Field(default=None, pattern=DATE_PATTERN)
    notes: str = Field(default="", max_length=2000)
    review_status: str = Field(default="confirmed", pattern=REVIEW)


class TransferUpdate(BaseModel):
    from_account: str | None = Field(default=None, min_length=1)
    to_account: str | None = Field(default=None, min_length=1)
    amount: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=200)
    date: str | None = Field(default=None, pattern=DATE_PATTERN)
    notes: str | None = Field(default=None, max_length=2000)
    review_status: str | None = Field(default=None, pattern=REVIEW)


@router.get("/api/movements")
def list_movements(
    month: str | None = None,
    limit: int | None = None,
    search: str | None = None,
    date_from: str | None = Query(default=None, pattern=DATE_PATTERN),
    date_to: str | None = Query(default=None, pattern=DATE_PATTERN),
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
    return movements.list_activity(
        database.require_current(),
        month=month,
        limit=limit,
        search=search,
        date_from=date_from,
        date_to=date_to,
        kind=kind,
        account_id=account_id,
        category_id=category_id,
        uncategorized=uncategorized,
        review_status=review_status,
        reconciliation_id=reconciliation_id,
        to_claim=to_claim,
        claim_id=claim_id,
        sort=sort,
    )


@router.get("/api/movements/counts")
def movement_counts(
    month: str | None = None,
    search: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    account_id: str | None = None,
    category_id: str | None = None,
) -> dict[str, int]:
    """How many rows each tab of the Movimientos view would show."""
    return movements.activity_counts(
        database.require_current(),
        month=month,
        search=search,
        date_from=date_from,
        date_to=date_to,
        account_id=account_id,
        category_id=category_id,
    )


@router.post("/api/movements", status_code=201)
def create_movement(payload: MovementCreate) -> dict[str, Any]:
    db = database.require_current()
    account_id = payload.account_id or _default_account(db, payload.kind)
    return movements.create_movement(
        db,
        payload.kind,
        payload.amount,
        payload.description,
        account_id,
        date=payload.date,
        pending=payload.pending,
        category_id=payload.category_id,
        notes=payload.notes,
        review_status=payload.review_status,
        to_claim=payload.to_claim,
    )


@router.post("/api/movements/bulk")
def bulk_update(payload: BulkPayload) -> dict[str, int]:
    """Confirm, categorise or mark to claim a whole selection, all or nothing."""
    changes: dict[str, Any] = {
        "review_status": payload.review_status,
        "to_claim": payload.to_claim,
    }
    if "category_id" in payload.model_fields_set:
        changes["category_id"] = payload.category_id
    updated = movements.bulk_update(database.require_current(), payload.ids, **changes)
    return {"updated": updated}


@router.patch("/api/movements/{movement_id}")
def update_movement(movement_id: str, payload: MovementUpdate) -> dict[str, Any]:
    return movements.update_movement(
        database.require_current(),
        movement_id,
        **payload.model_dump(exclude_unset=True),
    )


@router.put("/api/movements/{movement_id}/review")
def set_movement_review(movement_id: str, payload: ReviewPayload) -> dict[str, Any]:
    return movements.set_movement_review(
        database.require_current(), movement_id, payload.review_status
    )


@router.delete("/api/movements/{movement_id}", **NO_CONTENT)
def delete_movement(movement_id: str) -> None:
    movements.delete_movement(database.require_current(), movement_id)


@router.post("/api/transfers", status_code=201)
def create_transfer(payload: TransferCreate) -> dict[str, Any]:
    return transfers.create_transfer(
        database.require_current(),
        payload.from_account,
        payload.to_account,
        payload.amount,
        date=payload.date,
        description=payload.description,
        notes=payload.notes,
        review_status=payload.review_status,
    )


@router.patch("/api/transfers/{transfer_id}")
def update_transfer(transfer_id: str, payload: TransferUpdate) -> dict[str, Any]:
    return transfers.update_transfer(
        database.require_current(),
        transfer_id,
        **payload.model_dump(exclude_unset=True),
    )


@router.put("/api/transfers/{transfer_id}/review")
def set_transfer_review(transfer_id: str, payload: ReviewPayload) -> dict[str, Any]:
    return transfers.set_transfer_review(
        database.require_current(), transfer_id, payload.review_status
    )


@router.delete("/api/transfers/{transfer_id}", **NO_CONTENT)
def delete_transfer(transfer_id: str) -> None:
    transfers.delete_transfer(database.require_current(), transfer_id)


def _default_account(db: Path, kind: str) -> str:
    """Fall back to the configured default, then to the only account there is."""
    stored = preferences.load_preferences(db)
    key = "default_expense_account" if kind == "expense" else "default_income_account"
    if stored[key]:
        return stored[key]

    available = accounts.list_accounts(db)
    if len(available) == 1:
        return available[0]["id"]
    raise ValidationError("Elige una cuenta para registrar el movimiento.")

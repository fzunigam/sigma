"""Reconciliations: closing an account against its bank balance."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from sigma import database
from sigma.db import reconciliations
from sigma.routers.common import DATE_PATTERN

router = APIRouter()


class ReconciliationCreate(BaseModel):
    account_id: str = Field(..., min_length=1)
    statement_balance: int = Field(..., ge=0)
    date: str | None = Field(default=None, pattern=DATE_PATTERN)
    adjust: bool = False
    notes: str = Field(default="", max_length=1000)


@router.get("/api/reconciliations")
def list_reconciliations(
    limit: int | None = None, account_id: str | None = None
) -> list[dict[str, Any]]:
    return reconciliations.list_reconciliations(
        database.require_current(), limit=limit, account_id=account_id
    )


@router.get("/api/reconciliations/preview")
def preview(
    account_id: str,
    date: str | None = Query(default=None, pattern=DATE_PATTERN),
) -> dict[str, Any]:
    """What the assistant shows for an account before a number is typed."""
    return reconciliations.reconciliation_preview(database.require_current(), account_id, date)


@router.post("/api/reconciliations", status_code=201)
def run_reconciliation(payload: ReconciliationCreate) -> dict[str, Any]:
    return reconciliations.run_reconciliation(
        database.require_current(),
        payload.account_id,
        payload.statement_balance,
        payload.date,
        adjust=payload.adjust,
        notes=payload.notes,
    )


@router.get("/api/reconciliations/{reconciliation_id}/movements")
def reconciliation_movements(reconciliation_id: str) -> list[dict[str, Any]]:
    return reconciliations.reconciliation_movements(
        database.require_current(), reconciliation_id
    )

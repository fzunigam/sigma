"""Reconciliations."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from sigma import database
from sigma.db import reconciliations

router = APIRouter()


@router.get("/api/reconciliations")
def list_reconciliations(limit: int | None = None) -> list[dict[str, Any]]:
    return reconciliations.list_reconciliations(database.require_current(), limit=limit)


@router.get("/api/reconciliations/pending")
def list_pending() -> dict[str, Any]:
    db = database.require_current()
    return {
        "summary": reconciliations.pending_summary(db),
        "movements": reconciliations.list_pending(db),
    }


@router.post("/api/reconciliations", status_code=201)
def run_reconciliation() -> dict[str, Any]:
    return reconciliations.run_reconciliation(database.require_current())


@router.get("/api/reconciliations/{reconciliation_id}/movements")
def reconciliation_movements(reconciliation_id: str) -> list[dict[str, Any]]:
    return reconciliations.reconciliation_movements(
        database.require_current(), reconciliation_id
    )

"""Claims: closing the movements marked to be paid back."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from sigma import database
from sigma.db import claims
from sigma.routers.common import DATE_PATTERN, NO_CONTENT

router = APIRouter()


class ClaimCreate(BaseModel):
    name: str = Field(default="", max_length=claims.MAX_NAME)
    date: str | None = Field(default=None, pattern=DATE_PATTERN)


@router.get("/api/claims")
def list_claims() -> list[dict[str, Any]]:
    return claims.list_claims(database.require_current())


@router.post("/api/claims", status_code=201)
def create_claim(payload: ClaimCreate) -> dict[str, Any]:
    return claims.create_claim(database.require_current(), payload.name, payload.date)


@router.get("/api/claims/{claim_id}/movements")
def claim_movements(claim_id: str) -> list[dict[str, Any]]:
    return claims.claim_movements(database.require_current(), claim_id)


@router.delete("/api/claims/{claim_id}", **NO_CONTENT)
def undo_claim(claim_id: str) -> None:
    claims.undo_claim(database.require_current(), claim_id)

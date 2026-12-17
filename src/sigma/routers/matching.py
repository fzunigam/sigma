"""Linking the two halves of a payment that sit in different accounts."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, model_validator

from sigma import database
from sigma.db.errors import ValidationError
from sigma.services import transfer_matcher

router = APIRouter()


class LinkPayload(BaseModel):
    """Either a charge and a deposit, or a transfer and the movement repeating it."""

    expense_id: str | None = None
    income_id: str | None = None
    transfer_id: str | None = None
    movement_id: str | None = None

    @model_validator(mode="after")
    def _one_shape(self) -> LinkPayload:
        pair = bool(self.expense_id and self.income_id)
        absorb = bool(self.transfer_id and self.movement_id)
        if pair == absorb:
            raise ValueError("Indica qué movimientos vincular.")
        return self


@router.get("/api/transfers/suggestions")
def suggestions() -> list[dict[str, Any]]:
    """Movements that look like one payment recorded twice."""
    return transfer_matcher.find_suggestions(database.require_current())


@router.post("/api/transfers/link", status_code=201)
def link(payload: LinkPayload) -> dict[str, Any]:
    db = database.require_current()
    if payload.expense_id and payload.income_id:
        return transfer_matcher.link_movements(db, payload.expense_id, payload.income_id)
    if payload.transfer_id and payload.movement_id:
        return transfer_matcher.absorb_movement(db, payload.transfer_id, payload.movement_id)
    raise ValidationError("Indica qué movimientos vincular.")


@router.post("/api/transfers/{transfer_id}/unlink")
def unlink(transfer_id: str) -> dict[str, str]:
    """Split a linked transfer back into the charge and the deposit."""
    return transfer_matcher.unlink_transfer(database.require_current(), transfer_id)

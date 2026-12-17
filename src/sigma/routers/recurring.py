"""Recurring expenses: what was detected and the user's verdicts."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator

from sigma import database
from sigma.db import recurring as marks_db
from sigma.routers.common import NO_CONTENT
from sigma.services import recurring

router = APIRouter()


class MarkPayload(BaseModel):
    status: str = Field(..., pattern="^(confirmed|dismissed)$")
    key: str | None = None
    description: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _names_something(self) -> MarkPayload:
        if not (self.key or self.description):
            raise ValueError("Indica qué gasto marcar.")
        return self


@router.get("/api/recurring")
def list_recurring() -> dict[str, Any]:
    return recurring.detect(database.require_current())


@router.post("/api/recurring/marks")
def mark_recurring(payload: MarkPayload) -> dict[str, Any]:
    return recurring.mark(
        database.require_current(),
        payload.status,
        key=payload.key,
        description=payload.description,
    )


@router.delete("/api/recurring/marks", **NO_CONTENT)
def clear_mark(key: str) -> None:
    marks_db.clear_mark(database.require_current(), key)

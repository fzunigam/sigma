"""Categories."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from sigma import database
from sigma.db import categories
from sigma.routers.common import NO_CONTENT

router = APIRouter()


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    kind: str = Field(default="expense", pattern="^(expense|income|both)$")
    color: str = "slate"


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    kind: str | None = Field(default=None, pattern="^(expense|income|both)$")
    color: str | None = None


@router.get("/api/categories")
def list_categories(include_archived: bool = False) -> list[dict[str, Any]]:
    return categories.list_categories(
        database.require_current(), include_archived=include_archived
    )


@router.post("/api/categories", status_code=201)
def create_category(payload: CategoryCreate) -> dict[str, Any]:
    return categories.create_category(
        database.require_current(), payload.name, payload.kind, payload.color
    )


@router.post("/api/categories/defaults")
def add_default_categories() -> dict[str, Any]:
    """Offer the starting set to a file with no categories; never overwrites."""
    db = database.require_current()
    added = categories.seed_defaults(db)
    return {"added": added, "categories": categories.list_categories(db)}


@router.patch("/api/categories/{category_id}")
def update_category(category_id: str, payload: CategoryUpdate) -> dict[str, Any]:
    return categories.update_category(
        database.require_current(),
        category_id,
        **payload.model_dump(exclude_unset=True),
    )


@router.put("/api/categories/{category_id}/restore")
def restore_category(category_id: str) -> dict[str, Any]:
    return categories.restore_category(database.require_current(), category_id)


@router.delete("/api/categories/{category_id}", **NO_CONTENT)
def delete_category(category_id: str) -> None:
    categories.delete_category(database.require_current(), category_id)

"""Rules CRUD, live testing and retroactive application."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from sigma import database
from sigma.db import rules
from sigma.db.movements import UNSET
from sigma.routers.common import NO_CONTENT
from sigma.services import rules_engine

router = APIRouter()


class RuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    priority: int = 100
    enabled: bool = True
    match_field: str = Field(default="raw_description", pattern="^(raw_description|description)$")
    match_type: str = Field(default="contains", pattern="^(contains|starts_with|exact|regex)$")
    match_value: str = Field(..., min_length=1, max_length=200)
    account_id: str | None = None
    kind_filter: str | None = Field(default=None, pattern="^(expense|income)$")
    set_description: str | None = Field(default=None, max_length=200)
    set_category_id: str | None = None
    set_transfer_account_id: str | None = None
    auto_confirm: bool = False


class RuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    priority: int | None = None
    enabled: bool | None = None
    match_field: str | None = Field(default=None, pattern="^(raw_description|description)$")
    match_type: str | None = Field(default=None, pattern="^(contains|starts_with|exact|regex)$")
    match_value: str | None = Field(default=None, min_length=1, max_length=200)
    account_id: str | None = None
    kind_filter: str | None = Field(default=None, pattern="^(expense|income)$")
    set_description: str | None = Field(default=None, max_length=200)
    set_category_id: str | None = None
    set_transfer_account_id: str | None = None
    auto_confirm: bool | None = None


class RuleTestPayload(BaseModel):
    match_field: str = Field(default="raw_description", pattern="^(raw_description|description)$")
    match_type: str = Field(default="contains", pattern="^(contains|starts_with|exact|regex)$")
    match_value: str = Field(..., min_length=1, max_length=200)
    account_id: str | None = None
    kind_filter: str | None = Field(default=None, pattern="^(expense|income)$")
    sample_text: str | None = None


@router.get("/api/rules")
def list_rules() -> list[dict[str, Any]]:
    return rules.list_rules(database.require_current())


@router.post("/api/rules", status_code=201)
def create_rule(payload: RuleCreate) -> dict[str, Any]:
    return rules.create_rule(
        database.require_current(),
        name=payload.name,
        priority=payload.priority,
        enabled=payload.enabled,
        match_field=payload.match_field,
        match_type=payload.match_type,
        match_value=payload.match_value,
        account_id=payload.account_id,
        kind_filter=payload.kind_filter,
        set_description=payload.set_description,
        set_category_id=payload.set_category_id,
        set_transfer_account_id=payload.set_transfer_account_id,
        auto_confirm=payload.auto_confirm,
    )


@router.patch("/api/rules/{rule_id}")
def update_rule(rule_id: str, payload: RuleUpdate) -> dict[str, Any]:
    fields = payload.model_fields_set
    return rules.update_rule(
        database.require_current(),
        rule_id,
        name=payload.name,
        priority=payload.priority,
        enabled=payload.enabled,
        match_field=payload.match_field,
        match_type=payload.match_type,
        match_value=payload.match_value,
        account_id=payload.account_id if "account_id" in fields else UNSET,
        kind_filter=payload.kind_filter if "kind_filter" in fields else UNSET,
        set_description=payload.set_description if "set_description" in fields else UNSET,
        set_category_id=payload.set_category_id if "set_category_id" in fields else UNSET,
        set_transfer_account_id=(
            payload.set_transfer_account_id if "set_transfer_account_id" in fields else UNSET
        ),
        auto_confirm=payload.auto_confirm,
    )


@router.delete("/api/rules/{rule_id}", **NO_CONTENT)
def delete_rule(rule_id: str) -> None:
    rules.delete_rule(database.require_current(), rule_id)


@router.post("/api/rules/test")
def test_rule(payload: RuleTestPayload) -> dict[str, Any]:
    return rules_engine.test_rule_draft(
        database.require_current(),
        payload.model_dump(exclude={"sample_text"}),
        sample_text=payload.sample_text,
    )


@router.get("/api/rules/{rule_id}/matches")
def rule_matches(rule_id: str) -> dict[str, Any]:
    db_path = database.require_current()
    rule = rules.get_rule(db_path, rule_id)
    return rules_engine.find_matching_movements(db_path, rule)


@router.post("/api/rules/{rule_id}/apply")
def apply_rule(rule_id: str) -> dict[str, int]:
    return rules_engine.apply_rule_retroactively(database.require_current(), rule_id)

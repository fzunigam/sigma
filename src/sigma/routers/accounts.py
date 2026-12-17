"""Accounts."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from sigma import database
from sigma.db import accounts
from sigma.routers.common import NO_CONTENT

router = APIRouter()


class AccountCreate(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    name: str = Field(..., min_length=1, max_length=80)
    kind: str = Field(..., pattern="^(debit|credit)$")
    balance: int = 0
    credit_limit: int = 0
    institution: str = Field(default="", max_length=60)


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    credit_limit: int | None = None
    institution: str | None = Field(default=None, max_length=60)


class AccountIdUpdate(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)


@router.get("/api/accounts")
def list_accounts(include_deleted: bool = False) -> list[dict[str, Any]]:
    return accounts.list_accounts(database.require_current(), include_deleted=include_deleted)


@router.post("/api/accounts", status_code=201)
def create_account(payload: AccountCreate) -> dict[str, Any]:
    return accounts.create_account(
        database.require_current(),
        payload.id,
        payload.name,
        payload.kind,
        balance=payload.balance,
        credit_limit=payload.credit_limit,
        institution=payload.institution,
    )


@router.patch("/api/accounts/{account_id}")
def update_account(account_id: str, payload: AccountUpdate) -> dict[str, Any]:
    return accounts.update_account(
        database.require_current(),
        account_id,
        name=payload.name,
        credit_limit=payload.credit_limit,
        institution=payload.institution,
    )


@router.put("/api/accounts/{account_id}/id")
def rename_account_id(account_id: str, payload: AccountIdUpdate) -> dict[str, Any]:
    return accounts.rename_account_id(database.require_current(), account_id, payload.id)


@router.delete("/api/accounts/{account_id}", **NO_CONTENT)
def delete_account(account_id: str) -> None:
    accounts.delete_account(database.require_current(), account_id)

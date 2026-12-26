"""Bank statement imports: preview, commit, history and batch undo."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import BaseModel, Field

from sigma import database
from sigma.db import imports as imports_db
from sigma.db.errors import ValidationError
from sigma.services.importer import service

router = APIRouter()


class CommitRow(BaseModel):
    date: str
    kind: str = Field(..., pattern="^(expense|income)$")
    amount: int = Field(..., gt=0)
    raw_description: str = ""
    description: str
    action: str = Field(default="import", pattern="^(import|skip|link_manual|link_transfer)$")
    category_id: str | None = None
    transfer_account_id: str | None = None
    auto_confirm: bool = False
    to_claim: bool = False
    manual_movement_id: str | None = None
    counterpart_type: str | None = Field(default=None, pattern="^(movement|transfer)$")
    counterpart_id: str | None = None


class ImportCommitPayload(BaseModel):
    account_id: str
    source: str
    filename: str = ""
    statement_end_date: str | None = None
    statement_balance: int | None = None
    remember_institution: bool = True
    csv_mapping: dict[str, Any] | None = None
    rows: list[CommitRow]


@router.post("/api/imports/preview")
async def preview_import(
    file: UploadFile = File(...),  # noqa: B008
    account_id: str | None = Form(default=None),  # noqa: B008
    csv_mapping: str | None = Form(default=None),  # noqa: B008
) -> dict[str, Any]:
    content = await file.read()
    if not content:
        raise ValidationError("El archivo está vacío.")

    mapping_dict: dict[str, Any] | None = None
    if csv_mapping:
        try:
            mapping_dict = json.loads(csv_mapping)
        except json.JSONDecodeError as exc:
            raise ValidationError("El mapeo de columnas CSV no es válido.") from exc

    return service.preview_import(
        database.require_current(),
        content,
        file.filename or "cartola",
        account_id=account_id or None,
        csv_mapping=mapping_dict,
    )


@router.post("/api/imports/commit", status_code=201)
def commit_import(payload: ImportCommitPayload) -> dict[str, Any]:
    return service.commit_import(
        database.require_current(),
        account_id=payload.account_id,
        source=payload.source,
        filename=payload.filename,
        rows=[row.model_dump() for row in payload.rows],
        statement_end_date=payload.statement_end_date,
        statement_balance=payload.statement_balance,
        remember_institution=payload.remember_institution,
        csv_mapping=payload.csv_mapping,
    )


@router.get("/api/imports")
def list_imports() -> list[dict[str, Any]]:
    return imports_db.list_batches(database.require_current())


@router.delete("/api/imports/{batch_id}")
def undo_import(batch_id: str) -> dict[str, int]:
    return imports_db.undo_batch(database.require_current(), batch_id)

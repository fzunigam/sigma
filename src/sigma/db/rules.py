"""Automatic categorisation, normalisation and transfer rules."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from sigma.db.accounts import require_account
from sigma.db.categories import require_category
from sigma.db.connection import connect, now, transaction
from sigma.db.errors import NotFound, ValidationError
from sigma.db.movements import UNSET
from sigma.db.schema import new_id

MATCH_TYPES = ("contains", "starts_with", "exact", "regex")
MATCH_FIELDS = ("raw_description", "description")
KIND_FILTERS = ("expense", "income")

_SELECT = """
    SELECT r.*,
           a.name AS account_name,
           c.name AS category_name,
           c.color AS category_color,
           ta.name AS transfer_account_name
    FROM rules r
    LEFT JOIN accounts a ON a.id = r.account_id
    LEFT JOIN categories c ON c.id = r.set_category_id
    LEFT JOIN accounts ta ON ta.id = r.set_transfer_account_id
"""


def _validate_rule_fields(
    db_path: Path,
    *,
    name: str,
    match_field: str,
    match_type: str,
    match_value: str,
    account_id: str | None,
    kind_filter: str | None,
    set_description: str | None,
    set_category_id: str | None,
    set_transfer_account_id: str | None,
) -> None:
    if not name.strip():
        raise ValidationError("El nombre de la regla no puede estar vacío.")
    if match_field not in MATCH_FIELDS:
        raise ValidationError(
            "El campo de coincidencia debe ser 'raw_description' o 'description'."
        )
    if match_type not in MATCH_TYPES:
        raise ValidationError(
            "El tipo de coincidencia debe ser 'contains', 'starts_with', 'exact' o 'regex'."
        )
    if not match_value.strip():
        raise ValidationError("El texto a buscar no puede estar vacío.")
    if match_type == "regex":
        try:
            re.compile(match_value, re.IGNORECASE)
        except re.error as exc:
            raise ValidationError(f"La expresión regular no es válida: {exc}") from exc
    if kind_filter is not None and kind_filter not in KIND_FILTERS:
        raise ValidationError("El filtro de tipo debe ser 'expense' o 'income'.")
    if account_id:
        require_account(db_path, account_id)
    if set_category_id:
        require_category(db_path, set_category_id)
    if set_transfer_account_id:
        require_account(db_path, set_transfer_account_id)
        if account_id and set_transfer_account_id == account_id:
            raise ValidationError("La cuenta de traspaso debe ser distinta a la cuenta filtrada.")
    if not (
        (set_description and set_description.strip())
        or set_category_id
        or set_transfer_account_id
    ):
        raise ValidationError(
            "Define al menos una acción: descripción, categoría o traspaso a otra cuenta."
        )


def list_rules(db_path: Path, *, enabled_only: bool = False) -> list[dict[str, Any]]:
    where = " WHERE r.enabled = 1" if enabled_only else ""
    with connect(db_path) as conn:
        rows = conn.execute(
            f"{_SELECT}{where} ORDER BY r.priority ASC, r.created_at ASC"
        ).fetchall()
    return [_as_dict(row) for row in rows]


def get_rule(db_path: Path, rule_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        row = conn.execute(f"{_SELECT} WHERE r.id = ?", (rule_id,)).fetchone()
    if row is None:
        raise NotFound("La regla no existe.")
    return _as_dict(row)


def create_rule(
    db_path: Path,
    *,
    name: str,
    match_value: str,
    match_type: str = "contains",
    match_field: str = "raw_description",
    priority: int = 100,
    enabled: bool = True,
    account_id: str | None = None,
    kind_filter: str | None = None,
    set_description: str | None = None,
    set_category_id: str | None = None,
    set_transfer_account_id: str | None = None,
    auto_confirm: bool = False,
) -> dict[str, Any]:
    name = name.strip()
    match_value = match_value.strip()
    set_description = (
        set_description.strip() if set_description and set_description.strip() else None
    )
    account_id = account_id or None
    kind_filter = kind_filter or None
    set_category_id = set_category_id or None
    set_transfer_account_id = set_transfer_account_id or None

    _validate_rule_fields(
        db_path,
        name=name,
        match_field=match_field,
        match_type=match_type,
        match_value=match_value,
        account_id=account_id,
        kind_filter=kind_filter,
        set_description=set_description,
        set_category_id=set_category_id,
        set_transfer_account_id=set_transfer_account_id,
    )

    rule_id = new_id()
    with transaction(db_path) as conn:
        conn.execute(
            "INSERT INTO rules"
            " (id, name, priority, enabled, match_field, match_type, match_value,"
            "  account_id, kind_filter, set_description, set_category_id,"
            "  set_transfer_account_id, auto_confirm, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                rule_id,
                name,
                priority,
                int(enabled),
                match_field,
                match_type,
                match_value,
                account_id,
                kind_filter,
                set_description,
                set_category_id,
                set_transfer_account_id,
                int(auto_confirm),
                now(),
            ),
        )
    return get_rule(db_path, rule_id)


def update_rule(
    db_path: Path,
    rule_id: str,
    *,
    name: str | None = None,
    priority: int | None = None,
    enabled: bool | None = None,
    match_field: str | None = None,
    match_type: str | None = None,
    match_value: str | None = None,
    account_id: Any = UNSET,
    kind_filter: Any = UNSET,
    set_description: Any = UNSET,
    set_category_id: Any = UNSET,
    set_transfer_account_id: Any = UNSET,
    auto_confirm: bool | None = None,
) -> dict[str, Any]:
    current = get_rule(db_path, rule_id)

    new_name = current["name"] if name is None else name.strip()
    new_priority = current["priority"] if priority is None else priority
    new_enabled = current["enabled"] if enabled is None else bool(enabled)
    new_field = current["match_field"] if match_field is None else match_field
    new_type = current["match_type"] if match_type is None else match_type
    new_value = current["match_value"] if match_value is None else match_value.strip()
    new_account = current["account_id"] if account_id is UNSET else (account_id or None)
    new_kind = current["kind_filter"] if kind_filter is UNSET else (kind_filter or None)
    new_desc = (
        current["set_description"]
        if set_description is UNSET
        else (set_description.strip() if set_description and set_description.strip() else None)
    )
    new_cat = current["set_category_id"] if set_category_id is UNSET else (set_category_id or None)
    new_transfer = (
        current["set_transfer_account_id"]
        if set_transfer_account_id is UNSET
        else (set_transfer_account_id or None)
    )
    new_auto = current["auto_confirm"] if auto_confirm is None else bool(auto_confirm)

    _validate_rule_fields(
        db_path,
        name=new_name,
        match_field=new_field,
        match_type=new_type,
        match_value=new_value,
        account_id=new_account,
        kind_filter=new_kind,
        set_description=new_desc,
        set_category_id=new_cat,
        set_transfer_account_id=new_transfer,
    )

    with transaction(db_path) as conn:
        conn.execute(
            "UPDATE rules SET name = ?, priority = ?, enabled = ?, match_field = ?,"
            " match_type = ?, match_value = ?, account_id = ?, kind_filter = ?,"
            " set_description = ?, set_category_id = ?, set_transfer_account_id = ?,"
            " auto_confirm = ? WHERE id = ?",
            (
                new_name,
                new_priority,
                int(new_enabled),
                new_field,
                new_type,
                new_value,
                new_account,
                new_kind,
                new_desc,
                new_cat,
                new_transfer,
                int(new_auto),
                rule_id,
            ),
        )
    return get_rule(db_path, rule_id)


def delete_rule(db_path: Path, rule_id: str) -> None:
    get_rule(db_path, rule_id)
    with transaction(db_path) as conn:
        conn.execute("DELETE FROM rules WHERE id = ?", (rule_id,))


def _as_dict(row) -> dict[str, Any]:
    data = dict(row)
    data["enabled"] = bool(data["enabled"])
    data["auto_confirm"] = bool(data["auto_confirm"])
    return data

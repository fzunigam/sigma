"""Rule matching engine and retroactive application to existing movements."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from sigma.db import rules as rules_db
from sigma.db.accounts import apply_balance_change, require_account
from sigma.db.connection import connect, now, transaction
from sigma.db.errors import ValidationError
from sigma.db.movements import balance_delta
from sigma.db.schema import new_id
from sigma.db.transfers import _transfer_deltas
from sigma.services.importer.common import fold_ascii


def matches_rule(
    rule: dict[str, Any],
    *,
    raw_description: str,
    description: str = "",
    account_id: str | None = None,
    kind: str | None = None,
) -> bool:
    """Return True if ``rule`` matches the given movement attributes."""
    if rule.get("account_id") and account_id and rule["account_id"] != account_id:
        return False
    if rule.get("kind_filter") and kind and rule["kind_filter"] != kind:
        return False

    field = rule.get("match_field") or "raw_description"
    target = (raw_description or description) if field == "raw_description" else (
        description or raw_description
    )
    pattern = rule["match_value"]
    match_type = rule["match_type"]

    if match_type == "regex":
        try:
            return re.search(pattern, target, re.IGNORECASE) is not None
        except re.error:
            return False

    haystack = fold_ascii(target)
    needle = fold_ascii(pattern)
    if not needle:
        return False

    if match_type == "contains":
        return needle in haystack
    if match_type == "starts_with":
        return haystack.startswith(needle)
    if match_type == "exact":
        return haystack == needle
    return False


def evaluate_rules(
    rules: list[dict[str, Any]],
    *,
    raw_description: str,
    description: str = "",
    account_id: str | None = None,
    kind: str | None = None,
) -> dict[str, Any] | None:
    """Return the highest-priority enabled rule matching the candidate, or None."""
    for rule in rules:
        if not rule.get("enabled", True):
            continue
        if matches_rule(
            rule,
            raw_description=raw_description,
            description=description,
            account_id=account_id,
            kind=kind,
        ):
            return rule
    return None


def find_matching_movements(
    db_path: Path,
    rule_spec: dict[str, Any],
    *,
    limit: int = 20,
) -> dict[str, Any]:
    """Preview which existing non-deleted movements match ``rule_spec``."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT m.id, m.kind, m.amount, m.description, m.raw_description,"
            " m.account_id, a.name AS account_name, m.date,"
            " m.category_id, c.name AS category_name, m.review_status,"
            " m.to_claim, m.claim_id"
            " FROM movements m"
            " JOIN accounts a ON a.id = m.account_id"
            " LEFT JOIN categories c ON c.id = m.category_id"
            " WHERE m.deleted_at IS NULL"
            " ORDER BY m.date DESC, m.created_at DESC"
        ).fetchall()

    matched: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        if matches_rule(
            rule_spec,
            raw_description=item["raw_description"],
            description=item["description"],
            account_id=item["account_id"],
            kind=item["kind"],
        ):
            matched.append(item)

    return {
        "count": len(matched),
        "sample": matched[:limit],
    }


def apply_rule_retroactively(db_path: Path, rule_id: str) -> dict[str, int]:
    """Apply an existing rule to all matching non-deleted movements.

    Updates description, category and/or review status. If the rule sets
    ``set_transfer_account_id``, converts matching movements into transfers
    between the movement's account and the target account, preserving balances.
    """
    rule = rules_db.get_rule(db_path, rule_id)
    matches = find_matching_movements(db_path, rule, limit=100_000)["sample"]
    if not matches:
        return {"updated": 0, "converted_to_transfers": 0}

    set_desc = rule["set_description"]
    set_cat = rule["set_category_id"]
    set_transfer_acc = rule["set_transfer_account_id"]
    auto_confirm = bool(rule["auto_confirm"])

    target_acc = require_account(db_path, set_transfer_acc) if set_transfer_acc else None

    updated = 0
    converted = 0

    with transaction(db_path) as conn:
        for mov in matches:
            if target_acc is not None:
                if mov["account_id"] == target_acc["id"]:
                    continue
                if mov["to_claim"] or mov["claim_id"]:
                    continue  # it is to be paid back: turning it into a transfer would lose it
                src_row = conn.execute(
                    "SELECT id, kind FROM accounts WHERE id = ?", (mov["account_id"],)
                ).fetchone()
                if src_row is None:
                    continue

                # Determine transfer direction:
                # expense on account A -> transfer FROM A TO target
                # income on account A  -> transfer FROM target TO A
                if mov["kind"] == "expense":
                    from_id, to_id = mov["account_id"], target_acc["id"]
                    from_kind, to_kind = src_row["kind"], target_acc["kind"]
                else:
                    from_id, to_id = target_acc["id"], mov["account_id"]
                    from_kind, to_kind = target_acc["kind"], src_row["kind"]

                if from_kind == "credit":
                    # Transfers cannot originate from a credit card; skip conversion safely.
                    continue

                # Reverse original movement balance effect, soft-delete movement,
                # and create transfer with its exact balance effect.
                old_delta = balance_delta(mov["kind"], src_row["kind"], mov["amount"])
                apply_balance_change(conn, mov["account_id"], -old_delta)

                full_mov = conn.execute(
                    "SELECT import_batch_id, import_hash, notes, review_status FROM movements"
                    " WHERE id = ?",
                    (mov["id"],),
                ).fetchone()
                conn.execute(
                    "UPDATE movements SET deleted_at = ? WHERE id = ?", (now(), mov["id"])
                )
                transfer_id = new_id()
                new_status = "confirmed" if auto_confirm else full_mov["review_status"]
                conn.execute(
                    "INSERT INTO transfers"
                    " (id, from_account, to_account, amount, description, notes,"
                    "  review_status, date, created_at, import_batch_id, import_hash)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        transfer_id,
                        from_id,
                        to_id,
                        mov["amount"],
                        set_desc or mov["description"],
                        full_mov["notes"],
                        new_status,
                        mov["date"],
                        now(),
                        full_mov["import_batch_id"],
                        full_mov["import_hash"],
                    ),
                )
                from_delta, to_delta = _transfer_deltas(to_kind, mov["amount"])
                apply_balance_change(conn, from_id, from_delta)
                apply_balance_change(conn, to_id, to_delta)
                converted += 1
                continue

            # Regular movement update
            clauses: list[str] = []
            params: list[Any] = []
            if set_desc:
                clauses.append("description = ?")
                params.append(set_desc)
            if set_cat:
                clauses.append("category_id = ?")
                params.append(set_cat)
            if auto_confirm:
                clauses.append("review_status = 'confirmed'")
                clauses.append("pending = 0")
            if clauses:
                params.append(mov["id"])
                conn.execute(f"UPDATE movements SET {', '.join(clauses)} WHERE id = ?", params)
                updated += 1

    return {"updated": updated, "converted_to_transfers": converted}


def test_rule_draft(
    db_path: Path,
    rule_spec: dict[str, Any],
    *,
    sample_text: str | None = None,
) -> dict[str, Any]:
    """Test a rule specification live against existing movements and an optional sample string."""
    if rule_spec.get("match_type") == "regex":
        try:
            re.compile(rule_spec.get("match_value", ""), re.IGNORECASE)
        except re.error as exc:
            raise ValidationError(f"La expresión regular no es válida: {exc}") from exc

    result = find_matching_movements(db_path, rule_spec, limit=10)
    if sample_text is not None:
        result["sample_matched"] = matches_rule(
            rule_spec,
            raw_description=sample_text,
            description=sample_text,
            account_id=rule_spec.get("account_id"),
            kind=rule_spec.get("kind_filter"),
        )
    return result

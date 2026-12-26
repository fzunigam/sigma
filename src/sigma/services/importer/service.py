"""Import orchestration: hashing, deduplication, manual matching, preview and commit."""

from __future__ import annotations

import datetime as dt
import hashlib
from collections import defaultdict
from pathlib import Path
from typing import Any

from sigma.db import accounts as accounts_db
from sigma.db import imports as imports_db
from sigma.db import rules as rules_db
from sigma.db.accounts import apply_balance_change, require_account
from sigma.db.connection import connect, now, transaction
from sigma.db.errors import ValidationError
from sigma.db.movements import balance_delta, clean_description
from sigma.db.schema import new_id
from sigma.db.transfers import _transfer_deltas
from sigma.services import rules_engine, transfer_matcher
from sigma.services.importer import CsvMapping, parse_statement
from sigma.services.importer.common import fold_ascii

MANUAL_MATCH_WINDOW_DAYS = 3


def compute_import_hash(
    account_id: str,
    date: str,
    kind: str,
    amount: int,
    raw_description: str,
    occurrence_index: int,
) -> str:
    """Deterministic hash for deduplicating overlapping statements.

    Includes ``occurrence_index`` within the same day so two genuine identical
    purchases on the same day (e.g. two bus fares) keep distinct hashes, while
    re-importing the same statement produces the exact same sequence of hashes.
    """
    normalized = fold_ascii(raw_description)
    payload = f"{account_id}|{date}|{kind}|{amount}|{normalized}|{occurrence_index}"
    return hashlib.sha256(payload.encode()).hexdigest()[:32]


def suggest_account(db_path: Path, source: str) -> str | None:
    """Pick the most likely active account for a detected statement source."""
    all_accounts = accounts_db.list_accounts(db_path)
    if not all_accounts:
        return None

    # 1. Exact institution match
    for acc in all_accounts:
        if acc.get("institution") == source:
            return acc["id"]

    # 2. Heuristic match by name & kind
    if source == "santander_tc":
        credits = [a for a in all_accounts if a["kind"] == "credit"]
        for acc in credits:
            folded = fold_ascii(acc["name"])
            if "santander" in folded or "worldmember" in folded:
                return acc["id"]
        if len(credits) == 1:
            return credits[0]["id"]
    elif source == "santander_cta_cte":
        debits = [a for a in all_accounts if a["kind"] == "debit"]
        for acc in debits:
            if "santander" in fold_ascii(acc["name"]):
                return acc["id"]
    elif source == "bancoestado_cuentarut":
        debits = [a for a in all_accounts if a["kind"] == "debit"]
        for acc in debits:
            folded = fold_ascii(acc["name"])
            if "rut" in folded or "bancoestado" in folded or "estado" in folded:
                return acc["id"]

    return all_accounts[0]["id"] if len(all_accounts) == 1 else None


def suggest_payer(db_path: Path, card: dict[str, Any], source: str) -> str | None:
    """Pick the account a card is most likely paid from, or None if it is anyone's guess.

    The account behind the latest payment to this card wins, so the choice made
    in one import is already there in the next one.
    """
    if card["kind"] != "credit":
        return None
    debits = [a for a in accounts_db.list_accounts(db_path) if a["kind"] == "debit"]
    debit_ids = {a["id"] for a in debits}
    with connect(db_path) as conn:
        previous = conn.execute(
            "SELECT from_account FROM transfers WHERE to_account = ? AND deleted_at IS NULL"
            " ORDER BY date DESC, created_at DESC",
            (card["id"],),
        ).fetchall()
    for row in previous:
        if row["from_account"] in debit_ids:
            return row["from_account"]

    if source == "santander_tc":
        same_bank = [
            a
            for a in debits
            if a.get("institution") == "santander_cta_cte" or "santander" in fold_ascii(a["name"])
        ]
        if len(same_bank) == 1:
            return same_bank[0]["id"]
    return debits[0]["id"] if len(debits) == 1 else None


def _existing_hashes(db_path: Path) -> set[str]:
    with connect(db_path) as conn:
        mov_hashes = {
            r["import_hash"]
            for r in conn.execute(
                "SELECT import_hash FROM movements"
                " WHERE import_hash IS NOT NULL AND deleted_at IS NULL"
            )
        }
        trf_hashes = {
            digest
            for r in conn.execute(
                "SELECT import_hash, secondary_import_hash FROM transfers"
                " WHERE deleted_at IS NULL"
            )
            for digest in (r["import_hash"], r["secondary_import_hash"])
            if digest is not None
        }
    return mov_hashes | trf_hashes


def _manual_movements_for_account(db_path: Path, account_id: str) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, kind, amount, description, date"
            " FROM movements"
            " WHERE account_id = ? AND import_hash IS NULL AND deleted_at IS NULL",
            (account_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def _find_manual_match(
    manual_rows: list[dict[str, Any]],
    used_manual_ids: set[str],
    *,
    kind: str,
    amount: int,
    date_iso: str,
) -> dict[str, Any] | None:
    target_date = dt.date.fromisoformat(date_iso)
    best: tuple[int, dict[str, Any]] | None = None
    for candidate in manual_rows:
        if candidate["id"] in used_manual_ids:
            continue
        if candidate["kind"] != kind or candidate["amount"] != amount:
            continue
        try:
            cand_date = dt.date.fromisoformat(candidate["date"])
        except ValueError:
            continue
        diff = abs((target_date - cand_date).days)
        if diff <= MANUAL_MATCH_WINDOW_DAYS and (best is None or diff < best[0]):
            best = (diff, candidate)
    return best[1] if best else None


def preview_import(
    db_path: Path,
    content: bytes,
    filename: str,
    *,
    account_id: str | None = None,
    csv_mapping: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Parse a statement, evaluate active rules and detect duplicates without writing."""
    mapping_obj = CsvMapping.from_dict(csv_mapping) if csv_mapping else None
    stmt = parse_statement(content, filename, csv_mapping=mapping_obj)

    resolved_account = account_id or suggest_account(db_path, stmt.source)
    account_row = require_account(db_path, resolved_account) if resolved_account else None

    # For CSV without explicit mapping, try the saved mapping for this account.
    if stmt.source == "csv" and mapping_obj is None:
        saved = imports_db.load_csv_mapping(db_path, resolved_account)
        if saved:
            stmt = parse_statement(content, filename, csv_mapping=CsvMapping.from_dict(saved))

    active_rules = rules_db.list_rules(db_path, enabled_only=True)
    known_hashes = _existing_hashes(db_path)
    manual_rows = (
        _manual_movements_for_account(db_path, resolved_account) if resolved_account else []
    )
    used_manual_ids: set[str] = set()
    counterparts = (
        transfer_matcher.CounterpartIndex.load(db_path, account_row) if account_row else None
    )
    payer_id = suggest_payer(db_path, account_row, stmt.source) if account_row else None
    debit_names = {
        a["id"]: a["name"] for a in accounts_db.list_accounts(db_path) if a["kind"] == "debit"
    }

    occurrences: dict[tuple[str, str, int, str], int] = defaultdict(int)
    preview_rows: list[dict[str, Any]] = []
    counts = {
        "total": len(stmt.rows),
        "new": 0,
        "rule_matched": 0,
        "duplicate": 0,
        "manual_duplicate": 0,
        "card_payment": 0,
        "transfer_match": 0,
    }

    hash_account = resolved_account or "__unassigned__"

    row_hashes: list[str] = []
    for row in stmt.rows:
        key = (row.date, row.kind, row.amount, fold_ascii(row.raw_description))
        row_hashes.append(
            compute_import_hash(
                hash_account, row.date, row.kind, row.amount, row.raw_description, occurrences[key]
            )
        )
        occurrences[key] += 1
    own_hashes = frozenset(row_hashes)

    for idx, (row, imp_hash) in enumerate(zip(stmt.rows, row_hashes, strict=True)):

        matched_rule = rules_engine.evaluate_rules(
            active_rules,
            raw_description=row.raw_description,
            description=row.description,
            account_id=resolved_account,
            kind=row.kind,
        )

        description = (
            matched_rule["set_description"]
            if matched_rule and matched_rule.get("set_description")
            else row.description
        )
        category_id = matched_rule["set_category_id"] if matched_rule else None
        category_name = matched_rule["category_name"] if matched_rule else None
        category_color = matched_rule["category_color"] if matched_rule else None
        transfer_account_id = matched_rule["set_transfer_account_id"] if matched_rule else None
        transfer_account_name = matched_rule["transfer_account_name"] if matched_rule else None
        auto_confirm = bool(matched_rule["auto_confirm"]) if matched_rule else False

        manual_match: dict[str, Any] | None = None
        transfer_match: dict[str, Any] | None = None
        if imp_hash in known_hashes:
            status = "duplicate"
            default_action = "skip"
            counts["duplicate"] += 1
        else:
            manual_match = _find_manual_match(
                manual_rows,
                used_manual_ids,
                kind=row.kind,
                amount=row.amount,
                date_iso=row.date,
            )
            if manual_match is None and counterparts is not None:
                transfer_match = counterparts.find(
                    kind=row.kind,
                    amount=row.amount,
                    date=row.date,
                    text=f"{row.raw_description} {row.description}",
                    card_payment=row.is_card_payment,
                    own_hashes=own_hashes,
                )

            if manual_match is not None:
                used_manual_ids.add(manual_match["id"])
                status = "manual_duplicate"
                default_action = "skip"
                counts["manual_duplicate"] += 1
            elif transfer_match is not None:
                status = "transfer_match"
                sure = transfer_match["confidence"] == "high"
                default_action = "link_transfer" if sure else "import"
                counts["transfer_match"] += 1
            elif row.is_card_payment:
                status = "card_payment"
                # Paying the card is money moved from one of the user's own accounts.
                # A rule that names the account wins over the guess; without a known
                # origin the row would enter as income, which it is not.
                if transfer_account_id not in debit_names:
                    transfer_account_id = payer_id
                    transfer_account_name = debit_names.get(payer_id or "")
                default_action = "import" if transfer_account_id in debit_names else "skip"
                counts["card_payment"] += 1
            elif matched_rule is not None:
                status = "rule_matched"
                default_action = "import"
                counts["rule_matched"] += 1
            else:
                status = "new"
                default_action = "import"
                counts["new"] += 1

        preview_rows.append(
            {
                "index": idx,
                "date": row.date,
                "kind": row.kind,
                "amount": row.amount,
                "raw_description": row.raw_description,
                "description": description,
                "custom_description": matched_rule["set_description"] or None
                if matched_rule
                else None,
                "balance": row.balance,
                "reference": row.reference,
                "source_amount": row.source_amount,
                "is_card_payment": row.is_card_payment,
                "import_hash": imp_hash,
                "status": status,
                "action": default_action,
                "category_id": category_id,
                "category_name": category_name,
                "category_color": category_color,
                "transfer_account_id": transfer_account_id,
                "transfer_account_name": transfer_account_name,
                "auto_confirm": auto_confirm,
                "rule_id": matched_rule["id"] if matched_rule else None,
                "rule_name": matched_rule["name"] if matched_rule else None,
                "manual_match": manual_match,
                "transfer_match": transfer_match,
            }
        )

    return {
        "source": stmt.source,
        "source_label": stmt.source_label,
        "filename": stmt.filename,
        "suggested_account_id": resolved_account,
        "payment_account_id": payer_id,
        "period_start": stmt.period_start,
        "period_end": stmt.period_end,
        "statement_end_date": stmt.statement_end_date,
        "statement_balance": stmt.statement_balance,
        "credit_limit": stmt.credit_limit,
        "warnings": stmt.warnings,
        "counts": counts,
        "rows": preview_rows,
        "csv_headers": stmt.csv_headers,
        "csv_sample_rows": stmt.csv_sample_rows,
        "csv_delimiter": stmt.csv_delimiter,
        "suggested_mapping": stmt.suggested_mapping,
    }


def commit_import(
    db_path: Path,
    *,
    account_id: str,
    source: str,
    filename: str,
    rows: list[dict[str, Any]],
    statement_end_date: str | None = None,
    statement_balance: int | None = None,
    remember_institution: bool = True,
    csv_mapping: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Commit the user-reviewed import preview in a single atomic transaction."""
    account = require_account(db_path, account_id)

    if remember_institution and source != "csv" and not account.get("institution"):
        accounts_db.update_account(db_path, account_id, institution=source)

    if source == "csv" and csv_mapping:
        imports_db.save_csv_mapping(db_path, account_id, csv_mapping)

    known_hashes = _existing_hashes(db_path)
    batch_id = new_id()
    stamp = now()
    imported_count = 0
    skipped_count = 0
    linked_count = 0

    with transaction(db_path) as conn:
        conn.execute(
            "INSERT INTO import_batches"
            " (id, source, account_id, filename, statement_end_date, statement_balance,"
            "  total_rows, imported_count, skipped_count, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?)",
            (
                batch_id,
                source,
                account_id,
                filename,
                statement_end_date,
                statement_balance,
                len(rows),
                stamp,
            ),
        )

        # Recompute hashes bound to the chosen account_id in case the user switched account.
        occurrences: dict[tuple[str, str, int, str], int] = defaultdict(int)

        for row in rows:
            date_iso = str(row["date"])
            kind = str(row["kind"])
            amount = int(row["amount"])
            raw_desc = str(row.get("raw_description") or row.get("description") or "").strip()
            desc = clean_description(str(row.get("description") or raw_desc))
            action = str(row.get("action") or "import")

            key = (date_iso, kind, amount, fold_ascii(raw_desc))
            occ_idx = occurrences[key]
            occurrences[key] += 1
            imp_hash = compute_import_hash(account_id, date_iso, kind, amount, raw_desc, occ_idx)

            if action == "skip":
                skipped_count += 1
                continue

            if imp_hash in known_hashes:
                skipped_count += 1
                continue

            if action == "link_manual":
                manual_id = row.get("manual_movement_id")
                if not manual_id:
                    raise ValidationError("Falta indicar el movimiento manual a vincular.")
                conn.execute(
                    "UPDATE movements SET import_hash = ? WHERE id = ? AND deleted_at IS NULL",
                    (imp_hash, manual_id),
                )
                known_hashes.add(imp_hash)
                linked_count += 1
                skipped_count += 1
                continue

            if action == "link_transfer":
                linked = transfer_matcher.link_row(
                    conn,
                    account=account,
                    kind=kind,
                    amount=amount,
                    date=date_iso,
                    description=desc,
                    import_hash=imp_hash,
                    counterpart_type=str(row.get("counterpart_type") or ""),
                    counterpart_id=str(row.get("counterpart_id") or ""),
                )
                if linked:
                    known_hashes.add(imp_hash)
                    linked_count += 1
                    continue
                # The other half changed since the preview: take the row as an
                # ordinary one rather than losing it.

            # action == "import"
            auto_confirm = bool(row.get("auto_confirm", False))
            review_status = "confirmed" if auto_confirm else "to_review"
            pending_flag = 0 if auto_confirm else 1
            transfer_acc_id = row.get("transfer_account_id") or None
            to_claim = bool(row.get("to_claim", False))

            if transfer_acc_id and transfer_acc_id != account_id:
                target = conn.execute(
                    "SELECT id, kind FROM accounts WHERE id = ? AND deleted_at IS NULL",
                    (transfer_acc_id,),
                ).fetchone()
                if target is not None:
                    if kind == "expense":
                        from_id, to_id = account_id, target["id"]
                        from_kind, to_kind = account["kind"], target["kind"]
                    else:
                        from_id, to_id = target["id"], account_id
                        from_kind, to_kind = target["kind"], account["kind"]

                    if from_kind != "credit":
                        if to_claim:
                            raise ValidationError(
                                f"'{desc}' es un traspaso entre tus cuentas y no se puede rendir. "
                                "Quítale la marca de rendir y vuelve a importar."
                            )
                        transfer_id = new_id()
                        conn.execute(
                            "INSERT INTO transfers"
                            " (id, from_account, to_account, amount, description, notes,"
                            "  review_status, date, created_at, import_batch_id, import_hash)"
                            " VALUES (?, ?, ?, ?, ?, '', ?, ?, ?, ?, ?)",
                            (
                                transfer_id,
                                from_id,
                                to_id,
                                amount,
                                desc,
                                review_status,
                                date_iso,
                                stamp,
                                batch_id,
                                imp_hash,
                            ),
                        )
                        from_delta, to_delta = _transfer_deltas(to_kind, amount)
                        apply_balance_change(conn, from_id, from_delta)
                        apply_balance_change(conn, to_id, to_delta)
                        known_hashes.add(imp_hash)
                        imported_count += 1
                        continue

            category_id = row.get("category_id") or None
            movement_id = new_id()
            conn.execute(
                "INSERT INTO movements"
                " (id, kind, amount, description, raw_description, account_id, date, pending,"
                "  review_status, category_id, notes, created_at, import_batch_id, import_hash,"
                "  to_claim)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?)",
                (
                    movement_id,
                    kind,
                    amount,
                    desc,
                    raw_desc,
                    account_id,
                    date_iso,
                    pending_flag,
                    review_status,
                    category_id,
                    stamp,
                    batch_id,
                    imp_hash,
                    int(to_claim),
                ),
            )
            apply_balance_change(conn, account_id, balance_delta(kind, account["kind"], amount))
            known_hashes.add(imp_hash)
            imported_count += 1

        conn.execute(
            "UPDATE import_batches SET imported_count = ?, skipped_count = ? WHERE id = ?",
            (imported_count, skipped_count, batch_id),
        )

    batch = imports_db.get_batch(db_path, batch_id)
    batch["linked_count"] = linked_count
    return batch

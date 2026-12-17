from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sigma.api import app
from sigma.db import accounts, categories, movements, rules
from sigma.db import imports as imports_db
from sigma.db.errors import ValidationError
from sigma.services.importer import parse_statement
from sigma.services.importer import service as import_service
from tests.fixtures.statements import build_santander_cta_cte_xlsx, build_santander_tc_pdf


def test_santander_cta_cte_parses_rows_metadata_and_year_rollover():
    data = build_santander_cta_cte_xlsx()
    stmt = parse_statement(data, "cartola-santander.xlsx")

    assert stmt.source == "santander_cta_cte"
    assert stmt.period_start == "2025-12-20"
    assert stmt.period_end == "2026-01-15"
    assert stmt.statement_end_date == "2026-01-15"
    assert stmt.statement_balance == 842_500

    # Must stop before Resumen de Comisiones (5 rows, NOT 6)
    assert len(stmt.rows) == 5

    # Dec->Jan rollover handled properly
    assert stmt.rows[0].date == "2025-12-28"
    assert stmt.rows[0].kind == "expense"
    assert stmt.rows[0].amount == 32_500
    assert stmt.rows[0].raw_description == "COMPRA QR COPEC ESTACION CENTRAL"

    # Mojibake fixed
    assert stmt.rows[1].date == "2025-12-30"
    assert stmt.rows[1].raw_description == "Traspaso Internet a T. Crédito"

    assert stmt.rows[2].date == "2026-01-02"
    assert stmt.rows[2].kind == "income"
    assert stmt.rows[2].amount == 250_000
    assert "Depósito" in stmt.rows[2].raw_description

    assert stmt.rows[3].date == "2026-01-05"
    assert "Comisión" in stmt.rows[3].raw_description
    assert "Mantención" in stmt.rows[3].raw_description


def test_santander_cta_cte_stops_at_asterisks_even_without_commission_title():
    data = build_santander_cta_cte_xlsx(
        rows=[
            ("02/01", "WEB", "COMPRA LIBRERIA", "1", 12_000, None, 100_000),
            ("****", None, "FILA RESUMEN", None, 12_000, None, None),
            ("03/01", "WEB", "NO DEBE APARECER", "2", 99_000, None, 1_000),
        ],
        include_commissions_summary=False,
    )
    stmt = parse_statement(data, "santander.xlsx")
    assert len(stmt.rows) == 1
    assert stmt.rows[0].raw_description == "COMPRA LIBRERIA"


def test_santander_tc_pdf_parses_multiple_cards_payments_foreign_and_fees():
    pdf_bytes = build_santander_tc_pdf()
    stmt = parse_statement(pdf_bytes, "estado-de-cuenta.pdf")

    assert stmt.source == "santander_tc"
    assert stmt.statement_end_date == "2026-01-15"
    assert stmt.period_start == "2025-12-16"
    assert stmt.period_end == "2026-01-15"
    assert stmt.credit_limit == 2_000_000
    assert stmt.statement_balance == 234_560

    # 3 from card 1 + 2 from card 2 + 1 non-zero monthly fee in section 3 = 6 rows
    assert len(stmt.rows) == 6

    assert stmt.rows[0].date == "2025-12-18"
    assert stmt.rows[0].kind == "expense"
    assert stmt.rows[0].amount == 45_890
    assert stmt.rows[0].raw_description == "SUPERMERCADO ALFA"

    # Installment with origin CL amount stripped into source_amount
    assert stmt.rows[1].date == "2025-12-22"
    assert stmt.rows[1].amount == 6_251
    assert stmt.rows[1].source_amount == "CL 18.753,00"
    assert stmt.rows[1].raw_description == "FARMACIA GAMMA"

    # MONTO CANCELADO flagged as card_payment
    assert stmt.rows[2].date == "2025-12-28"
    assert stmt.rows[2].kind == "income"
    assert stmt.rows[2].amount == 150_000
    assert stmt.rows[2].is_card_payment is True

    # Second card foreign currency charge
    assert stmt.rows[3].date == "2026-01-04"
    assert stmt.rows[3].kind == "expense"
    assert stmt.rows[3].amount == 22_900
    assert stmt.rows[3].source_amount == "US 23,80"
    assert stmt.rows[3].raw_description == "SERVICIO NUBE CLOUD"

    assert stmt.rows[4].date == "2026-01-09"
    assert stmt.rows[4].amount == 5_400

    # Section 3 non-zero charge (zero interest skipped)
    assert stmt.rows[5].date == "2026-01-15"
    assert stmt.rows[5].kind == "expense"
    assert stmt.rows[5].amount == 3_200
    assert "COMISION ADMINISTRACION MENSUAL" in stmt.rows[5].raw_description


def test_unsupported_extension_raises_spanish_error():
    with pytest.raises(ValidationError, match="Formato no soportado"):
        parse_statement(b"hola", "cartola.txt")


def test_import_preview_commit_dedup_manual_match_rules_and_undo(db: Path):
    accounts.create_account(
        db,
        "cta",
        "Santander Cta Cte",
        "debit",
        balance=500_000,
        institution="santander_cta_cte",
    )
    accounts.create_account(
        db,
        "tc",
        "Santander TC",
        "credit",
        balance=200_000,
        credit_limit=2_000_000,
        institution="santander_tc",
    )
    transporte = next(c["id"] for c in categories.list_categories(db) if c["name"] == "Transporte")

    # Rule 1: Copec -> Transporte + auto_confirm
    rules.create_rule(
        db,
        name="Copec",
        match_value="COPEC",
        set_description="Copec",
        set_category_id=transporte,
        auto_confirm=True,
    )
    # Rule 2: Traspaso a T. Crédito -> transfer to tc
    rules.create_rule(
        db,
        name="Pago tarjeta",
        match_value="Traspaso Internet a T. Crédito",
        set_description="Pago tarjeta",
        set_transfer_account_id="tc",
        auto_confirm=True,
    )

    # Pre-existing manual movement within ±3 days of 2026-01-10 ($93.000 Supermercado)
    manual = movements.create_movement(
        db,
        "expense",
        93_000,
        "Supermercado",
        "cta",
        date="2026-01-11",
        review_status="confirmed",
    )

    xlsx = build_santander_cta_cte_xlsx()
    preview = import_service.preview_import(db, xlsx, "cartola.xlsx")

    assert preview["suggested_account_id"] == "cta"
    assert preview["counts"]["rule_matched"] == 2
    assert preview["counts"]["manual_duplicate"] == 1
    assert preview["counts"]["new"] == 2
    assert preview["counts"]["duplicate"] == 0

    # Check manual duplicate details
    manual_row = next(r for r in preview["rows"] if r["status"] == "manual_duplicate")
    assert manual_row["manual_match"]["id"] == manual["id"]
    assert manual_row["action"] == "skip"

    # Link the manual movement instead of skipping
    commit_rows = []
    for r in preview["rows"]:
        entry = {
            "date": r["date"],
            "kind": r["kind"],
            "amount": r["amount"],
            "raw_description": r["raw_description"],
            "description": r["description"],
            "action": "link_manual" if r["status"] == "manual_duplicate" else r["action"],
            "category_id": r["category_id"],
            "transfer_account_id": r["transfer_account_id"],
            "auto_confirm": r["auto_confirm"],
            "manual_movement_id": r["manual_match"]["id"] if r["manual_match"] else None,
        }
        commit_rows.append(entry)

    cta_before = accounts.get_account(db, "cta")["balance"]
    tc_before = accounts.get_account(db, "tc")["balance"]

    batch = import_service.commit_import(
        db,
        account_id="cta",
        source=preview["source"],
        filename=preview["filename"],
        rows=commit_rows,
        statement_end_date=preview["statement_end_date"],
        statement_balance=preview["statement_balance"],
    )
    assert batch["imported_count"] == 4
    assert batch["skipped_count"] == 1
    assert batch["linked_count"] == 1

    # Net delta on cta: -32_500 (copec) - 120_000 (trf) + 250_000 (salary) - 4_500 = +93_000
    assert accounts.get_account(db, "cta")["balance"] == cta_before + 93_000
    # Debt on tc lowered by 120_000 transfer
    assert accounts.get_account(db, "tc")["balance"] == tc_before - 120_000

    # Re-importing the exact same file detects ALL 5 rows as duplicates (including linked manual)
    second_preview = import_service.preview_import(db, xlsx, "cartola.xlsx", account_id="cta")
    assert second_preview["counts"]["duplicate"] == 5
    assert second_preview["counts"]["new"] == 0

    # Undo batch restores exact balances and soft-deletes imported records, keeping manual row
    undone = imports_db.undo_batch(db, batch["id"])
    assert undone == {"removed_movements": 3, "removed_transfers": 1}
    assert accounts.get_account(db, "cta")["balance"] == cta_before
    assert accounts.get_account(db, "tc")["balance"] == tc_before
    assert movements.get_movement(db, manual["id"])["amount"] == 93_000
    assert imports_db.list_batches(db) == []


def test_identical_same_day_purchases_get_distinct_hashes(db: Path):
    accounts.create_account(db, "cta", "Cuenta", "debit", balance=100_000)
    xlsx = build_santander_cta_cte_xlsx(
        rows=[
            ("05/01", "WEB", "PASAJE METRO", "1", 800, None, 99_200),
            ("05/01", "WEB", "PASAJE METRO", "2", 800, None, 98_400),
        ],
        include_commissions_summary=False,
    )
    preview = import_service.preview_import(db, xlsx, "metro.xlsx", account_id="cta")
    assert len(preview["rows"]) == 2
    assert preview["rows"][0]["import_hash"] != preview["rows"][1]["import_hash"]
    assert preview["counts"]["new"] == 2


def test_imports_http_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SIGMA_SETTINGS_DIR", str(tmp_path / "config"))
    client = TestClient(app)
    client.post("/api/database/create", json={"path": str(tmp_path / "finanzas.db")})
    client.post(
        "/api/accounts",
        json={"id": "tc", "name": "Santander TC", "kind": "credit", "credit_limit": 2_000_000},
    )

    pdf_bytes = build_santander_tc_pdf()
    res = client.post(
        "/api/imports/preview",
        files={"file": ("estado-de-cuenta.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "santander_tc"
    assert body["suggested_account_id"] == "tc"
    assert body["counts"]["card_payment"] == 1

    commit_res = client.post(
        "/api/imports/commit",
        json={
            "account_id": "tc",
            "source": body["source"],
            "filename": body["filename"],
            "statement_end_date": body["statement_end_date"],
            "statement_balance": body["statement_balance"],
            "rows": [
                {
                    "date": r["date"],
                    "kind": r["kind"],
                    "amount": r["amount"],
                    "raw_description": r["raw_description"],
                    "description": r["description"],
                    "action": r["action"],
                }
                for r in body["rows"]
            ],
        },
    )
    assert commit_res.status_code == 201
    batch_id = commit_res.json()["id"]
    assert commit_res.json()["imported_count"] == 5  # 6 rows minus 1 card_payment skipped
    assert len(client.get("/api/imports").json()) == 1

    undo_res = client.delete(f"/api/imports/{batch_id}")
    assert undo_res.status_code == 200
    assert undo_res.json()["removed_movements"] == 5
    assert client.get("/api/imports").json() == []

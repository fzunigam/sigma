from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sigma.api import app
from sigma.db import accounts, categories, movements, rules, transfers
from sigma.db import imports as imports_db
from sigma.db.connection import connect
from sigma.db.errors import ValidationError
from sigma.services.importer import parse_statement
from sigma.services.importer import service as import_service
from sigma.services.importer.santander_tc import parse_santander_tc_text
from tests.fixtures.statements import (
    build_santander_cta_cte_xlsx,
    build_santander_tc_pdf,
    build_santander_tc_realistic_pdf,
)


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


def test_santander_tc_realistic_pdf_handles_tight_columns_stub_and_multipage():
    import io

    import pdfplumber

    pdf_bytes = build_santander_tc_realistic_pdf()

    # Verify the fixture truly reproduces the real-world 3.00 pt column gap bug
    # where pdfplumber's default x_tolerance=3 glues the date onto the description.
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        default_text = pdf.pages[0].extract_text() or ""
    assert "24/11/26CAFE ALFA" in default_text

    stmt = parse_statement(pdf_bytes, "estado-de-cuenta-worldmember.pdf")

    assert stmt.source == "santander_tc"
    assert stmt.statement_end_date == "2026-12-22"
    assert stmt.period_start == "2026-11-24"
    assert stmt.period_end == "2026-12-22"
    assert stmt.credit_limit == 1_000_000
    assert stmt.statement_balance == 320_000
    assert stmt.warnings == []

    # 3 rows page 1 (incl. payment) + 3 rows page 2 continuation + 2 card 2
    # + 1 section 2 product + 1 section 3 charge = 10 rows.
    # Page 1 payment stub ("08/01/2027 $ 320.000 ... Banco $ 320.000") and
    # section 4 installment info MUST NOT appear.
    assert len(stmt.rows) == 10
    assert all("Banco" not in r.raw_description for r in stmt.rows)

    assert [(r.date, r.kind, r.amount, r.raw_description) for r in stmt.rows] == [
        ("2026-11-24", "expense", 12_500, "CAFE ALFA"),
        ("2026-11-26", "income", 200_000, "MONTO CANCELADO"),
        ("2026-11-27", "expense", 24_100, "LIBRERIA BETA"),
        ("2026-12-01", "expense", 67_100, "SUPERMERCADO GAMMA"),
        ("2026-12-05", "expense", 3_290, "LOCAL 1"),
        ("2026-12-10", "expense", 60_000, "TIENDA DELTA"),
        ("2026-12-07", "expense", 15_000, "NUBE ALFA"),
        ("2026-12-11", "expense", 25_000, "SUSCRIPCION CLOUD"),
        ("2026-12-22", "expense", 4_990, "SEGURO PROTECCION TARJETA"),
        ("2026-12-22", "expense", 3_200, "COMISION ADMINISTRACION MENSUAL"),
    ]
    assert stmt.rows[1].is_card_payment is True
    assert stmt.rows[6].source_amount == "CL 15.000,00"
    assert stmt.rows[7].source_amount == "US 25,00"


def test_santander_tc_text_parses_glued_dates_and_warns_on_total_mismatch():
    text = "\n".join([
        "FECHA ESTADO DE CUENTA 22/12/2026",
        "1. TOTAL OPERACIONES $ 50.000",
        "MOVIMIENTOS TARJETA XXXX-1111 $ 50.000",
        "SANTIAGO 24/11/26CAFE ALFA $12.500",
        "26/11/26MONTO CANCELADO $ -100.000",
        "EMISOR CLIENTE",
        "COMPROBANTE DE PAGO",
        "08/01/2027 $ 320.000 08/01/2027 Banco $ 320.000",
    ])
    stmt = parse_santander_tc_text(text, "glued.pdf")

    assert len(stmt.rows) == 2
    assert stmt.rows[0].raw_description == "CAFE ALFA"
    assert stmt.rows[0].amount == 12_500
    assert stmt.rows[1].is_card_payment is True
    assert stmt.rows[1].amount == 100_000
    # Declared total ($ 50.000) != parsed non-payment total ($ 12.500) -> explicit warning
    assert len(stmt.warnings) == 1
    assert "$ 12.500" in stmt.warnings[0]
    assert "$ 50.000" in stmt.warnings[0]


def test_santander_tc_zero_activity_statement_does_not_hallucinate_payment_stub():
    text = "\n".join([
        "FECHA ESTADO DE CUENTA 22/12/2026",
        "1. TOTAL OPERACIONES $ 0",
        "MOVIMIENTOS TARJETA XXXX-1111 $ 0",
        "EMISOR CLIENTE",
        "COMPROBANTE DE PAGO",
        "08/01/2027 $ 0 08/01/2027 Banco $ 10.000",
    ])
    stmt = parse_santander_tc_text(text, "vacio.pdf")
    assert stmt.rows == []
    assert any("No se encontraron movimientos" in w for w in stmt.warnings)


def test_suggest_account_matches_worldmember_card_name(db: Path):
    accounts.create_account(db, "otra", "Visa Banco", "credit", credit_limit=500_000)
    accounts.create_account(db, "wm", "Worldmember", "credit", credit_limit=1_000_000)
    assert import_service.suggest_account(db, "santander_tc") == "wm"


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


def _commit(db: Path, preview: dict, account_id: str) -> dict:
    keys = (
        "date", "kind", "amount", "raw_description", "description", "action",
        "category_id", "transfer_account_id", "auto_confirm",
    )
    rows = [
        {key: row[key] for key in keys}
        | {
            "counterpart_type": (row["transfer_match"] or {}).get("type"),
            "counterpart_id": (row["transfer_match"] or {}).get("id"),
        }
        for row in preview["rows"]
    ]
    return import_service.commit_import(
        db, account_id=account_id, source=preview["source"], filename="x.pdf", rows=rows
    )


def _payment(preview: dict) -> dict:
    return next(r for r in preview["rows"] if r["is_card_payment"])


@pytest.fixture
def card_db(db: Path) -> Path:
    accounts.create_account(db, "cta", "Santander Corriente", "debit", balance=1_000_000)
    accounts.create_account(db, "rut", "CuentaRUT", "debit", balance=1_000_000)
    accounts.create_account(db, "tc", "Worldmember", "credit", credit_limit=1_000_000)
    return db


def test_card_payments_are_proposed_as_transfers_and_can_be_undone(card_db: Path):
    pdf = build_santander_tc_realistic_pdf()
    preview = import_service.preview_import(card_db, pdf, "x.pdf")
    payment = _payment(preview)
    assert preview["payment_account_id"] == "cta"
    assert (payment["status"], payment["action"]) == ("card_payment", "import")
    assert payment["transfer_account_id"] == "cta"

    batch = _commit(card_db, preview, "tc")
    assert batch["imported_count"] == 10
    # 215.180 in purchases minus the 200.000 payment, which left the checking account.
    assert accounts.get_account(card_db, "tc")["balance"] == 15_180
    assert accounts.get_account(card_db, "cta")["balance"] == 800_000

    again = import_service.preview_import(card_db, pdf, "x.pdf")
    assert again["counts"]["duplicate"] == 10

    assert imports_db.undo_batch(card_db, batch["id"])["removed_transfers"] == 1
    assert accounts.get_account(card_db, "tc")["balance"] == 0
    assert accounts.get_account(card_db, "cta")["balance"] == 1_000_000


def test_payer_is_the_last_account_used_and_unknown_when_ambiguous(card_db: Path):
    pdf = build_santander_tc_realistic_pdf()
    transfers.create_transfer(card_db, "rut", "cta", 1_000)
    movements.create_movement(card_db, "expense", 50_000, "Compra", "tc")
    transfers.create_transfer(card_db, "rut", "tc", 5_000, date="2026-10-01")
    assert import_service.preview_import(card_db, pdf, "x.pdf")["payment_account_id"] == "rut"

    accounts.create_account(card_db, "otra", "Otra tarjeta", "credit", credit_limit=1_000_000)
    accounts.update_account(card_db, "cta", name="Corriente")
    preview = import_service.preview_import(card_db, pdf, "x.pdf", account_id="otra")
    assert preview["payment_account_id"] is None
    assert _payment(preview)["action"] == "skip"


def test_payment_rule_naming_an_account_wins_over_the_suggested_payer(card_db: Path):
    rules.create_rule(
        card_db, name="Pago", match_value="MONTO CANCELADO", set_transfer_account_id="rut"
    )
    preview = import_service.preview_import(card_db, build_santander_tc_realistic_pdf(), "x.pdf")
    assert preview["payment_account_id"] == "cta"
    assert _payment(preview)["transfer_account_id"] == "rut"


def test_payment_already_entered_by_hand_is_not_added_again(card_db: Path):
    movements.create_movement(
        card_db, "income", 200_000, "Pago", "tc", date="2026-11-26"
    )
    preview = import_service.preview_import(card_db, build_santander_tc_realistic_pdf(), "x.pdf")
    assert _payment(preview)["status"] == "manual_duplicate"
    assert _payment(preview)["action"] == "skip"


def test_payment_noted_by_hand_and_seen_in_the_account_statement_counts_once(card_db: Path):
    """Manual transfer -> linked from the checking statement -> card statement arrives last."""
    movements.create_movement(card_db, "expense", 300_000, "Compra", "tc", date="2026-11-01")
    transfers.create_transfer(card_db, "cta", "tc", 200_000, date="2026-11-26")
    xlsx = build_santander_cta_cte_xlsx(
        rows=[("26/11", "WEB", "PAGO TARJETA", "1", 200_000, None, 800_000)],
        include_commissions_summary=False,
    )
    # The fixture's statement year is fixed, so place the row on the payment's date.
    account_side = import_service.preview_import(card_db, xlsx, "c.xlsx", account_id="cta")
    account_side["rows"][0]["date"] = "2026-11-26"
    manual = transfers_of(card_db)[0]
    account_side["rows"][0].update(
        action="link_transfer", transfer_match={"type": "transfer", "id": manual}
    )
    _commit(card_db, account_side, "cta")

    pdf = build_santander_tc_realistic_pdf()
    preview = import_service.preview_import(card_db, pdf, "x.pdf")
    assert _payment(preview)["action"] == "link_transfer"
    _commit(card_db, preview, "tc")
    assert transfers_of(card_db) == [manual]
    assert accounts.get_account(card_db, "cta")["balance"] == 800_000
    assert import_service.preview_import(card_db, pdf, "x.pdf")["counts"]["duplicate"] == 10


def transfers_of(db: Path) -> list[str]:
    with connect(db) as conn:
        rows = conn.execute("SELECT id FROM transfers WHERE deleted_at IS NULL").fetchall()
    return [row["id"] for row in rows]


def test_preview_offers_the_rule_name_apart_from_the_statement_name(card_db: Path):
    rules.create_rule(
        card_db, name="Super", match_value="SUPERMERCADO ALFA", set_description="Supermercado"
    )
    category = categories.create_category(card_db, "Bencina demo")
    rules.create_rule(card_db, name="Copec", match_value="COPEC", set_category_id=category["id"])
    rows = import_service.preview_import(
        card_db, build_santander_cta_cte_xlsx(), "c.xlsx", account_id="cta"
    )["rows"]
    by_name = {row["raw_description"]: row for row in rows}
    assert by_name["COMPRA SUPERMERCADO ALFA"]["custom_description"] == "Supermercado"
    # A rule that does not rename, or no rule at all, leaves the field for the person.
    renamed = [row for row in rows if row["custom_description"] is not None]
    assert len(renamed) == 1
    assert any(row["rule_name"] == "Copec" for row in rows)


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


def test_import_with_custom_name_and_claim_mark_over_http(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SIGMA_SETTINGS_DIR", str(tmp_path / "config"))
    client = TestClient(app)
    client.post("/api/database/create", json={"path": str(tmp_path / "finanzas.db")})
    for account in ("cta", "otra"):
        client.post(
            "/api/accounts",
            json={"id": account, "name": account, "kind": "debit", "balance": 100_000},
        )

    def row(raw: str, amount: int, **extra) -> dict:
        base = {"date": "2026-11-02", "kind": "expense", "amount": amount}
        return base | {"raw_description": raw, "description": raw} | extra

    def commit(*rows: dict):
        payload = {"account_id": "cta", "source": "csv", "rows": list(rows)}
        return client.post("/api/imports/commit", json=payload)

    named = row("COMPRA 001 ALFA", 5_000, description="Almuerzo", to_claim=True)
    plain = row("COMPRA 002 BETA", 3_000)
    batch = commit(named, plain)
    assert batch.status_code == 201
    items = client.get("/api/movements", params={"to_claim": True}).json()
    assert [(i["description"], i["raw_description"]) for i in items] == [
        ("Almuerzo", "COMPRA 001 ALFA")
    ]
    # The name is not part of the row's identity: the same line is still a duplicate.
    assert commit(plain, named | {"description": "Otro nombre"}).json()["imported_count"] == 0

    # A transfer cannot be claimed, and the whole import is rejected, not half done.
    bad = commit(
        row("COMPRA 003 GAMMA", 1_000),
        row("TRASPASO", 2_000, transfer_account_id="otra", to_claim=True),
    )
    assert bad.status_code == 400
    assert "no se puede rendir" in bad.json()["detail"]
    balances = {a["id"]: a["balance"] for a in client.get("/api/accounts").json()}
    assert balances == {"cta": 92_000, "otra": 100_000}

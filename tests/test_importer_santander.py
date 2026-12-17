from __future__ import annotations

import pytest

from sigma.db.errors import ValidationError
from sigma.services.importer import parse_statement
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

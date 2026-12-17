from __future__ import annotations

from sigma.services.importer import CsvMapping, parse_statement
from tests.fixtures.statements import build_bancoestado_cuentarut_xlsx


def test_bancoestado_cuentarut_normalizes_negative_charges_and_stops_at_subtotals():
    data = build_bancoestado_cuentarut_xlsx()
    stmt = parse_statement(data, "cartola-cuentarut.xlsx")

    assert stmt.source == "bancoestado_cuentarut"
    assert stmt.statement_balance == 185_300
    assert stmt.statement_end_date == "2026-01-15"
    assert len(stmt.rows) == 4

    assert stmt.rows[0].date == "2026-01-14"
    assert stmt.rows[0].kind == "expense"
    assert stmt.rows[0].amount == 18_700
    assert stmt.rows[0].raw_description == "COMPRA REDCOMPRA FARMACIA BETA"
    assert stmt.rows[0].reference == "55001"

    assert stmt.rows[2].date == "2026-01-10"
    assert stmt.rows[2].kind == "income"
    assert stmt.rows[2].amount == 150_000
    assert stmt.rows[2].raw_description == "TEF DE CUENTA PRINCIPAL"

    assert stmt.rows[3].date == "2026-01-08"
    assert stmt.rows[3].kind == "expense"
    assert stmt.rows[3].amount == 9_350


def test_generic_csv_auto_guesses_spanish_headers():
    csv_bytes = (
        "Fecha;Descripción;Cargo;Abono\n"
        "10/01/2026;CAFETERIA CENTRAL;4500;\n"
        "11/01/2026;DEVOLUCION TIENDA;;12000\n"
    ).encode()

    stmt = parse_statement(csv_bytes, "movimientos.csv")
    assert stmt.source == "csv"
    assert stmt.csv_delimiter == ";"
    assert stmt.suggested_mapping is not None
    assert len(stmt.rows) == 2
    assert stmt.rows[0].date == "2026-01-10"
    assert stmt.rows[0].kind == "expense"
    assert stmt.rows[0].amount == 4_500
    assert stmt.rows[1].kind == "income"
    assert stmt.rows[1].amount == 12_000


def test_generic_csv_with_explicit_signed_amount_mapping():
    csv_bytes = (
        b"col_a,col_b,col_c\n"
        b"2026-01-05,SUSCRIPCION MUSICA,-6990\n"
        b"2026-01-06,REEMBOLSO AMIGO,15000\n"
    )

    # Without mapping, headers are unknown so it returns sample rows + warning
    unmapped = parse_statement(csv_bytes, "otro.csv")
    assert unmapped.rows == []
    assert unmapped.csv_headers == ["col_a", "col_b", "col_c"]
    assert len(unmapped.csv_sample_rows) == 2

    # With explicit mapping, rows parse cleanly
    mapped = parse_statement(
        csv_bytes,
        "otro.csv",
        csv_mapping=CsvMapping(date_col=0, description_col=1, amount_col=2),
    )
    assert len(mapped.rows) == 2
    assert mapped.rows[0].kind == "expense"
    assert mapped.rows[0].amount == 6_990
    assert mapped.rows[1].kind == "income"
    assert mapped.rows[1].amount == 15_000

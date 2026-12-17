"""Parser for Santander Chile Cuenta Corriente statements (.xlsx)."""

from __future__ import annotations

import io
from typing import Any

import openpyxl

from sigma.db.errors import ValidationError
from sigma.services.importer.common import (
    clean_text,
    fold_ascii,
    parse_clp,
    parse_day_month,
    parse_full_date,
)
from sigma.services.importer.models import ParsedRow, ParsedStatement


def _find_sheet(wb: openpyxl.Workbook):
    for name in wb.sheetnames:
        if "cartola de cuenta" in fold_ascii(name):
            return wb[name]
    return wb.active


def matches_santander_cta_cte(wb: openpyxl.Workbook) -> bool:
    """Return True if the workbook looks like a Santander Cuenta Corriente export."""
    if any("cartola de cuenta" in fold_ascii(name) for name in wb.sheetnames):
        return True
    ws = wb.active
    for row in ws.iter_rows(min_row=1, max_row=40, values_only=True):
        joined = fold_ascii(" ".join(str(c) for c in row if c is not None))
        if "cheques y otros cargos" in joined and "depositos y otros abonos" in joined:
            return True
    return False


def _extract_metadata(rows: list[tuple[Any, ...]], header_idx: int) -> dict[str, Any]:
    period_start: str | None = None
    period_end: str | None = None
    statement_balance: int | None = None

    for row in rows[:header_idx]:
        cells = [c for c in row if c is not None and str(c).strip() != ""]
        for i, cell in enumerate(row):
            if cell is None:
                continue
            label = fold_ascii(str(cell))
            if label.startswith("desde") or label == "desde:":
                candidate = parse_full_date(cell)
                if candidate is None:
                    for nxt in row[i + 1 : i + 4]:
                        candidate = parse_full_date(nxt)
                        if candidate:
                            break
                if candidate:
                    period_start = candidate
            elif label.startswith("hasta") or label == "hasta:":
                candidate = parse_full_date(cell)
                if candidate is None:
                    for nxt in row[i + 1 : i + 4]:
                        candidate = parse_full_date(nxt)
                        if candidate:
                            break
                if candidate:
                    period_end = candidate
            elif "saldo final" in label:
                candidate_amt = parse_clp(cell)
                if candidate_amt is None:
                    for nxt in row[i + 1 : i + 5]:
                        candidate_amt = parse_clp(nxt)
                        if candidate_amt is not None:
                            break
                if candidate_amt is not None:
                    statement_balance = candidate_amt

        # Also handle combined cell like "Desde 01/12/2025 Hasta 31/12/2025"
        if len(cells) == 1:
            txt = fold_ascii(str(cells[0]))
            if "desde" in txt and "hasta" in txt:
                parts = txt.split("hasta", 1)
                period_start = period_start or parse_full_date(parts[0])
                period_end = period_end or parse_full_date(parts[1])

    return {
        "period_start": period_start,
        "period_end": period_end,
        "statement_balance": statement_balance,
    }


def _locate_header(rows: list[tuple[Any, ...]]) -> tuple[int, dict[str, int]] | None:
    for idx, row in enumerate(rows):
        folded = [fold_ascii(str(c)) if c is not None else "" for c in row]
        col_map: dict[str, int] = {}
        for col_i, val in enumerate(folded):
            if not val:
                continue
            if val == "fecha" and "date" not in col_map:
                col_map["date"] = col_i
            elif "descripcion" in val and "description" not in col_map:
                col_map["description"] = col_i
            elif ("cargo" in val or "cheques" in val) and "debit" not in col_map:
                col_map["debit"] = col_i
            elif ("abono" in val or "deposito" in val) and "credit" not in col_map:
                col_map["credit"] = col_i
            elif val == "saldo" and "balance" not in col_map:
                col_map["balance"] = col_i
            elif ("documento" in val or "docto" in val) and "reference" not in col_map:
                col_map["reference"] = col_i
        if {"date", "description", "debit", "credit"} <= col_map.keys():
            return idx, col_map
    return None


def parse_santander_cta_cte(content: bytes, filename: str) -> ParsedStatement:
    """Parse a Santander Cuenta Corriente ``.xlsx`` export."""
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    try:
        ws = _find_sheet(wb)
        all_rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()

    located = _locate_header(all_rows)
    if located is None:
        raise ValidationError(
            "No se encontró el encabezado esperado de Santander Cuenta Corriente "
            "(FECHA, DESCRIPCIÓN, CARGOS, ABONOS)."
        )

    header_idx, cols = located
    meta = _extract_metadata(all_rows, header_idx)
    period_start = meta["period_start"]
    period_end = meta["period_end"]
    statement_balance = meta["statement_balance"]

    parsed_rows: list[ParsedRow] = []
    warnings: list[str] = []

    for row in all_rows[header_idx + 1 :]:
        # Stop before the summary / commissions footer so commissions aren't duplicated.
        row_text = fold_ascii(" ".join(str(c) for c in row if c is not None))
        if not row_text:
            continue
        if "resumen de comisiones" in row_text or "****" in row_text:
            break

        raw_date = row[cols["date"]] if cols["date"] < len(row) else None
        raw_desc = row[cols["description"]] if cols["description"] < len(row) else None
        raw_debit = row[cols["debit"]] if cols["debit"] < len(row) else None
        raw_credit = row[cols["credit"]] if cols["credit"] < len(row) else None
        raw_balance = (
            row[cols["balance"]]
            if "balance" in cols and cols["balance"] < len(row)
            else None
        )
        raw_ref = (
            row[cols["reference"]]
            if "reference" in cols and cols["reference"] < len(row)
            else None
        )

        # Also check for Saldo final appearing after the table if not found in header
        if "saldo final" in row_text and statement_balance is None:
            for c in reversed(row):
                val = parse_clp(c)
                if val is not None:
                    statement_balance = val
                    break
            continue

        iso_date = parse_day_month(raw_date, period_start, period_end)
        desc = clean_text(raw_desc)
        debit = parse_clp(raw_debit)
        credit = parse_clp(raw_credit)
        balance = parse_clp(raw_balance)
        reference = clean_text(raw_ref)

        if not iso_date or not desc:
            continue

        if debit and debit != 0:
            kind = "expense"
            amount = abs(debit)
        elif credit and credit != 0:
            kind = "income"
            amount = abs(credit)
        else:
            continue

        parsed_rows.append(
            ParsedRow(
                date=iso_date,
                kind=kind,
                amount=amount,
                raw_description=desc,
                balance=balance,
                reference=reference,
            )
        )

    if statement_balance is None and parsed_rows and parsed_rows[-1].balance is not None:
        statement_balance = parsed_rows[-1].balance

    end_date = period_end or (max((r.date for r in parsed_rows), default=None))
    if not parsed_rows:
        warnings.append("No se encontraron movimientos en la cartola.")

    return ParsedStatement(
        source="santander_cta_cte",
        filename=filename,
        rows=parsed_rows,
        period_start=period_start,
        period_end=period_end,
        statement_end_date=end_date,
        statement_balance=statement_balance,
        warnings=warnings,
    )

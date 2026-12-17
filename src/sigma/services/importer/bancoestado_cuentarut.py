"""Parser for BancoEstado CuentaRUT statements (.xlsx)."""

from __future__ import annotations

import io
from typing import Any

import openpyxl

from sigma.db.errors import ValidationError
from sigma.services.importer.common import clean_text, fold_ascii, parse_clp, parse_full_date
from sigma.services.importer.models import ParsedRow, ParsedStatement


def matches_bancoestado_cuentarut(wb: openpyxl.Workbook) -> bool:
    """Return True if the workbook looks like a BancoEstado CuentaRUT export."""
    ws = wb.active
    for row in ws.iter_rows(min_row=1, max_row=40, values_only=True):
        joined = fold_ascii(" ".join(str(c) for c in row if c is not None))
        if "bancoestado" in joined or "cuentarut" in joined or "cuenta rut" in joined:
            return True
        if "cheques / cargos" in joined and "depositos / abonos" in joined:
            return True
    return False


def _locate_header(rows: list[tuple[Any, ...]]) -> tuple[int, dict[str, int]] | None:
    for idx, row in enumerate(rows):
        folded = [fold_ascii(str(c)) if c is not None else "" for c in row]
        col_map: dict[str, int] = {}
        for col_i, val in enumerate(folded):
            if not val:
                continue
            if val == "fecha" and "date" not in col_map:
                col_map["date"] = col_i
            elif "operacion" in val and "reference" not in col_map:
                col_map["reference"] = col_i
            elif "descripcion" in val and "description" not in col_map:
                col_map["description"] = col_i
            elif ("cargo" in val or "cheques" in val) and "debit" not in col_map:
                col_map["debit"] = col_i
            elif ("abono" in val or "deposito" in val) and "credit" not in col_map:
                col_map["credit"] = col_i
            elif "saldo" in val and "balance" not in col_map:
                col_map["balance"] = col_i
        if {"date", "description", "debit", "credit"} <= col_map.keys():
            return idx, col_map
    return None


def _extract_metadata(rows: list[tuple[Any, ...]], header_idx: int) -> dict[str, Any]:
    available_balance: int | None = None
    accounting_balance: int | None = None
    report_date: str | None = None

    for row in rows[:header_idx]:
        for i, cell in enumerate(row):
            if cell is None:
                continue
            label = fold_ascii(str(cell))
            if "saldo disponible" in label:
                val = parse_clp(cell)
                if val is None:
                    for nxt in row[i + 1 : i + 5]:
                        val = parse_clp(nxt)
                        if val is not None:
                            break
                if val is not None:
                    available_balance = val
            elif "saldo contable" in label:
                val = parse_clp(cell)
                if val is None:
                    for nxt in row[i + 1 : i + 5]:
                        val = parse_clp(nxt)
                        if val is not None:
                            break
                if val is not None:
                    accounting_balance = val
            elif "fecha" in label and report_date is None:
                dt_val = parse_full_date(cell)
                if dt_val is None:
                    for nxt in row[i + 1 : i + 4]:
                        dt_val = parse_full_date(nxt)
                        if dt_val:
                            break
                if dt_val:
                    report_date = dt_val

    return {
        "statement_balance": (
            available_balance if available_balance is not None else accounting_balance
        ),
        "report_date": report_date,
    }


def parse_bancoestado_cuentarut(content: bytes, filename: str) -> ParsedStatement:
    """Parse a BancoEstado CuentaRUT ``.xlsx`` export."""
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    try:
        ws = wb.active
        all_rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()

    located = _locate_header(all_rows)
    if located is None:
        raise ValidationError(
            "No se encontró el encabezado esperado de BancoEstado CuentaRUT "
            "(Fecha, Descripción, Cheques / Cargos $, Depósitos / Abonos $)."
        )

    header_idx, cols = located
    meta = _extract_metadata(all_rows, header_idx)
    statement_balance = meta["statement_balance"]
    report_date = meta["report_date"]

    parsed_rows: list[ParsedRow] = []
    warnings: list[str] = []

    for row in all_rows[header_idx + 1 :]:
        row_text = fold_ascii(" ".join(str(c) for c in row if c is not None))
        if not row_text:
            continue
        if "subtotales" in row_text or row_text.startswith("notas:") or "notas:" in row_text:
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

        iso_date = parse_full_date(raw_date)
        desc = clean_text(raw_desc)
        debit = parse_clp(raw_debit)
        credit = parse_clp(raw_credit)
        balance = parse_clp(raw_balance)
        reference = clean_text(raw_ref)

        if not iso_date or not desc:
            continue

        # BancoEstado writes charges as negative numbers (e.g. -93150).
        if debit is not None and debit != 0:
            kind = "expense"
            amount = abs(debit)
        elif credit is not None and credit != 0:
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

    dates = [r.date for r in parsed_rows]
    period_start = min(dates) if dates else None
    period_end = max(dates) if dates else None
    end_date = report_date or period_end

    if statement_balance is None and parsed_rows:
        # BancoEstado statements are often reverse-chronological or chronological;
        # prefer the balance of the latest-dated row if present.
        for candidate in (parsed_rows[0], parsed_rows[-1]):
            if candidate.balance is not None:
                statement_balance = candidate.balance
                break

    if not parsed_rows:
        warnings.append("No se encontraron movimientos en la cartola.")

    return ParsedStatement(
        source="bancoestado_cuentarut",
        filename=filename,
        rows=parsed_rows,
        period_start=period_start,
        period_end=period_end,
        statement_end_date=end_date,
        statement_balance=statement_balance,
        warnings=warnings,
    )

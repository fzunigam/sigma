"""Parser for Santander Chile Tarjeta de Crédito statements (.pdf)."""

from __future__ import annotations

import io
import re

import pdfplumber

from sigma.db.errors import ValidationError
from sigma.services.importer.common import clean_text, fold_ascii, parse_clp, parse_full_date
from sigma.services.importer.models import ParsedRow, ParsedStatement

# Matches a transaction line:
#   [LUGAR optional] DD/MM/YY DESCRIPTION [ORIGIN_AMOUNT optional] $[-]NNN.NNN
# Examples:
#   SANTIAGO 03/11/25 SUPERMERCADO LIDER $ 45.890
#   05/11/25 OPENAI CHATGPT US 20,00 $ 19.450
#   LAS CONDES 10/11/25 FARMACIA CRUZ VERDE CL 18.753,00 01/03 $ 6.251
#   12/11/25 MONTO CANCELADO $ -150.000
_DATE_IN_LINE_RE = re.compile(r"\b(\d{2}/\d{2}/\d{2,4})\b")
_TRAILING_CLP_RE = re.compile(r"(?:(-)?\s*\$\s*(-?[\d.]+(?:,\d+)?))\s*$")
_ORIGIN_AMT_RE = re.compile(r"\b((?:US|USD|CL|CLP|EU|EUR)\s+[\d.,]+)\b", re.IGNORECASE)
_QUOTA_RE = re.compile(r"\b\d{2}/\d{2}\b\s*$")
_CARD_SECTION_RE = re.compile(r"movimientos\s+tarjeta\s+[\dxX*-]+", re.IGNORECASE)
_CHARGES_SECTION_RE = re.compile(
    r"(?:3\.\s*)?cargos,\s*comisiones,\s*impuestos\s+y\s+abonos", re.IGNORECASE
)
_SECTION_STOP_RE = re.compile(
    r"^(?:total\s+movimientos|total\s+cargos|resumen\s+de|informacion\s+general|"
    r"detalle\s+de\s+cuotas|4\.\s|5\.\s)",
    re.IGNORECASE,
)


def _extract_metadata(lines: list[str]) -> dict[str, str | int | None]:
    statement_end_date: str | None = None
    period_start: str | None = None
    period_end: str | None = None
    credit_limit: int | None = None
    statement_balance: int | None = None

    for idx, line in enumerate(lines):
        folded = fold_ascii(line)
        # Look in current line and next line (PDF tables often put values underneath headers).
        window = line + " " + (lines[idx + 1] if idx + 1 < len(lines) else "")

        if "fecha estado de cuenta" in folded and statement_end_date is None:
            after = line[folded.find("fecha estado de cuenta") + len("fecha estado de cuenta") :]
            statement_end_date = parse_full_date(after) or parse_full_date(window)

        if ("periodo facturado" in folded or ("desde" in folded and "hasta" in folded)) and (
            period_start is None or period_end is None
        ):
            dates = re.findall(r"\b\d{2}/\d{2}/\d{2,4}\b", window)
            if len(dates) >= 2:
                period_start = period_start or parse_full_date(dates[0])
                period_end = period_end or parse_full_date(dates[1])

        if "cupo total" in folded and credit_limit is None:
            m = re.search(r"cupo\s+total[:\s]*\$?\s*([\d.]+)", folded)
            if m:
                credit_limit = parse_clp(m.group(1))
            elif idx + 1 < len(lines):
                amounts = re.findall(r"\$\s*([\d.]+)", lines[idx + 1])
                if amounts:
                    credit_limit = parse_clp(amounts[0])

        if "cupo utilizado" in folded and statement_balance is None:
            m = re.search(r"cupo\s+utilizado[:\s]*\$?\s*(-?[\d.]+)", folded)
            if m:
                statement_balance = parse_clp(m.group(1))
            elif idx + 1 < len(lines):
                amounts = re.findall(r"\$\s*(-?[\d.]+)", lines[idx + 1])
                if len(amounts) >= 2:
                    statement_balance = parse_clp(amounts[1])
                elif amounts:
                    statement_balance = parse_clp(amounts[0])

    return {
        "statement_end_date": statement_end_date or period_end,
        "period_start": period_start,
        "period_end": period_end,
        "credit_limit": credit_limit,
        "statement_balance": statement_balance,
    }


def _parse_movement_line(line: str, fallback_date: str | None = None) -> ParsedRow | None:
    """Try to parse one card movement or monthly charge line."""
    amt_match = _TRAILING_CLP_RE.search(line)
    if not amt_match:
        return None

    prefix_minus = bool(amt_match.group(1))
    raw_num = amt_match.group(2)
    num_str = f"-{raw_num}" if prefix_minus and not raw_num.startswith("-") else raw_num
    signed_amount = parse_clp(num_str)
    if signed_amount is None or signed_amount == 0:
        return None

    before_amt = line[: amt_match.start()].strip()
    date_match = _DATE_IN_LINE_RE.search(before_amt)

    if date_match:
        iso_date = parse_full_date(date_match.group(1))
        desc_part = before_amt[date_match.end() :].strip()
    elif fallback_date:
        iso_date = fallback_date
        desc_part = before_amt
    else:
        return None

    if not iso_date:
        return None

    # Extract optional foreign/origin currency amount (e.g. "US 23,80" or "CL 18.753,00")
    source_amount = ""
    if orig := _ORIGIN_AMT_RE.search(desc_part):
        source_amount = clean_text(orig.group(1))
        desc_part = (desc_part[: orig.start()] + " " + desc_part[orig.end() :]).strip()

    # Strip trailing installment ratio if present (e.g. "01/03")
    desc_part = _QUOTA_RE.sub("", desc_part).strip()
    desc = clean_text(desc_part)
    if not desc:
        return None

    folded_desc = fold_ascii(desc)
    if folded_desc.startswith("total ") or folded_desc in ("total", "subtotal"):
        return None

    is_card_payment = "monto cancelado" in folded_desc or "pago tarjeta" in folded_desc
    if is_card_payment or signed_amount < 0:
        kind = "income"
        amount = abs(signed_amount)
    else:
        kind = "expense"
        amount = abs(signed_amount)

    return ParsedRow(
        date=iso_date,
        kind=kind,
        amount=amount,
        raw_description=desc,
        is_card_payment=is_card_payment,
        source_amount=source_amount,
    )


def parse_santander_tc_text(text: str, filename: str) -> ParsedStatement:
    """Parse extracted text from a Santander Tarjeta de Crédito PDF."""
    raw_lines = [clean_text(ln) for ln in text.splitlines()]
    lines = [ln for ln in raw_lines if ln]

    meta = _extract_metadata(lines)
    statement_end_date = meta["statement_end_date"]
    period_start = meta["period_start"]
    period_end = meta["period_end"]
    credit_limit = meta["credit_limit"]
    statement_balance = meta["statement_balance"]

    rows: list[ParsedRow] = []
    warnings: list[str] = []
    section: str | None = None  # "movements" | "charges" | None

    for line in lines:
        folded = fold_ascii(line)

        if _CARD_SECTION_RE.search(folded):
            section = "movements"
            continue
        if _CHARGES_SECTION_RE.search(folded):
            section = "charges"
            continue
        if _SECTION_STOP_RE.match(folded):
            section = None
            continue

        if section == "movements":
            row = _parse_movement_line(line)
            if row is not None:
                rows.append(row)
        elif section == "charges":
            # Monthly fees/taxes in section 3 may omit a date; fall back to statement date.
            row = _parse_movement_line(line, fallback_date=str(statement_end_date or ""))
            if row is not None:
                rows.append(row)

    # Fallback: if no explicit section header was found, scan all dated lines with $ amounts
    if not rows:
        for line in lines:
            if _DATE_IN_LINE_RE.search(line) and _TRAILING_CLP_RE.search(line):
                row = _parse_movement_line(line)
                if row is not None:
                    rows.append(row)

    if not rows:
        warnings.append("No se encontraron movimientos en el estado de cuenta PDF.")

    return ParsedStatement(
        source="santander_tc",
        filename=filename,
        rows=rows,
        period_start=str(period_start) if period_start else None,
        period_end=str(period_end) if period_end else None,
        statement_end_date=str(statement_end_date) if statement_end_date else None,
        statement_balance=int(statement_balance) if isinstance(statement_balance, int) else None,
        credit_limit=int(credit_limit) if isinstance(credit_limit, int) else None,
        warnings=warnings,
    )


def parse_santander_tc(content: bytes, filename: str) -> ParsedStatement:
    """Parse a Santander Tarjeta de Crédito ``.pdf`` statement using pdfplumber."""
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            pages_text = [page.extract_text() or "" for page in pdf.pages]
    except Exception as exc:
        raise ValidationError(
            "No se pudo leer el archivo PDF. Asegúrate de que no esté protegido con contraseña."
        ) from exc

    full_text = "\n".join(pages_text)
    if not full_text.strip():
        raise ValidationError("El archivo PDF no contiene texto legible.")
    return parse_santander_tc_text(full_text, filename)

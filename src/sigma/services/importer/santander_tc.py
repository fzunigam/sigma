"""Parser for Santander Chile Tarjeta de Crédito statements (.pdf)."""

from __future__ import annotations

import io
import re

import pdfplumber

from sigma.db.errors import ValidationError
from sigma.services.importer.common import clean_text, fold_ascii, parse_clp, parse_full_date
from sigma.services.importer.models import ParsedRow, ParsedStatement

# Santander Chile PDFs (Altiuz Reports / iText, 7pt font) place the FECHA DE OPERACIÓN
# column only 3.00 pt away from DESCRIPCIÓN. pdfplumber's default x_tolerance=3 treats
# gaps <= 3.0 pt as part of the same word and glues the date to the description
# (e.g. "03/11/25CAFE"). Intra-word gaps are ~0 pt and normal spaces are >= 1.95 pt, so
# 1.5 pt cleanly separates adjacent columns without splitting words.
_PDF_X_TOLERANCE = 1.5

# Matches a transaction line:
#   [LUGAR] DD/MM/YY DESCRIPTION [ORIGIN_AMT] [TOTAL] [QUOTA] $[-]NNN.NNN
# Examples:
#   SANTIAGO 03/11/25 SUPERMERCADO LIDER $ 45.890
#   05/11/25 OPENAI CHATGPT US 20,00 $ 19.450
#   LAS CONDES 10/11/25 FARMACIA CRUZ VERDE CL 18.753,00 01/03 $ 6.251
#   LAS CONDES 10/11/25 TIENDA ELECTRONICA $ 180.000 $ 180.000 01/03 $ 60.000
#   12/11/25 MONTO CANCELADO $ -150.000
# Do not require a trailing \b after the date so even glued text like "03/11/25CAFE"
# still parses cleanly if extracted with a coarser x_tolerance.
_DATE_IN_LINE_RE = re.compile(r"(?<!\d)(\d{2}/\d{2}/(?:\d{4}|\d{2}))(?![\d/])")
_TRAILING_CLP_RE = re.compile(r"(?:(-)?\s*\$\s*(-?\s*[\d.]+(?:,\d+)?))\s*$")
_ORIGIN_AMT_RE = re.compile(
    r"\b((?:US|USD|CL|CLP|EU|EUR|GBP|GB|BR|BRL|AR|ARS|PE|PEN|MX|MXN|"
    r"CO|COP|UY|UYU|CA|CAD|AU|AUD|CH|CHF|JP|JPY|NZ|NZD)\s+[\d.,]+)\b",
    re.IGNORECASE,
)
_GENERIC_ORIGIN_AMT_RE = re.compile(r"\s+([A-Z]{2,3}\s+[\d.]+,\d{2})\s*$")
_QUOTA_RE = re.compile(r"\b\d{1,2}/\d{1,2}\b\s*$")

_TOTAL_OPS_RE = re.compile(r"^1\.\s*total\s+operaciones\b", re.IGNORECASE)
_CARD_SECTION_RE = re.compile(
    r"^(?:\d+\.\s*)?movimientos\s+tarjeta\s+[\dxX*-]+", re.IGNORECASE
)
_PRODUCTS_SECTION_RE = re.compile(
    r"^(?:2\.\s*)?productos\s+o\s+servicios\s+voluntariamente\s+contratados\b",
    re.IGNORECASE,
)
_CHARGES_SECTION_RE = re.compile(
    r"^(?:3\.\s*)?cargos,\s*comisiones,\s*impuestos\s+y\s+abonos\b", re.IGNORECASE
)
_STUB_START_RE = re.compile(
    r"^(?:emisor\s+cliente\b|comprobante\s+de\s+pago\b)", re.IGNORECASE
)
_TABLE_RESUME_RE = re.compile(
    r"^(?:2\.\s*periodo\s+actual\b|lugar\s+de\b.*\bfecha\s+de\b)", re.IGNORECASE
)
_SECTION_STOP_RE = re.compile(
    r"^(?:total\s+movimientos|total\s+cargos|resumen\s+de|informacion\s+general|"
    r"iii\.\s*|iv\.\s*|informacion\s+de\s+pago|costos\s+por\s+atraso|"
    r"detalle\s+de\s+cuotas|4\.\s*[a-z]|5\.\s*[a-z])",
    re.IGNORECASE,
)

_SECTION_LABELS: dict[str, str] = {
    "movements": "las operaciones",
    "products": "los productos y servicios",
    "charges": "los cargos y comisiones",
}


def _format_clp(amount: int) -> str:
    sign = "-" if amount < 0 else ""
    digits = f"{abs(amount):,}".replace(",", ".")
    return f"$ {sign}{digits}"


def _extract_trailing_clp(line: str) -> int | None:
    amt_match = _TRAILING_CLP_RE.search(line)
    if not amt_match:
        return None
    prefix_minus = bool(amt_match.group(1))
    raw_num = amt_match.group(2).replace(" ", "")
    num_str = f"-{raw_num}" if prefix_minus and not raw_num.startswith("-") else raw_num
    return parse_clp(num_str)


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

        is_current_period_line = (
            "periodo facturado" in folded
            or (
                "desde" in folded
                and "hasta" in folded
                and "anterior" not in folded
                and "proximo" not in folded
            )
        )
        if is_current_period_line and (period_start is None or period_end is None):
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
            m = re.search(r"cupo\s+utilizado[:\s]*(-)?\s*\$?\s*(-?[\d.]+)", folded)
            if m:
                neg = m.group(1) and not m.group(2).startswith("-")
                statement_balance = parse_clp(f"-{m.group(2)}" if neg else m.group(2))
            elif idx + 1 < len(lines):
                raw_amounts = re.findall(r"(-)?\s*\$\s*(-?[\d.]+)", lines[idx + 1])
                amounts = [
                    f"-{num}" if sign and not num.startswith("-") else num
                    for sign, num in raw_amounts
                ]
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

    signed_amount = _extract_trailing_clp(line)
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

    # Strip trailing installment ratio if present (e.g. "01/03" or "1/6").
    desc_part = _QUOTA_RE.sub("", desc_part).strip()

    # Strip intermediate CLP columns (MONTO TOTAL A PAGAR / MONTO ORIGEN in $) on
    # installment rows so they don't leak into the merchant description.
    while extra_amt := _TRAILING_CLP_RE.search(desc_part):
        candidate = desc_part[: extra_amt.start()].strip()
        if not candidate:
            break
        desc_part = candidate

    # Extract optional foreign/origin currency amount (e.g. "US 23,80" or "CL 18.753,00").
    source_amount = ""
    if orig := _ORIGIN_AMT_RE.search(desc_part):
        source_amount = clean_text(orig.group(1))
        desc_part = (desc_part[: orig.start()] + " " + desc_part[orig.end() :]).strip()
    elif orig := _GENERIC_ORIGIN_AMT_RE.search(desc_part):
        source_amount = clean_text(orig.group(1))
        desc_part = desc_part[: orig.start()].strip()

    # Strip quota again in case it appeared before an origin column.
    desc_part = _QUOTA_RE.sub("", desc_part).strip()
    desc = clean_text(desc_part)
    if not desc or desc.startswith("$"):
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


def _check_section_totals(
    section_rows: dict[str, list[ParsedRow]],
    declared_totals: dict[str, int | None],
    card_declared_totals: list[int | None],
) -> list[str]:
    """Compare parsed net totals against the totals printed by Santander."""
    effective_declared = dict(declared_totals)
    if (
        effective_declared["movements"] is None
        and card_declared_totals
        and all(val is not None for val in card_declared_totals)
    ):
        effective_declared["movements"] = sum(
            val for val in card_declared_totals if val is not None
        )

    warnings: list[str] = []
    for key in ("movements", "products", "charges"):
        expected = effective_declared[key]
        if expected is None:
            continue
        parsed_net = sum(
            row.amount if row.kind == "expense" else -row.amount
            for row in section_rows[key]
            if not row.is_card_payment
        )
        if parsed_net != expected:
            label = _SECTION_LABELS[key]
            warnings.append(
                f"La suma de {label} leídas ({_format_clp(parsed_net)}) no coincide con "
                f"el total informado en el estado de cuenta ({_format_clp(expected)}). "
                "Revisa los movimientos antes de importar."
            )
    return warnings


def _fallback_scan(lines: list[str]) -> list[ParsedRow]:
    """Scan dated CLP lines when no Santander section header was present."""
    found: list[ParsedRow] = []
    in_ignored = False
    for line in lines:
        folded = fold_ascii(line)
        if _STUB_START_RE.match(folded) or _SECTION_STOP_RE.match(folded):
            in_ignored = True
            continue
        if _TABLE_RESUME_RE.match(folded):
            in_ignored = False
            continue
        if not in_ignored and _DATE_IN_LINE_RE.search(line) and _TRAILING_CLP_RE.search(line):
            row = _parse_movement_line(line)
            if row is not None:
                found.append(row)
    return found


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
    section_rows: dict[str, list[ParsedRow]] = {"movements": [], "products": [], "charges": []}
    declared_totals: dict[str, int | None] = {"movements": None, "products": None, "charges": None}
    card_declared_totals: list[int | None] = []
    warnings: list[str] = []

    section: str | None = None  # "movements" | "products" | "charges" | None
    paused_section: str | None = None
    saw_known_section = False

    for line in lines:
        folded = fold_ascii(line)

        if _STUB_START_RE.match(folded):
            # Bottom of page 1 prints the detachable EMISOR / CLIENTE payment stub.
            # Pause the active section so stub lines are ignored, then resume when
            # page 2 repeats the "2. PERÍODO ACTUAL" table header.
            if section is not None:
                paused_section = section
                section = None
            continue

        if _TABLE_RESUME_RE.match(folded):
            if paused_section is not None:
                section = paused_section
                paused_section = None
            continue

        if _TOTAL_OPS_RE.match(folded):
            saw_known_section = True
            declared_totals["movements"] = _extract_trailing_clp(line)
            continue

        if _SECTION_STOP_RE.match(folded):
            section = None
            paused_section = None
            continue

        if _CARD_SECTION_RE.match(folded):
            saw_known_section = True
            section = "movements"
            paused_section = None
            card_declared_totals.append(_extract_trailing_clp(line))
            continue

        if _PRODUCTS_SECTION_RE.match(folded):
            saw_known_section = True
            section = "products"
            paused_section = None
            declared_totals["products"] = _extract_trailing_clp(line)
            continue

        if _CHARGES_SECTION_RE.match(folded):
            saw_known_section = True
            section = "charges"
            paused_section = None
            declared_totals["charges"] = _extract_trailing_clp(line)
            continue

        if section == "movements":
            row = _parse_movement_line(line)
            if row is not None:
                rows.append(row)
                section_rows["movements"].append(row)
        elif section in ("products", "charges"):
            # Fees/products in sections 2 and 3 may omit a date; fall back to statement date.
            row = _parse_movement_line(line, fallback_date=str(statement_end_date or ""))
            if row is not None:
                rows.append(row)
                section_rows[section].append(row)

    # Fallback: only if no known Santander section header was found at all, scan
    # dated lines with $ amounts while still skipping payment stubs and summaries.
    if not rows and not saw_known_section:
        rows.extend(_fallback_scan(lines))

    warnings.extend(_check_section_totals(section_rows, declared_totals, card_declared_totals))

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
            pages_text = [
                page.extract_text(x_tolerance=_PDF_X_TOLERANCE) or "" for page in pdf.pages
            ]
    except Exception as exc:
        raise ValidationError(
            "No se pudo leer el archivo PDF. Asegúrate de que no esté protegido con contraseña."
        ) from exc

    full_text = "\n".join(pages_text)
    if not full_text.strip():
        raise ValidationError("El archivo PDF no contiene texto legible.")
    return parse_santander_tc_text(full_text, filename)

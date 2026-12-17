"""Generic CSV statement parser with delimiter sniffing and column mapping."""

from __future__ import annotations

import csv
import io
from typing import Any

from sigma.db.errors import ValidationError
from sigma.services.importer.common import clean_text, fold_ascii, parse_clp, parse_full_date
from sigma.services.importer.models import CsvMapping, ParsedRow, ParsedStatement


def _decode_csv(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _sniff_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:10])
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        counts = {sep: sample.count(sep) for sep in (";", ",", "\t")}
        return max(counts, key=counts.get)


def _guess_mapping(headers: list[str], delimiter: str) -> CsvMapping | None:
    folded = [fold_ascii(h) for h in headers]
    date_col = next(
        (i for i, h in enumerate(folded) if any(k in h for k in ("fecha", "date"))),
        None,
    )
    desc_col = next(
        (
            i
            for i, h in enumerate(folded)
            if any(k in h for k in ("descripcion", "glosa", "detalle", "concepto", "description"))
        ),
        None,
    )
    debit_col = next(
        (i for i, h in enumerate(folded) if any(k in h for k in ("cargo", "debito", "debit"))),
        None,
    )
    credit_col = next(
        (i for i, h in enumerate(folded) if any(k in h for k in ("abono", "credito", "credit"))),
        None,
    )
    amount_col = next(
        (i for i, h in enumerate(folded) if any(k in h for k in ("monto", "importe", "amount"))),
        None,
    )

    if date_col is None or desc_col is None:
        return None
    if debit_col is not None and credit_col is not None:
        return CsvMapping(
            date_col=date_col,
            description_col=desc_col,
            debit_col=debit_col,
            credit_col=credit_col,
            delimiter=delimiter,
        )
    if amount_col is not None:
        return CsvMapping(
            date_col=date_col,
            description_col=desc_col,
            amount_col=amount_col,
            delimiter=delimiter,
        )
    return None


def parse_csv_statement(
    content: bytes,
    filename: str,
    mapping: CsvMapping | None = None,
) -> ParsedStatement:
    """Parse a generic ``.csv`` statement using an explicit or auto-guessed mapping."""
    text = _decode_csv(content)
    if not text.strip():
        raise ValidationError("El archivo CSV está vacío.")

    delimiter = (mapping.delimiter if mapping and mapping.delimiter else "") or _sniff_delimiter(
        text
    )
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    all_rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not all_rows:
        raise ValidationError("El archivo CSV no tiene filas con datos.")

    has_header = mapping.has_header if mapping is not None else True
    headers = [clean_text(c) for c in all_rows[0]] if has_header else [
        f"Columna {i + 1}" for i in range(len(all_rows[0]))
    ]
    data_rows = all_rows[1:] if has_header else all_rows
    sample_rows = [[clean_text(c) for c in r] for r in data_rows[:5]]

    active_mapping = mapping or _guess_mapping(headers, delimiter)
    suggested: dict[str, Any] | None = active_mapping.to_dict() if active_mapping else None

    parsed_rows: list[ParsedRow] = []
    warnings: list[str] = []

    if active_mapping is None:
        warnings.append("Asigna las columnas de fecha, descripción y monto para previsualizar.")
        return ParsedStatement(
            source="csv",
            filename=filename,
            rows=[],
            warnings=warnings,
            csv_headers=headers,
            csv_sample_rows=sample_rows,
            csv_delimiter=delimiter,
            suggested_mapping=None,
        )

    date_fmt = "DMY" if active_mapping.date_format == "auto" else active_mapping.date_format
    for row in data_rows:
        if (
            active_mapping.date_col >= len(row)
            or active_mapping.description_col >= len(row)
        ):
            continue
        iso_date = parse_full_date(row[active_mapping.date_col], date_format=date_fmt)
        desc = clean_text(row[active_mapping.description_col])
        if not iso_date or not desc:
            continue

        kind: str | None = None
        amount: int | None = None
        if active_mapping.amount_col is not None and active_mapping.amount_col < len(row):
            signed = parse_clp(row[active_mapping.amount_col])
            if signed is not None and signed != 0:
                kind = "expense" if signed < 0 else "income"
                amount = abs(signed)
        else:
            debit = (
                parse_clp(row[active_mapping.debit_col])
                if active_mapping.debit_col is not None and active_mapping.debit_col < len(row)
                else None
            )
            credit = (
                parse_clp(row[active_mapping.credit_col])
                if active_mapping.credit_col is not None and active_mapping.credit_col < len(row)
                else None
            )
            if debit is not None and debit != 0:
                kind = "expense"
                amount = abs(debit)
            elif credit is not None and credit != 0:
                kind = "income"
                amount = abs(credit)

        if kind is None or amount is None:
            continue

        parsed_rows.append(
            ParsedRow(
                date=iso_date,
                kind="expense" if kind == "expense" else "income",
                amount=amount,
                raw_description=desc,
            )
        )

    dates = [r.date for r in parsed_rows]
    return ParsedStatement(
        source="csv",
        filename=filename,
        rows=parsed_rows,
        period_start=min(dates) if dates else None,
        period_end=max(dates) if dates else None,
        statement_end_date=max(dates) if dates else None,
        warnings=warnings,
        csv_headers=headers,
        csv_sample_rows=sample_rows,
        csv_delimiter=delimiter,
        suggested_mapping=suggested,
    )

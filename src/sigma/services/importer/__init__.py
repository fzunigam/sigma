"""Unified bank statement parser with automatic format & profile detection."""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl

from sigma.db.errors import ValidationError
from sigma.services.importer.bancoestado_cuentarut import (
    matches_bancoestado_cuentarut,
    parse_bancoestado_cuentarut,
)
from sigma.services.importer.csv_generic import parse_csv_statement
from sigma.services.importer.models import SOURCE_LABELS, CsvMapping, ParsedRow, ParsedStatement
from sigma.services.importer.santander_cta_cte import (
    matches_santander_cta_cte,
    parse_santander_cta_cte,
)
from sigma.services.importer.santander_tc import parse_santander_tc

__all__ = [
    "CsvMapping",
    "ParsedRow",
    "ParsedStatement",
    "SOURCE_LABELS",
    "parse_statement",
]


def parse_statement(
    content: bytes,
    filename: str,
    *,
    csv_mapping: CsvMapping | None = None,
) -> ParsedStatement:
    """Detect the statement format/profile from filename and contents, then parse it."""
    ext = Path(filename).suffix.lower()

    if ext == ".xlsx":
        return _parse_xlsx(content, filename)
    if ext == ".pdf":
        return parse_santander_tc(content, filename)
    if ext == ".csv":
        return parse_csv_statement(content, filename, mapping=csv_mapping)

    raise ValidationError(
        "Formato no soportado. Sube una cartola en .xlsx (Santander o BancoEstado), "
        ".pdf (Tarjeta de Crédito Santander) o .csv."
    )


def _parse_xlsx(content: bytes, filename: str) -> ParsedStatement:
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception as exc:
        raise ValidationError(
            "No se pudo abrir el archivo Excel. Asegúrate de que sea un .xlsx válido."
        ) from exc

    try:
        is_santander = matches_santander_cta_cte(wb)
        is_bancoestado = matches_bancoestado_cuentarut(wb)
    finally:
        wb.close()

    if is_santander:
        return parse_santander_cta_cte(content, filename)
    if is_bancoestado:
        return parse_bancoestado_cuentarut(content, filename)

    raise ValidationError(
        "No se reconoció el formato de esta planilla Excel. "
        "Actualmente se admiten cartolas de Santander Cuenta Corriente y BancoEstado CuentaRUT."
    )

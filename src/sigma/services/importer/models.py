"""Common data structures for bank statement parsers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

MovementKind = Literal["expense", "income"]

SOURCE_LABELS: dict[str, str] = {
    "santander_cta_cte": "Santander Cuenta Corriente",
    "bancoestado_cuentarut": "BancoEstado CuentaRUT",
    "santander_tc": "Santander Tarjeta de Crédito",
    "csv": "Archivo CSV",
}


@dataclass(slots=True)
class ParsedRow:
    """One normalized transaction extracted from a bank statement."""

    date: str  # YYYY-MM-DD
    kind: MovementKind
    amount: int  # Always positive integer CLP
    raw_description: str
    description: str = ""
    balance: int | None = None
    reference: str = ""
    is_card_payment: bool = False
    source_amount: str = ""

    def __post_init__(self) -> None:
        if not self.description:
            self.description = self.raw_description


@dataclass(slots=True)
class CsvMapping:
    """Column mapping for generic CSV files."""

    date_col: int
    description_col: int
    amount_col: int | None = None
    debit_col: int | None = None
    credit_col: int | None = None
    date_format: str = "auto"  # auto | DMY | YMD | MDY
    has_header: bool = True
    delimiter: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "date_col": self.date_col,
            "description_col": self.description_col,
            "amount_col": self.amount_col,
            "debit_col": self.debit_col,
            "credit_col": self.credit_col,
            "date_format": self.date_format,
            "has_header": self.has_header,
            "delimiter": self.delimiter,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CsvMapping:
        return cls(
            date_col=int(data["date_col"]),
            description_col=int(data["description_col"]),
            amount_col=int(data["amount_col"]) if data.get("amount_col") is not None else None,
            debit_col=int(data["debit_col"]) if data.get("debit_col") is not None else None,
            credit_col=int(data["credit_col"]) if data.get("credit_col") is not None else None,
            date_format=str(data.get("date_format") or "auto"),
            has_header=bool(data.get("has_header", True)),
            delimiter=str(data.get("delimiter") or ""),
        )


@dataclass(slots=True)
class ParsedStatement:
    """Normalized result returned by every bank statement parser."""

    source: str
    filename: str
    rows: list[ParsedRow] = field(default_factory=list)
    period_start: str | None = None
    period_end: str | None = None
    statement_end_date: str | None = None
    statement_balance: int | None = None
    credit_limit: int | None = None
    warnings: list[str] = field(default_factory=list)
    csv_headers: list[str] = field(default_factory=list)
    csv_sample_rows: list[list[str]] = field(default_factory=list)
    csv_delimiter: str = ","
    suggested_mapping: dict[str, Any] | None = None

    @property
    def source_label(self) -> str:
        return SOURCE_LABELS.get(self.source, self.source)

"""Shared text, date and Chilean peso parsing helpers for statement parsers."""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from typing import Any

# Common mojibake artifacts produced by Chilean bank Excel exports (e.g. Santander).
_MOJIBAKE_FIXES: tuple[tuple[str, str], ...] = (
    ("Cr?dito", "Crédito"),
    ("cr?dito", "crédito"),
    ("CR?DITO", "CRÉDITO"),
    ("D?bito", "Débito"),
    ("d?bito", "débito"),
    ("D?BITO", "DÉBITO"),
    ("Dep?sito", "Depósito"),
    ("dep?sito", "depósito"),
    ("DEP?SITO", "DEPÓSITO"),
    ("Comisi?n", "Comisión"),
    ("comisi?n", "comisión"),
    ("COMISI?N", "COMISIÓN"),
    ("Transacci?n", "Transacción"),
    ("transacci?n", "transacción"),
    ("Electr?nica", "Electrónica"),
    ("electr?nica", "electrónica"),
    ("Mantenci?n", "Mantención"),
    ("mantenci?n", "mantención"),
    ("Inter?s", "Interés"),
    ("inter?s", "interés"),
    ("Operaci?n", "Operación"),
    ("operaci?n", "operación"),
    ("N?", "N°"),
    ("n?", "n°"),
)

_MOJIBAKE_CION_RE = re.compile(r"([CcSsTt])i\?n\b")
_MOJIBAKE_CION_UPPER_RE = re.compile(r"([CST])I\?N\b")
_SPACE_RE = re.compile(r"\s+")
_DMY_FULL_RE = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b")
_YMD_RE = re.compile(r"\b(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})\b")
_DM_RE = re.compile(r"^\s*(\d{1,2})[/\-.](\d{1,2})\s*$")


def clean_text(value: Any) -> str:
    """Fix common bank encoding glitches and collapse repeated whitespace."""
    if value is None:
        return ""
    text = str(value)
    for broken, fixed in _MOJIBAKE_FIXES:
        if broken in text:
            text = text.replace(broken, fixed)
    text = _MOJIBAKE_CION_RE.sub(r"\1ión", text)
    text = _MOJIBAKE_CION_UPPER_RE.sub(r"\1IÓN", text)
    return _SPACE_RE.sub(" ", text).strip()


def fold_ascii(text: str) -> str:
    """Lowercase text with diacritics stripped, for tolerant header/rule matching."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _SPACE_RE.sub(" ", stripped).strip().lower()


def parse_clp(value: Any) -> int | None:
    """Parse a Chilean peso amount into a signed integer.

    Handles integers, floats, and strings like ``"$ 18.753"``, ``"$-120.000"``,
    ``"-$45.000"``, ``"-93150"``, ``"18.753,00"`` or ``"18753.0"``.
    Returns ``None`` for empty or non-numeric cells.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value != value:  # NaN
            return None
        return int(round(value))

    text = str(value).strip()
    if not text or text in ("-", "--", "—"):
        return None

    # Remove currency symbols and spaces.
    text = text.replace("CLP", "").replace("$", "").replace(" ", "").strip()
    if not text:
        return None

    # Parentheses indicate negative numbers in some spreadsheets: (12.000)
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()
    if text.startswith("-"):
        negative = True
        text = text[1:].strip()
    elif text.startswith("+"):
        text = text[1:].strip()

    if not text:
        return None

    # Distinguish thousands separators vs decimal separators.
    if "," in text and "." in text:
        # e.g. 18.753,00 (CL) vs 18,753.00 (US)
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        parts = text.split(",")
        if len(parts) == 2 and len(parts[1]) <= 2:
            text = f"{parts[0]}.{parts[1]}"
        else:
            text = text.replace(",", "")
    elif "." in text:
        parts = text.split(".")
        # "18.753" or "1.234.567" -> thousands separator; "18753.0" -> decimal
        if (all(len(p) == 3 for p in parts[1:]) and len(parts[0]) <= 3) or len(parts) > 2:
            text = "".join(parts)

    try:
        amount = int(round(float(text)))
    except ValueError:
        return None
    return -abs(amount) if negative else abs(amount)


def parse_full_date(value: Any, *, date_format: str = "DMY") -> str | None:
    """Parse a full date cell or string into ``YYYY-MM-DD``."""
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()

    text = str(value).strip()
    if not text:
        return None

    # ISO YYYY-MM-DD first
    if m := _YMD_RE.search(text):
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return dt.date(year, month, day).isoformat()
        except ValueError:
            return None

    if m := _DMY_FULL_RE.search(text):
        first, second, raw_year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        year = 2000 + raw_year if raw_year < 100 else raw_year
        if date_format == "MDY":
            month, day = first, second
        else:
            day, month = first, second
        try:
            return dt.date(year, month, day).isoformat()
        except ValueError:
            return None

    return None


def parse_day_month(
    value: Any,
    period_start: str | None,
    period_end: str | None,
    fallback_year: int | None = None,
) -> str | None:
    """Parse ``DD/MM`` (or full date) inferring the year from the statement period.

    Correctly handles year rollovers such as a December→January statement:
    a ``28/12`` row gets ``period_start.year`` while ``04/01`` gets ``period_end.year``.
    """
    if full := parse_full_date(value):
        return full

    text = str(value or "").strip()
    m = _DM_RE.match(text)
    if not m:
        return None
    day, month = int(m.group(1)), int(m.group(2))

    start_d = dt.date.fromisoformat(period_start) if period_start else None
    end_d = dt.date.fromisoformat(period_end) if period_end else None

    if start_d and end_d:
        if start_d.year == end_d.year:
            year = end_d.year
        else:
            # Statement spans across New Year (e.g. Dec 2025 -> Jan 2026).
            candidates = []
            for y in range(start_d.year, end_d.year + 1):
                try:
                    d = dt.date(y, month, day)
                    if start_d - dt.timedelta(days=5) <= d <= end_d + dt.timedelta(days=5):
                        candidates.append(d)
                except ValueError:
                    continue
            if candidates:
                return candidates[0].isoformat()
            year = start_d.year if month >= start_d.month else end_d.year
    elif end_d:
        year = end_d.year
    elif start_d:
        year = start_d.year
    else:
        year = fallback_year or dt.date.today().year

    try:
        return dt.date(year, month, day).isoformat()
    except ValueError:
        return None

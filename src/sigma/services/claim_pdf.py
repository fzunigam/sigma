"""A claim as a one-table PDF, to hand to whoever has to pay it back.

It carries only what that person needs: the name, the date, each movement and
the total. Accounts, categories and notes stay out, since they are private.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from fpdf.fonts import FontFace

from sigma.db import claims
from sigma.db.connection import fold
from sigma.db.errors import ValidationError

ENCODING = "cp1252"  # what the built-in PDF fonts can draw; covers Spanish
FONT = "Helvetica"
MUTED = (110, 114, 125)
INK = (24, 26, 34)
LINE = (215, 218, 226)


def _money(amount: int) -> str:
    return f"{'-' if amount < 0 else ''}${abs(amount):,}".replace(",", ".")


def _day(iso: str) -> str:
    return date.fromisoformat(iso[:10]).strftime("%d/%m/%Y")


def _text(text: str) -> str:
    """Replace what the font lacks (an emoji in a description) instead of failing."""
    return text.encode(ENCODING, "replace").decode(ENCODING)


def claim_title(claim: dict[str, Any]) -> str:
    return claim["name"] or f"Rendición del {_day(claim['date'])}"


def claim_filename(claim: dict[str, Any]) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", fold(claim["name"])).strip("-")
    return "-".join(part for part in ("rendicion", slug, claim["date"][:10]) if part) + ".pdf"


class _Document(FPDF):
    def footer(self) -> None:
        self.set_y(-15)
        self.set_font(FONT, size=8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, f"Página {self.page_no()} de {{nb}}", align="R")


def build_claim_pdf(db_path: Path, claim_id: str) -> tuple[str, bytes]:
    """The suggested file name and the PDF itself."""
    claim = claims.get_claim(db_path, claim_id)
    rows = claims.claim_movements(db_path, claim_id)
    rows.reverse()  # oldest first, the way expenses are reported
    spent = sum(row["amount"] for row in rows if row["kind"] == "expense")
    received = sum(row["amount"] for row in rows if row["kind"] == "income")

    # The total is a snapshot. If a movement was corrected afterwards the lines
    # no longer add up to it, and nobody should be handed a report like that.
    if claim["movement_count"] and (
        len(rows) != claim["movement_count"] or spent - received != claim["total"]
    ):
        raise ValidationError(
            "Los movimientos de esta rendición cambiaron después de cerrarla y ya no suman "
            f"{_money(claim['total'])}. Deshazla y vuelve a rendir para exportarla."
        )

    pdf = _Document(format="A4")
    pdf.core_fonts_encoding = ENCODING
    pdf.set_margins(20, 20)
    pdf.set_auto_page_break(True, margin=22)
    pdf.set_title(claim_title(claim))
    pdf.add_page()

    pdf.set_text_color(*INK)
    pdf.set_font(FONT, "B", 18)
    pdf.multi_cell(0, 9, _text(claim_title(claim)), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(*MUTED)
    pdf.set_font(FONT, size=10)
    pdf.cell(0, 6, f"Fecha: {_day(claim['date'])}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(6)

    pdf.set_text_color(*INK)
    pdf.set_draw_color(*LINE)
    if rows:
        with pdf.table(
            col_widths=(26, 108, 36),
            text_align=("LEFT", "LEFT", "RIGHT"),
            borders_layout="HORIZONTAL_LINES",
            line_height=5,
            padding=1.5,
            headings_style=FontFace(emphasis="BOLD", color=MUTED),
        ) as table:
            table.row(("Fecha", "Descripción", "Monto"))
            for row in rows:
                amount = row["amount"] if row["kind"] == "expense" else -row["amount"]
                table.row((_day(row["date"]), _text(row["description"]), _money(amount)))
    else:
        pdf.multi_cell(0, 6, "Sin detalle: esta rendición viene de una versión de Sigma que solo "
                             "guardaba el total.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)

    total = claim["total"]
    lines = [("Total a devolver" if total >= 0 else "Saldo a favor de quien paga", abs(total))]
    if received:
        lines = [("Gastos", spent), ("Ingresos que se descuentan", -received), *lines]
    # Never leave the total alone at the top of a page without its breakdown.
    if pdf.will_page_break(8 * len(lines)):
        pdf.add_page()
    for index, (label, amount) in enumerate(lines):
        last = index == len(lines) - 1
        pdf.set_font(FONT, "B" if last else "", 13 if last else 10)
        pdf.cell(130, 8, label, align="R")
        pdf.cell(0, 8, _money(amount), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    return claim_filename(claim), bytes(pdf.output())

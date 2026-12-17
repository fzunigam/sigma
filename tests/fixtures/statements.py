"""Builders for synthetic bank statement files (.xlsx, .pdf, .csv).

All merchants, dates, account numbers and amounts are 100% fictional.
"""

from __future__ import annotations

import io
from typing import Any

import openpyxl


def build_santander_cta_cte_xlsx(
    *,
    desde: str = "20/12/2025",
    hasta: str = "15/01/2026",
    saldo_final: int = 842_500,
    rows: list[tuple[Any, ...]] | None = None,
    include_commissions_summary: bool = True,
) -> bytes:
    """Build a synthetic Santander Cuenta Corriente .xlsx workbook."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Cartola de Cuenta"

    ws.append(["Banco Santander Chile", None, None, None, None, None, None])
    ws.append(["Cartola Cuenta Corriente", None, None, None, None, None, None])
    ws.append(["Desde:", desde, "Hasta:", hasta, None, "Saldo final:", saldo_final])
    ws.append([])
    ws.append([
        "FECHA",
        "SUCURSAL",
        "DESCRIPCIÓN",
        "N° DOCUMENTO",
        "CHEQUES Y OTROS CARGOS",
        "DEPOSITOS Y OTROS ABONOS",
        "SALDO",
    ])

    default_rows = rows if rows is not None else [
        ("28/12", "INTERNET", "COMPRA QR  COPEC   ESTACION CENTRAL", "1001", 32_500, None, 810_000),
        ("30/12", "INTERNET", "Traspaso Internet a T. Cr?dito", "1002", 120_000, None, 690_000),
        ("02/01", "OFICINA", "Dep?sito Remuneraci?n Mensual", "1003", None, 250_000, 940_000),
        ("05/01", "INTERNET", "Comisi?n Mantenci?n Cuenta", "1004", 4_500, None, 935_500),
        ("10/01", "INTERNET", "COMPRA SUPERMERCADO ALFA", "1005", 93_000, None, 842_500),
    ]
    for r in default_rows:
        ws.append(list(r))

    if include_commissions_summary:
        ws.append([])
        ws.append(["****", "Resumen de Comisiones", None, None, None, None, None])
        ws.append(["05/01", "INTERNET", "Comisi?n Mantenci?n Cuenta", "1004", 4_500, None, None])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_bancoestado_cuentarut_xlsx(
    *,
    report_date: str = "15/01/2026",
    saldo_disponible: int = 185_300,
    rows: list[tuple[Any, ...]] | None = None,
    include_footer: bool = True,
) -> bytes:
    """Build a synthetic BancoEstado CuentaRUT .xlsx workbook."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Cartola"

    ws.append(["BancoEstado - Cartola CuentaRUT"])
    ws.append(["Fecha emisión:", report_date])
    ws.append(["Saldo Disponible Cuenta $", saldo_disponible])
    ws.append(["Saldo Contable $", saldo_disponible])
    ws.append([])
    ws.append([
        "Fecha",
        "N° Operación",
        "Descripción",
        "Cheques / Cargos $",
        "Depósitos / Abonos $",
        "Saldo $",
    ])

    default_rows = rows if rows is not None else [
        ("14/01/2026", "55001", "COMPRA REDCOMPRA FARMACIA BETA", -18_700, None, 185_300),
        ("12/01/2026", "55002", "GIRO CAJERO AUTOMATICO", -40_000, None, 204_000),
        ("10/01/2026", "55003", "TEF DE CUENTA PRINCIPAL", None, 150_000, 244_000),
        ("08/01/2026", "55004", "COMPRA PANADERIA DEL BARRIO", -9_350, None, 94_000),
    ]
    for r in default_rows:
        ws.append(list(r))

    if include_footer:
        ws.append(["Subtotales $", None, None, -68_050, 150_000, None])
        ws.append(["notas: Los movimientos del día pueden estar pendientes."])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_minimal_pdf(pages: list[list[str]]) -> bytes:
    """Generate a valid minimal PDF 1.4 with one text line per entry, readable by pdfplumber."""
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    # 1: Catalog, 2: Pages, 3: Font
    add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    add_obj(b"")  # placeholder for Pages
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")

    page_ids: list[int] = []
    for lines in pages:
        stream_parts = ["BT", "/F1 10 Tf"]
        y = 780
        for line in lines:
            safe = _pdf_escape(line)
            stream_parts.append(f"1 0 0 1 40 {y} Tm ({safe}) Tj")
            y -= 14
        stream_parts.append("ET")
        stream_bytes = "\n".join(stream_parts).encode("latin-1", errors="replace")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]"
            f" /Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    trailer = f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    out.extend(trailer.encode("ascii"))
    return bytes(out)


def build_santander_tc_pdf() -> bytes:
    """Build a synthetic 2-page Santander Tarjeta de Crédito PDF statement."""
    page1 = [
        "ESTADO DE CUENTA TARJETA DE CREDITO SANTANDER",
        "FECHA ESTADO DE CUENTA 15/01/2026",
        "PERIODO FACTURADO DESDE 16/12/2025 HASTA 15/01/2026",
        "CUPO TOTAL $ 2.000.000   CUPO UTILIZADO $ 234.560",
        "1. MOVIMIENTOS TARJETA XXXX-1234",
        "SANTIAGO 18/12/25 SUPERMERCADO ALFA $ 45.890",
        "LAS CONDES 22/12/25 FARMACIA GAMMA CL 18.753,00 01/03 $ 6.251",
        "28/12/25 MONTO CANCELADO $ -150.000",
        "TOTAL MOVIMIENTOS TARJETA XXXX-1234 $ 52.141",
    ]
    page2 = [
        "2. MOVIMIENTOS TARJETA XXXX-5678",
        "04/01/26 SERVICIO NUBE CLOUD US 23,80 $ 22.900",
        "PROVIDENCIA 09/01/26 CAFE DEL PARQUE $ 5.400",
        "3. CARGOS, COMISIONES, IMPUESTOS Y ABONOS",
        "COMISION ADMINISTRACION MENSUAL $ 3.200",
        "INTERESES CORRIENTES $ 0",
        "4. INFORMACION GENERAL",
        "Tasa maxima convencional vigente.",
    ]
    return build_minimal_pdf([page1, page2])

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


def build_positioned_pdf(
    pages: list[list[tuple[float, float, float, str]]],
) -> bytes:
    """Generate a minimal PDF 1.4 with explicit (x, y, font_size, text) placements.

    Useful for reproducing real bank PDF column geometry (e.g. tight gaps between
    adjacent columns that trigger pdfplumber's default x_tolerance merging).
    """
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    add_obj(b"")  # placeholder for Pages
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")

    page_ids: list[int] = []
    for items in pages:
        stream_parts = ["BT"]
        for x, y, size, text in items:
            safe = _pdf_escape(text)
            stream_parts.append(f"/F1 {size:.1f} Tf 1 0 0 1 {x:.2f} {y:.2f} Tm ({safe}) Tj")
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


def build_santander_tc_realistic_pdf() -> bytes:
    """Build a synthetic 3-page Santander TC PDF mirroring real Altiuz/iText geometry.

    Reproduces the exact 3.00 pt gap between FECHA DE OPERACION (x=118.76..146.00)
    and DESCRIPCION (x=149.00) at 7pt Helvetica, the page-1 EMISOR/CLIENTE payment
    stub, page-2 continuation without repeating MOVIMIENTOS TARJETA, installment
    columns, sections 2/3/4 and page-3 payment summary. All data is 100% fictional.
    """
    # Helper to place a transaction row using the real column coordinates.
    def tx_row(
        y: float,
        place: str,
        date_str: str,
        desc: str,
        amount_str: str,
        *,
        origin: str = "",
        total_amt: str = "",
        quota: str = "",
        amount_x: float = 568.0,
    ) -> list[tuple[float, float, float, str]]:
        row: list[tuple[float, float, float, str]] = []
        if place:
            row.append((40.0, y, 7.0, place))
        row.append((118.76, y, 7.0, date_str))
        row.append((149.0, y, 7.0, desc))
        if origin:
            row.append((396.0, y, 7.0, origin))
        if total_amt:
            row.append((450.0, y, 7.0, total_amt))
        if quota:
            row.append((505.0, y, 7.0, quota))
        row.append((amount_x, y, 7.0, amount_str))
        return row

    page1: list[tuple[float, float, float, str]] = [
        (290.0, 765.0, 7.0, "1 DE 3"),
        (192.0, 725.0, 8.0, "ESTADO DE CUENTA EN MONEDA NACIONAL DE TARJETA DE CREDITO"),
        (40.0, 710.0, 8.0, "NOMBRE DEL TITULAR"),
        (170.0, 710.0, 8.0, "TITULAR EJEMPLO"),
        (40.0, 698.0, 8.0, "N DE TARJETA DE CREDITO"),
        (169.0, 698.0, 8.0, "XXXX XXXX XXXX 1111"),
        (315.0, 698.0, 8.0, "WORLDMEMBER VISA"),
        (40.0, 686.0, 8.0, "FECHA ESTADO DE CUENTA"),
        (169.0, 686.0, 8.0, "22/12/2026"),
        (46.0, 640.0, 8.0, "I. INFORMACION GENERAL"),
        (196.0, 620.0, 7.0, "CUPO TOTAL"),
        (267.0, 620.0, 7.0, "CUPO UTILIZADO"),
        (348.0, 620.0, 7.0, "CUPO DISPONIBLE"),
        (38.0, 608.0, 7.0, "CUPO TOTAL"),
        (217.0, 608.0, 7.0, "$ 1.000.000"),
        (300.0, 608.0, 7.0, "$ 320.000"),
        (389.0, 608.0, 7.0, "$ 680.000"),
        (515.0, 585.0, 7.0, "DESDE"),
        (559.0, 585.0, 7.0, "HASTA"),
        (411.0, 573.0, 7.0, "PERIODO FACTURADO"),
        (507.5, 573.0, 7.0, "24/11/2026"),
        (553.0, 573.0, 7.0, "22/12/2026"),
        (411.0, 560.0, 7.0, "PAGAR HASTA"),
        (532.5, 560.0, 7.0, "08/01/2027"),
        (45.0, 535.0, 8.0, "II. DETALLE"),
        (39.0, 518.0, 7.0, "1.PERIODO ANTERIOR"),
        (271.5, 518.0, 7.0, "DESDE"),
        (350.0, 518.0, 7.0, "HASTA"),
        (41.0, 505.0, 7.0, "PERIODO DE FACTURACION ANTERIOR"),
        (266.0, 505.0, 7.0, "26/10/2026"),
        (345.0, 505.0, 7.0, "24/11/2026"),
        (44.0, 470.0, 8.0, "2.PERIODO ACTUAL"),
        (40.0, 456.0, 7.0, "LUGAR DE"),
        (103.0, 456.0, 7.0, "FECHA DE"),
        (152.0, 456.0, 7.0, "DESCRIPCION OPERACION O COBRO"),
        (148.0, 430.0, 8.0, "1. TOTAL OPERACIONES"),
        (546.0, 430.0, 8.0, "$ 206.990"),
        (148.0, 416.0, 8.0, "MOVIMIENTOS TARJETA XXXX-1111"),
        (554.0, 416.0, 8.0, "$ 166.990"),
    ]
    page1.extend(tx_row(400.0, "SANTIAGO", "24/11/26", "CAFE ALFA", "$12.500"))
    page1.extend(
        tx_row(387.0, "", "26/11/26", "MONTO CANCELADO", "$ -200.000", amount_x=413.5)
    )
    page1.extend(tx_row(374.0, "LAS CONDES", "27/11/26", "LIBRERIA BETA", "$24.000"))
    # Bottom of page 1: detachable payment stub (must be ignored without stopping page 2).
    page1.extend([
        (38.0, 145.0, 8.0, "EMISOR"),
        (324.0, 145.0, 8.0, "CLIENTE"),
        (122.0, 132.0, 8.0, "COMPROBANTE DE PAGO"),
        (408.0, 132.0, 8.0, "COMPROBANTE DE PAGO"),
        (41.0, 95.0, 7.0, "PAGAR HASTA"),
        (163.0, 95.0, 7.0, "MONTO TOTAL FACTURADO A PAGAR"),
        (326.0, 95.0, 7.0, "PAGAR HASTA"),
        (413.0, 95.0, 7.0, "Timbre"),
        (450.0, 95.0, 7.0, "MONTO TOTAL FACTURADO A PAGAR"),
        (41.0, 84.0, 8.0, "08/01/2027"),
        (163.0, 84.0, 8.0, "$ 320.000"),
        (326.0, 84.0, 8.0, "08/01/2027"),
        (414.0, 84.0, 8.0, "Banco"),
        (450.0, 84.0, 8.0, "$ 320.000"),
        (63.0, 50.0, 7.0, "Cheque"),
        (200.0, 50.0, 7.0, "Efectivo"),
    ])

    page2: list[tuple[float, float, float, str]] = [
        (299.0, 765.0, 7.0, "2 DE 3"),
        (44.0, 738.0, 8.0, "2.PERIODO ACTUAL"),
        (40.0, 724.0, 7.0, "LUGAR DE"),
        (103.0, 724.0, 7.0, "FECHA DE"),
        (152.0, 724.0, 7.0, "DESCRIPCION OPERACION O COBRO"),
    ]
    # Continuation of card XXXX-1111 without repeating MOVIMIENTOS TARJETA header:
    page2.extend(tx_row(695.0, "SANTIAGO", "01/12/26", "SUPERMERCADO GAMMA", "$67.100"))
    page2.extend(tx_row(682.0, "SANTIAGO", "05/12/26", "LOCAL 1", "$3.390"))
    page2.extend(
        tx_row(
            669.0,
            "LAS CONDES",
            "10/12/26",
            "TIENDA DELTA",
            "$60.000",
            origin="$180.000",
            total_amt="$180.000",
            quota="01/03",
        )
    )
    # Second card:
    page2.extend([
        (148.0, 648.0, 8.0, "MOVIMIENTOS TARJETA XXXX-2222"),
        (554.0, 648.0, 8.0, "$ 40.000"),
    ])
    page2.extend(
        tx_row(632.0, "app.ejemplo.co", "07/12/26", "NUBE ALFA", "$15.000", origin="CL 15.000,00")
    )
    page2.extend(
        tx_row(619.0, "SERVICIO.CO", "11/12/26", "SUSCRIPCION CLOUD", "$25.000", origin="US 25,00")
    )
    # Sections 2, 3 and 4:
    page2.extend([
        (148.0, 595.0, 8.0, "2. PRODUCTOS O SERVICIOS VOLUNTARIAMENTE CONTRATADOS"),
        (560.0, 595.0, 8.0, "$ 4.990"),
    ])
    page2.extend(tx_row(580.0, "SANTIAGO", "22/12/26", "SEGURO PROTECCION TARJETA", "$4.990"))
    page2.extend([
        (148.0, 560.0, 8.0, "3. CARGOS, COMISIONES, IMPUESTOS Y ABONOS"),
        (560.0, 560.0, 8.0, "$ 3.200"),
        (149.0, 545.0, 7.0, "COMISION ADMINISTRACION MENSUAL"),
        (568.0, 545.0, 7.0, "$3.200"),
        (149.0, 532.0, 7.0, "INTERESES CORRIENTES"),
        (580.0, 532.0, 7.0, "$0"),
        (148.0, 512.0, 8.0, "4. INFORMACION COMPRAS EN CUOTAS EN EL PERIODO"),
        (560.0, 512.0, 8.0, "$ 60.000"),
    ])
    # Section 4 repeats installment purchase info — must NOT be imported twice.
    page2.extend(tx_row(497.0, "LAS CONDES", "10/12/26", "TIENDA DELTA", "$60.000"))

    page3: list[tuple[float, float, float, str]] = [
        (299.0, 765.0, 7.0, "3 DE 3"),
        (45.0, 730.0, 8.0, "III. INFORMACION DE PAGO"),
        (41.0, 710.0, 7.0, "MONTO TOTAL FACTURADO A PAGAR"),
        (250.0, 710.0, 7.0, "$ 320.000"),
        (41.0, 670.0, 7.0, "PROXIMO PERIODO DE FACTURACION"),
        (250.0, 670.0, 7.0, "22/12/2026"),
        (320.0, 670.0, 7.0, "25/01/2027"),
        (45.0, 630.0, 8.0, "IV. COSTOS POR ATRASO"),
    ]
    return build_positioned_pdf([page1, page2, page3])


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

"""Reports: monthly flow, categories, merchants and the CSV export."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import Response

from sigma import database
from sigma.routers.common import DATE_PATTERN
from sigma.services import reports

router = APIRouter()


def _period(first: str | None, last: str | None) -> tuple[date, date]:
    """The days asked for; this month, up to its last day, when none are given."""
    today = date.today()
    month_start = today.replace(day=1)
    start = date.fromisoformat(first) if first else month_start
    end = (
        date.fromisoformat(last)
        if last
        else date.fromisoformat(reports.month_bounds(reports.month_key(today))[1])
    )
    return start, end


@router.get("/api/reports/overview")
def overview(range: str = "6m", account_id: str | None = None) -> dict[str, Any]:  # noqa: A002
    return reports.overview(database.require_current(), range, account_id)


@router.get("/api/reports/categories")
def categories(
    kind: str = "expense",
    account_id: str | None = None,
    date_from: str | None = Query(default=None, alias="from", pattern=DATE_PATTERN),
    date_to: str | None = Query(default=None, alias="to", pattern=DATE_PATTERN),
) -> dict[str, Any]:
    first, last = _period(date_from, date_to)
    return reports.categories_report(database.require_current(), first, last, kind, account_id)


@router.get("/api/reports/merchants")
def merchants(
    kind: str = "expense",
    account_id: str | None = None,
    limit: int = Query(default=15, ge=1, le=100),
    date_from: str | None = Query(default=None, alias="from", pattern=DATE_PATTERN),
    date_to: str | None = Query(default=None, alias="to", pattern=DATE_PATTERN),
) -> dict[str, Any]:
    first, last = _period(date_from, date_to)
    return reports.merchants_report(
        database.require_current(), first, last, limit, kind, account_id
    )


@router.get("/api/reports/export")
def export(
    account_id: str | None = None,
    category_id: str | None = None,
    kind: str | None = None,
    date_from: str | None = Query(default=None, alias="from", pattern=DATE_PATTERN),
    date_to: str | None = Query(default=None, alias="to", pattern=DATE_PATTERN),
) -> Response:
    first, last = _period(date_from, date_to)
    content = reports.export_csv(
        database.require_current(), first, last, account_id, category_id, kind
    )
    return Response(
        content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{reports.export_filename(first, last)}"'
        },
    )

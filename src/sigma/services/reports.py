"""Aggregated reports: monthly flow, net worth over time, categories, merchants, CSV.

Everything here is a read-only aggregation done in SQL. Two rules hold for all
of it: transfers never count as income or spending — moving money between your
own accounts is not earning or spending it — and soft-deleted rows never count.

Reports read ``movements`` only, so the first rule is structural rather than
something each query has to remember.
"""

from __future__ import annotations

import calendar
import csv
import io
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from sigma.db.accounts import list_accounts
from sigma.db.connection import connect, fold
from sigma.db.errors import ValidationError

RANGES = {"1m": 1, "3m": 3, "6m": 6, "12m": 12}
RANGE_NAMES = (*RANGES, "year", "all")

CSV_DELIMITER = ";"
CSV_COLUMNS = ("Fecha", "Tipo", "Descripción", "Categoría", "Cuenta", "Monto", "Estado", "Notas")
UNCATEGORIZED = "Sin categoría"


# --- Calendar helpers ----------------------------------------------------------


def month_key(day: date) -> str:
    return f"{day.year}-{day.month:02d}"


def shift_month(month: str, delta: int) -> str:
    year, number = (int(part) for part in month.split("-"))
    index = year * 12 + (number - 1) + delta
    return f"{index // 12}-{index % 12 + 1:02d}"


def month_bounds(month: str) -> tuple[str, str]:
    year, number = (int(part) for part in month.split("-"))
    return f"{month}-01", f"{month}-{calendar.monthrange(year, number)[1]:02d}"


def _parse_day(text: str, label: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(f"La fecha «{label}» no es válida.") from exc


def _months_between(first: str, last: str) -> list[str]:
    months = [first]
    while months[-1] < last:
        months.append(shift_month(months[-1], 1))
    return months


def month_span(
    db_path: Path, range_name: str, account_id: str | None, today: date
) -> list[str]:
    """The consecutive ``YYYY-MM`` months a range covers, ending this month."""
    if range_name not in RANGE_NAMES:
        raise ValidationError("El rango debe ser 1m, 3m, 6m, 12m, year o all.")
    this_month = month_key(today)
    if range_name in RANGES:
        first = shift_month(this_month, -(RANGES[range_name] - 1))
    elif range_name == "year":
        first = f"{today.year}-01"
    else:
        with connect(db_path) as conn:
            sql = "SELECT MIN(substr(date, 1, 7)) FROM movements WHERE deleted_at IS NULL"
            params: tuple[str, ...] = ()
            if account_id:
                sql += " AND account_id = ?"
                params = (account_id,)
            earliest = conn.execute(sql, params).fetchone()[0]
        first = min(earliest or this_month, this_month)
    return _months_between(first, this_month)


def previous_period(first: date, last: date) -> tuple[date, date]:
    """The stretch right before ``first``..``last``, of the same size.

    Whole calendar months compare against the same number of whole months, so
    "this month" is set against the whole of last month instead of an arbitrary
    run of days; any other range compares against as many days.
    """
    is_whole_months = first.day == 1 and last.day == calendar.monthrange(last.year, last.month)[1]
    if is_whole_months:
        count = (last.year - first.year) * 12 + last.month - first.month + 1
        start = month_bounds(shift_month(month_key(first), -count))[0]
        return date.fromisoformat(start), first - timedelta(days=1)
    length = (last - first).days + 1
    return first - timedelta(days=length), first - timedelta(days=1)


# --- Overview: flow, savings rate and net worth ------------------------------


def overview(
    db_path: Path,
    range_name: str = "6m",
    account_id: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Month by month: income, expense, net, savings rate and balances at month end."""
    today = today or date.today()
    months = month_span(db_path, range_name, account_id, today)
    first_day = month_bounds(months[0])[0]
    last_day = month_bounds(months[-1])[1]

    sql = (
        "SELECT substr(date, 1, 7) AS month,"
        " COALESCE(SUM(CASE WHEN kind = 'income' THEN amount END), 0) AS income,"
        " COALESCE(SUM(CASE WHEN kind = 'expense' THEN amount END), 0) AS expense"
        " FROM movements WHERE deleted_at IS NULL AND date >= ? AND date <= ?"
    )
    params: list[Any] = [first_day, last_day]
    if account_id:
        sql += " AND account_id = ?"
        params.append(account_id)
    sql += " GROUP BY month"
    with connect(db_path) as conn:
        flow = {row["month"]: (row["income"], row["expense"]) for row in conn.execute(sql, params)}

    series = []
    total_income = total_expense = 0
    for month in months:
        income, expense = flow.get(month, (0, 0))
        total_income += income
        total_expense += expense
        series.append(
            {
                "month": month,
                "income": income,
                "expense": expense,
                "net": income - expense,
                "savings_rate": savings_rate(income, income - expense),
            }
        )

    balances = _month_end_balances(db_path, months, account_id)
    return {
        "range": range_name,
        "account_id": account_id,
        "months": series,
        "totals": {
            "income": total_income,
            "expense": total_expense,
            "net": total_income - total_expense,
            "savings_rate": savings_rate(total_income, total_income - total_expense),
        },
        "balances": balances,
    }


def savings_rate(income: int, net: int) -> float | None:
    """Share of income that was kept, in percent. ``None`` when nothing came in."""
    if income <= 0:
        return None
    return round(net / income * 100, 1)


def _month_end_balances(
    db_path: Path, months: list[str], account_id: str | None
) -> list[dict[str, Any]]:
    """Available, debt and net worth at the end of each month.

    Balances are only stored as of now, so the past is rebuilt backwards: take
    today's balance of each account, undo everything dated after the last month
    shown, then undo one month at a time. Same arithmetic as a single
    reconciliation, applied to every account and month at once.
    """
    accounts = [
        account
        for account in list_accounts(db_path)
        if not account_id or account["id"] == account_id
    ]
    if not accounts:
        return [{"month": m, "available": 0, "debt": 0, "net_worth": 0} for m in months]

    # delta[account][month] is how much the balance moved during that month.
    delta: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    kinds = {account["id"]: account["kind"] for account in accounts}
    with connect(db_path) as conn:
        for row in conn.execute(
            "SELECT account_id, substr(date, 1, 7) AS month,"
            " SUM(CASE WHEN kind = 'income' THEN amount ELSE -amount END) AS net"
            " FROM movements WHERE deleted_at IS NULL GROUP BY account_id, month"
        ):
            if row["account_id"] in kinds:
                sign = -1 if kinds[row["account_id"]] == "credit" else 1
                delta[row["account_id"]][row["month"]] += sign * row["net"]
        for row in conn.execute(
            "SELECT from_account AS account_id, substr(date, 1, 7) AS month, SUM(amount) AS total"
            " FROM transfers WHERE deleted_at IS NULL GROUP BY from_account, month"
        ):
            if row["account_id"] in kinds:
                delta[row["account_id"]][row["month"]] -= row["total"]
        for row in conn.execute(
            "SELECT to_account AS account_id, substr(date, 1, 7) AS month, SUM(amount) AS total"
            " FROM transfers WHERE deleted_at IS NULL GROUP BY to_account, month"
        ):
            if row["account_id"] in kinds:
                sign = -1 if kinds[row["account_id"]] == "credit" else 1
                delta[row["account_id"]][row["month"]] += sign * row["total"]

    ends: dict[str, dict[str, int]] = {}
    for account in accounts:
        moves = delta[account["id"]]
        balance = account["balance"] - sum(v for month, v in moves.items() if month > months[-1])
        by_month: dict[str, int] = {}
        for month in reversed(months):
            by_month[month] = balance
            balance -= moves.get(month, 0)
        ends[account["id"]] = by_month

    result = []
    for month in months:
        available = sum(ends[a["id"]][month] for a in accounts if a["kind"] == "debit")
        debt = sum(ends[a["id"]][month] for a in accounts if a["kind"] == "credit")
        result.append(
            {"month": month, "available": available, "debt": debt, "net_worth": available - debt}
        )
    return result


# --- Categories ----------------------------------------------------------------


def _check_kind(kind: str) -> None:
    if kind not in ("expense", "income"):
        raise ValidationError("El tipo debe ser gasto o ingreso.")


def _category_totals(
    conn, first: date, last: date, kind: str, account_id: str | None
) -> dict[str | None, tuple[int, int]]:
    sql = (
        "SELECT category_id, SUM(amount) AS total, COUNT(*) AS count FROM movements"
        " WHERE deleted_at IS NULL AND kind = ? AND date >= ? AND date <= ?"
    )
    params: list[Any] = [kind, first.isoformat(), last.isoformat()]
    if account_id:
        sql += " AND account_id = ?"
        params.append(account_id)
    sql += " GROUP BY category_id"
    return {row["category_id"]: (row["total"], row["count"]) for row in conn.execute(sql, params)}


def months_covered(first: date, last: date, today: date) -> int:
    """Calendar months the range spans up to today; future months have no data yet."""
    end = min(last, today)
    return max((end.year - first.year) * 12 + end.month - first.month + 1, 1)


def categories_report(
    db_path: Path,
    first: date,
    last: date,
    kind: str = "expense",
    account_id: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Total per category, its share, and how it compares with the period before."""
    _check_kind(kind)
    if last < first:
        raise ValidationError("La fecha final no puede ser anterior a la inicial.")
    today = today or date.today()
    prev_first, prev_last = previous_period(first, last)
    months = months_covered(first, last, today)

    with connect(db_path) as conn:
        current = _category_totals(conn, first, last, kind, account_id)
        previous = _category_totals(conn, prev_first, prev_last, kind, account_id)
        names = {
            row["id"]: (row["name"], row["color"])
            for row in conn.execute("SELECT id, name, color FROM categories")
        }

    grand_total = sum(total for total, _ in current.values())
    previous_total = sum(total for total, _ in previous.values())
    items = []
    for category_id, (total, count) in current.items():
        name, color = names.get(category_id, (UNCATEGORIZED, None))
        before = previous.get(category_id, (0, 0))[0]
        items.append(
            {
                "category_id": category_id,
                "name": name,
                "color": color,
                "total": total,
                "count": count,
                "share": round(total / grand_total * 100, 1) if grand_total else 0.0,
                "monthly_average": round(total / months),
                "previous_total": before,
                "change": round((total - before) / before * 100, 1) if before else None,
            }
        )
    items.sort(key=lambda item: (-item["total"], item["name"]))

    return {
        "kind": kind,
        "from": first.isoformat(),
        "to": last.isoformat(),
        "months": months,
        "total": grand_total,
        "count": sum(count for _, count in current.values()),
        "previous": {
            "from": prev_first.isoformat(),
            "to": prev_last.isoformat(),
            "total": previous_total,
            "change": (
                round((grand_total - previous_total) / previous_total * 100, 1)
                if previous_total
                else None
            ),
        },
        "items": items,
    }


# --- Merchants -----------------------------------------------------------------

_NON_WORD = re.compile(r"[^a-z0-9 ]+")


def merchant_key(description: str) -> str:
    """What two descriptions of the same place have in common.

    Statement lines drag along store numbers, terminal codes and punctuation
    (``JUMBO 0123``, ``Jumbo *4471``), so a word that contains a digit is
    dropped and what remains is compared ignoring case and accents. If nothing
    survives (``7-Eleven``) the digits stay, so the line still has a name.
    """
    text = _NON_WORD.sub(" ", fold(description))
    words = text.split()
    kept = [word for word in words if not any(char.isdigit() for char in word)]
    return " ".join(kept or words)


def merchants_report(
    db_path: Path,
    first: date,
    last: date,
    limit: int = 15,
    kind: str = "expense",
    account_id: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """The places that weigh most, with how often and how much."""
    _check_kind(kind)
    if last < first:
        raise ValidationError("La fecha final no puede ser anterior a la inicial.")
    today = today or date.today()

    sql = (
        "SELECT description, COUNT(*) AS count, SUM(amount) AS total, MAX(date) AS last_date"
        " FROM movements WHERE deleted_at IS NULL AND kind = ? AND date >= ? AND date <= ?"
    )
    params: list[Any] = [kind, first.isoformat(), last.isoformat()]
    if account_id:
        sql += " AND account_id = ?"
        params.append(account_id)
    sql += " GROUP BY description"
    with connect(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()

    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = merchant_key(row["description"]) or fold(row["description"]) or "—"
        group = groups.setdefault(
            key, {"key": key, "name": row["description"], "best": -1, "total": 0, "count": 0,
                  "last_date": ""}
        )
        group["total"] += row["total"]
        group["count"] += row["count"]
        group["last_date"] = max(group["last_date"], row["last_date"])
        # The spelling that carries the most money is the one shown.
        if row["total"] > group["best"]:
            group["best"], group["name"] = row["total"], row["description"]

    grand_total = sum(group["total"] for group in groups.values())
    months = months_covered(first, last, today)
    ranked = sorted(groups.values(), key=lambda g: (-g["total"], g["name"]))[: max(limit, 1)]
    items = [
        {
            "key": group["key"],
            "name": group["name"],
            "total": group["total"],
            "count": group["count"],
            "average": round(group["total"] / group["count"]),
            "monthly_average": round(group["total"] / months),
            "share": round(group["total"] / grand_total * 100, 1) if grand_total else 0.0,
            "last_date": group["last_date"],
        }
        for group in ranked
    ]
    return {
        "kind": kind,
        "from": first.isoformat(),
        "to": last.isoformat(),
        "months": months,
        "total": grand_total,
        "items": items,
    }


# --- CSV export ----------------------------------------------------------------


def export_filename(first: date, last: date) -> str:
    return f"sigma-movimientos-{first.isoformat()}_{last.isoformat()}.csv"


def _safe_cell(text: str) -> str:
    """Stop a spreadsheet from running a description as a formula."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def export_csv(
    db_path: Path,
    first: date,
    last: date,
    account_id: str | None = None,
    category_id: str | None = None,
    kind: str | None = None,
) -> bytes:
    """Income and spending of a period as a CSV that Excel and Numbers open cleanly.

    UTF-8 with a byte-order mark, so accents survive, and ``;`` as separator,
    which is what a Spanish-language Excel expects (a comma would put the whole
    row in one column). Amounts are signed — spending negative — so a column sum
    is the balance. Transfers are left out: they are neither.
    """
    if last < first:
        raise ValidationError("La fecha final no puede ser anterior a la inicial.")
    if kind is not None:
        _check_kind(kind)

    sql = (
        "SELECT m.date, m.kind, m.description, c.name AS category, a.name AS account,"
        " m.amount, m.review_status, m.notes"
        " FROM movements m JOIN accounts a ON a.id = m.account_id"
        " LEFT JOIN categories c ON c.id = m.category_id"
        " WHERE m.deleted_at IS NULL AND m.date >= ? AND m.date <= ?"
    )
    params: list[Any] = [first.isoformat(), last.isoformat()]
    if account_id:
        sql += " AND m.account_id = ?"
        params.append(account_id)
    if category_id:
        sql += " AND m.category_id = ?"
        params.append(category_id)
    if kind:
        sql += " AND m.kind = ?"
        params.append(kind)
    sql += " ORDER BY m.date ASC, m.created_at ASC"

    out = io.StringIO()
    writer = csv.writer(out, delimiter=CSV_DELIMITER, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    with connect(db_path) as conn:
        for row in conn.execute(sql, params):
            signed = row["amount"] if row["kind"] == "income" else -row["amount"]
            writer.writerow(
                [
                    row["date"],
                    "Ingreso" if row["kind"] == "income" else "Gasto",
                    _safe_cell(row["description"]),
                    _safe_cell(row["category"] or ""),
                    _safe_cell(row["account"]),
                    signed,
                    "Por revisar" if row["review_status"] == "to_review" else "Confirmado",
                    _safe_cell(" ".join(row["notes"].split())),
                ]
            )
    return ("\ufeff" + out.getvalue()).encode("utf-8")

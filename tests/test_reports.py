from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sigma.api import app
from sigma.db import accounts, categories, movements, transfers
from sigma.db.errors import ValidationError
from sigma.services import reports

TODAY = date(2026, 12, 17)


def category_id(db: Path, name: str) -> str:
    return next(c["id"] for c in categories.list_categories(db) if c["name"] == name)


def add(db, kind, amount, description, day, account="wallet", category=None, **extra):
    return movements.create_movement(
        db,
        kind,
        amount,
        description,
        account,
        date=day,
        category_id=category_id(db, category) if category else None,
        **extra,
    )


@pytest.fixture
def books(db: Path, wallet) -> Path:
    """Three months of activity on an account that started the year with 100.000."""
    add(db, "income", 500_000, "Sueldo", "2026-10-05", category="Sueldo")
    add(db, "expense", 100_000, "Jumbo 0123", "2026-10-10", category="Supermercado")
    add(db, "expense", 40_000, "Uber", "2026-10-12", category="Transporte")
    add(db, "income", 500_000, "Sueldo", "2026-11-05", category="Sueldo")
    add(db, "expense", 150_000, "JUMBO #4471", "2026-11-09", category="Supermercado")
    add(db, "income", 520_000, "Sueldo", "2026-12-05", category="Sueldo")
    add(db, "expense", 200_000, "Jumbó", "2026-12-08", category="Supermercado")
    add(db, "expense", 30_000, "Cine", "2026-12-12")
    return db


# --- Overview ---------------------------------------------------------------


def test_overview_has_one_row_per_month_ending_this_month(books: Path):
    result = reports.overview(books, "3m", today=TODAY)

    assert [m["month"] for m in result["months"]] == ["2026-10", "2026-11", "2026-12"]
    assert result["months"][0] == {
        "month": "2026-10",
        "income": 500_000,
        "expense": 140_000,
        "net": 360_000,
        "savings_rate": 72.0,
    }
    assert result["months"][2]["net"] == 520_000 - 230_000


def test_overview_totals_and_savings_rate(books: Path):
    totals = reports.overview(books, "3m", today=TODAY)["totals"]

    assert totals["income"] == 1_520_000
    assert totals["expense"] == 520_000
    assert totals["net"] == 1_000_000
    assert totals["savings_rate"] == pytest.approx(65.8, abs=0.05)


def test_empty_months_show_as_zeros_and_have_no_savings_rate(books: Path):
    result = reports.overview(books, "6m", today=TODAY)

    assert [m["month"] for m in result["months"]][:3] == ["2026-07", "2026-08", "2026-09"]
    july = result["months"][0]
    assert (july["income"], july["expense"], july["net"]) == (0, 0, 0)
    assert july["savings_rate"] is None


def test_a_month_that_only_spends_has_a_negative_rate_of_nothing_to_divide(db: Path, wallet):
    add(db, "expense", 1_000, "Café", "2026-12-01")

    month = reports.overview(db, "1m", today=TODAY)["months"][0]

    assert month["net"] == -1_000
    assert month["savings_rate"] is None


def test_spending_more_than_earned_gives_a_negative_rate(db: Path, wallet):
    add(db, "income", 100_000, "Sueldo", "2026-12-01")
    add(db, "expense", 150_000, "Viaje", "2026-12-02")

    assert reports.overview(db, "1m", today=TODAY)["months"][0]["savings_rate"] == -50.0


def test_transfers_are_neither_income_nor_expense(books: Path):
    accounts.create_account(books, "bank", "Banco", "debit")
    transfers.create_transfer(books, "wallet", "bank", 50_000, date="2026-12-10")

    december = reports.overview(books, "1m", today=TODAY)["months"][0]

    assert (december["income"], december["expense"]) == (520_000, 230_000)


def test_deleted_movements_do_not_count(books: Path):
    cine = next(m for m in movements.list_activity(books) if m["description"] == "Cine")
    movements.delete_movement(books, cine["id"])

    assert reports.overview(books, "1m", today=TODAY)["months"][0]["expense"] == 200_000


def test_overview_can_be_narrowed_to_one_account(books: Path):
    accounts.create_account(books, "other", "Otra", "debit", balance=10_000)
    add(books, "expense", 2_500, "Otro gasto", "2026-12-14", account="other")

    only_other = reports.overview(books, "1m", account_id="other", today=TODAY)
    everything = reports.overview(books, "1m", today=TODAY)

    assert only_other["months"][0]["expense"] == 2_500
    assert everything["months"][0]["expense"] == 232_500


def test_year_starts_in_january_and_all_starts_at_the_first_movement(books: Path):
    year = reports.overview(books, "year", today=TODAY)
    everything = reports.overview(books, "all", today=TODAY)

    assert year["months"][0]["month"] == "2026-01" and len(year["months"]) == 12
    assert everything["months"][0]["month"] == "2026-10" and len(everything["months"]) == 3


def test_all_with_no_movements_is_just_this_month(db: Path, wallet):
    assert [m["month"] for m in reports.overview(db, "all", today=TODAY)["months"]] == ["2026-12"]


def test_an_unknown_range_is_refused(db: Path):
    with pytest.raises(ValidationError, match="rango"):
        reports.overview(db, "7d", today=TODAY)


# --- Net worth over time --------------------------------------------------------


def test_balances_are_rebuilt_backwards_from_today(books: Path):
    balances = {b["month"]: b for b in reports.overview(books, "3m", today=TODAY)["balances"]}

    # 100.000 at the start, then +400.000 −... month by month.
    assert balances["2026-10"]["available"] == 100_000 + 360_000
    assert balances["2026-11"]["available"] == 100_000 + 360_000 + 350_000
    assert balances["2026-12"]["available"] == 100_000 + 1_000_000
    assert accounts.get_account(books, "wallet")["balance"] == 1_100_000


def test_balances_count_card_debt_and_net_worth(books: Path):
    accounts.create_account(books, "card", "Tarjeta", "credit", credit_limit=900_000)
    add(books, "expense", 70_000, "Compra", "2026-11-20", account="card")
    transfers.create_transfer(books, "wallet", "card", 20_000, date="2026-12-10")

    balances = {b["month"]: b for b in reports.overview(books, "3m", today=TODAY)["balances"]}

    assert balances["2026-10"]["debt"] == 0
    assert balances["2026-11"]["debt"] == 70_000
    assert balances["2026-12"]["debt"] == 50_000
    assert balances["2026-12"]["available"] == 1_100_000 - 20_000
    assert balances["2026-12"]["net_worth"] == 1_080_000 - 50_000
    assert balances["2026-11"]["net_worth"] == 810_000 - 70_000


def test_the_last_balance_matches_the_summary_totals(books: Path):
    accounts.create_account(books, "card", "Tarjeta", "credit", credit_limit=900_000)
    add(books, "expense", 70_000, "Compra", "2026-12-02", account="card")

    last = reports.overview(books, "3m", today=TODAY)["balances"][-1]
    live = accounts.list_accounts(books)
    available = sum(a["balance"] for a in live if a["kind"] == "debit")
    debt = sum(a["balance"] for a in live if a["kind"] == "credit")

    assert (last["available"], last["debt"], last["net_worth"]) == (
        available,
        debt,
        available - debt,
    )


def test_balances_ignore_movements_dated_after_the_last_month(books: Path):
    add(books, "expense", 10_000, "Futuro", "2027-02-01")

    last = reports.overview(books, "3m", today=TODAY)["balances"][-1]

    assert last["available"] == 1_100_000


def test_balances_can_follow_a_single_account(books: Path):
    accounts.create_account(books, "other", "Otra", "debit", balance=10_000)

    balances = reports.overview(books, "1m", account_id="other", today=TODAY)["balances"]

    assert balances == [{"month": "2026-12", "available": 10_000, "debt": 0, "net_worth": 10_000}]


def test_without_accounts_the_balances_are_zero(db: Path):
    balances = reports.overview(db, "3m", today=TODAY)["balances"]

    assert [b["net_worth"] for b in balances] == [0, 0, 0]


# --- Categories --------------------------------------------------------------------


def test_categories_total_share_and_count(books: Path):
    result = reports.categories_report(
        books, date(2026, 12, 1), date(2026, 12, 31), today=TODAY
    )

    assert result["total"] == 230_000
    assert result["count"] == 2
    top, rest = result["items"]
    assert (top["name"], top["total"], top["count"]) == ("Supermercado", 200_000, 1)
    assert top["share"] == pytest.approx(87.0, abs=0.05)
    assert (rest["name"], rest["category_id"], rest["color"]) == ("Sin categoría", None, None)
    assert rest["share"] == pytest.approx(13.0, abs=0.05)


def test_categories_compare_a_month_with_the_whole_previous_month(books: Path):
    result = reports.categories_report(
        books, date(2026, 12, 1), date(2026, 12, 31), today=TODAY
    )

    assert result["previous"]["from"] == "2026-11-01"
    assert result["previous"]["to"] == "2026-11-30"
    assert result["previous"]["total"] == 150_000
    assert result["previous"]["change"] == pytest.approx(53.3, abs=0.05)
    market = result["items"][0]
    assert market["previous_total"] == 150_000
    assert market["change"] == pytest.approx(33.3, abs=0.05)
    assert result["items"][1]["change"] is None  # nothing to compare "Sin categoría" with


def test_categories_over_several_months_compare_with_as_many_before(books: Path):
    result = reports.categories_report(
        books, date(2026, 11, 1), date(2026, 12, 31), today=TODAY
    )

    assert (result["previous"]["from"], result["previous"]["to"]) == ("2026-09-01", "2026-10-31")
    assert result["previous"]["total"] == 140_000
    assert result["months"] == 2
    market = result["items"][0]
    assert market["total"] == 350_000 and market["monthly_average"] == 175_000


def test_the_monthly_average_does_not_count_months_that_have_not_happened(books: Path):
    result = reports.categories_report(
        books, date(2026, 1, 1), date(2026, 12, 31), today=TODAY
    )

    assert result["months"] == 12  # today is December: the whole year has begun
    early = reports.categories_report(
        books, date(2026, 1, 1), date(2026, 12, 31), today=date(2026, 3, 1)
    )
    assert early["months"] == 3


def test_categories_can_report_income_instead(books: Path):
    result = reports.categories_report(
        books, date(2026, 10, 1), date(2026, 12, 31), kind="income", today=TODAY
    )

    assert result["total"] == 1_520_000
    assert [i["name"] for i in result["items"]] == ["Sueldo"]


def test_categories_keep_archived_names(books: Path):
    categories.delete_category(books, category_id(books, "Supermercado"))

    result = reports.categories_report(
        books, date(2026, 12, 1), date(2026, 12, 31), today=TODAY
    )

    assert result["items"][0]["name"] == "Supermercado"


def test_categories_respect_the_account_filter(books: Path):
    accounts.create_account(books, "other", "Otra", "debit", balance=10_000)
    add(books, "expense", 4_000, "Taxi", "2026-12-14", account="other", category="Transporte")

    result = reports.categories_report(
        books, date(2026, 12, 1), date(2026, 12, 31), account_id="other", today=TODAY
    )

    assert [(i["name"], i["total"]) for i in result["items"]] == [("Transporte", 4_000)]


def test_categories_with_nothing_have_no_division_by_zero(db: Path, wallet):
    result = reports.categories_report(db, date(2026, 12, 1), date(2026, 12, 31), today=TODAY)

    assert result["items"] == [] and result["total"] == 0
    assert result["previous"]["change"] is None


def test_categories_refuse_a_reversed_period_and_a_bad_kind(db: Path):
    with pytest.raises(ValidationError, match="anterior"):
        reports.categories_report(db, date(2026, 12, 31), date(2026, 12, 1), today=TODAY)
    with pytest.raises(ValidationError, match="gasto o ingreso"):
        reports.categories_report(db, date(2026, 12, 1), date(2026, 12, 31), kind="x", today=TODAY)


def test_previous_period_of_loose_days_is_the_same_number_of_days(db: Path):
    first, last = reports.previous_period(date(2026, 12, 10), date(2026, 12, 19))

    assert (first, last) == (date(2026, 11, 30), date(2026, 12, 9))


def test_previous_period_of_a_whole_year_is_the_year_before():
    assert reports.previous_period(date(2026, 1, 1), date(2026, 12, 31)) == (
        date(2025, 1, 1),
        date(2025, 12, 31),
    )


# --- Merchants -------------------------------------------------------------------


def test_merchant_key_ignores_case_accents_digits_and_symbols():
    keys = {reports.merchant_key(t) for t in ("JUMBO 0123", "Jumbo *4471", "jumbó", "Jumbo #9")}

    assert keys == {"jumbo"}
    assert reports.merchant_key("Uber Trip 8F3K") == "uber trip"
    assert reports.merchant_key("7-Eleven 021") == "eleven"
    # A line that is only numbers keeps them, so it still has a name.
    assert reports.merchant_key("1234 5678") == "1234 5678"


def test_merchants_group_the_spellings_of_one_place(books: Path):
    result = reports.merchants_report(
        books, date(2026, 10, 1), date(2026, 12, 31), today=TODAY
    )

    top = result["items"][0]
    assert top["key"] == "jumbo"
    assert top["name"] == "Jumbó"  # the spelling that carried the most money
    assert (top["total"], top["count"], top["average"]) == (450_000, 3, 150_000)
    assert top["last_date"] == "2026-12-08"
    assert top["monthly_average"] == 150_000
    assert top["share"] == pytest.approx(86.5, abs=0.05)
    assert result["total"] == 520_000


def test_merchants_are_ranked_and_limited(books: Path):
    result = reports.merchants_report(
        books, date(2026, 10, 1), date(2026, 12, 31), limit=2, today=TODAY
    )

    assert [i["key"] for i in result["items"]] == ["jumbo", "uber"]


def test_merchants_only_look_at_the_period_and_account_asked(books: Path):
    december = reports.merchants_report(
        books, date(2026, 12, 1), date(2026, 12, 31), today=TODAY
    )

    assert [(i["key"], i["total"]) for i in december["items"]] == [
        ("jumbo", 200_000),
        ("cine", 30_000),
    ]
    assert (
        reports.merchants_report(
            books, date(2026, 12, 1), date(2026, 12, 31), account_id="nope", today=TODAY
        )["items"]
        == []
    )


# --- CSV ------------------------------------------------------------------------------


def parse(content: bytes) -> list[list[str]]:
    text = content.decode("utf-8")
    assert text.startswith("\ufeff")
    return list(csv.reader(io.StringIO(text.removeprefix("\ufeff")), delimiter=";"))


def test_export_is_utf8_with_bom_and_semicolons(books: Path):
    content = reports.export_csv(books, date(2026, 12, 1), date(2026, 12, 31))

    assert content.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in content
    rows = parse(content)
    assert rows[0] == list(reports.CSV_COLUMNS)
    assert rows[0][2:4] == ["Descripción", "Categoría"]


def test_export_lists_the_period_oldest_first_with_signed_amounts(books: Path):
    rows = parse(reports.export_csv(books, date(2026, 12, 1), date(2026, 12, 31)))[1:]

    assert rows == [
        ["2026-12-05", "Ingreso", "Sueldo", "Sueldo", "Efectivo", "520000", "Por revisar", ""],
        ["2026-12-08", "Gasto", "Jumbó", "Supermercado", "Efectivo", "-200000", "Por revisar", ""],
        ["2026-12-12", "Gasto", "Cine", "", "Efectivo", "-30000", "Por revisar", ""],
    ]
    assert sum(int(r[5]) for r in rows) == 520_000 - 230_000


def test_export_excludes_transfers_and_deleted_movements(books: Path):
    accounts.create_account(books, "bank", "Banco", "debit")
    transfers.create_transfer(books, "wallet", "bank", 50_000, date="2026-12-10")
    cine = next(m for m in movements.list_activity(books) if m["description"] == "Cine")
    movements.delete_movement(books, cine["id"])

    rows = parse(reports.export_csv(books, date(2026, 12, 1), date(2026, 12, 31)))[1:]

    assert [r[2] for r in rows] == ["Sueldo", "Jumbó"]


def test_export_follows_account_category_and_kind_filters(books: Path):
    accounts.create_account(books, "other", "Otra", "debit", balance=10_000)
    add(books, "expense", 4_000, "Taxi", "2026-12-14", account="other", category="Transporte")
    start, end = date(2026, 12, 1), date(2026, 12, 31)

    by_account = parse(reports.export_csv(books, start, end, account_id="other"))[1:]
    by_category = parse(
        reports.export_csv(books, start, end, category_id=category_id(books, "Supermercado"))
    )[1:]
    incomes = parse(reports.export_csv(books, start, end, kind="income"))[1:]

    assert [r[2] for r in by_account] == ["Taxi"]
    assert [r[2] for r in by_category] == ["Jumbó"]
    assert [r[1] for r in incomes] == ["Ingreso"]


def test_export_shows_confirmed_rows_as_confirmed(db: Path, wallet):
    add(db, "expense", 1_000, "Café", "2026-12-01", review_status="confirmed")

    rows = parse(reports.export_csv(db, date(2026, 12, 1), date(2026, 12, 1)))[1:]

    assert rows[0][6] == "Confirmado"


def test_export_neutralises_text_a_spreadsheet_would_run_as_a_formula(db: Path, wallet):
    add(db, "expense", 1_000, "=HYPERLINK(\"http://x\")", "2026-12-01", notes="@cmd\nlinea 2")
    add(db, "expense", 2_000, "+56 9 1234", "2026-12-02")

    rows = parse(reports.export_csv(db, date(2026, 12, 1), date(2026, 12, 31)))[1:]

    assert rows[0][2].startswith("'=")
    assert rows[0][7] == "'@cmd linea 2"
    assert rows[1][2] == "'+56 9 1234"


def test_export_quotes_separators_inside_text(db: Path, wallet):
    add(db, "expense", 1_000, "Pan; queso", "2026-12-01")

    assert parse(reports.export_csv(db, date(2026, 12, 1), date(2026, 12, 1)))[1][2] == "Pan; queso"


def test_export_of_an_empty_period_is_just_the_header(db: Path, wallet):
    rows = parse(reports.export_csv(db, date(2026, 1, 1), date(2026, 1, 31)))

    assert len(rows) == 1


def test_export_refuses_a_reversed_period(db: Path):
    with pytest.raises(ValidationError, match="anterior"):
        reports.export_csv(db, date(2026, 12, 31), date(2026, 12, 1))


def test_export_filename_names_the_period():
    name = reports.export_filename(date(2026, 12, 1), date(2026, 12, 31))

    assert name == "sigma-movimientos-2026-12-01_2026-12-31.csv"


# --- API ----------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SIGMA_SETTINGS_DIR", str(tmp_path / "config"))


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    client = TestClient(app)
    client.post("/api/database/create", json={"path": str(tmp_path / "finanzas.db")})
    client.post(
        "/api/accounts",
        json={"id": "wallet", "name": "Efectivo", "kind": "debit", "balance": 100_000},
    )
    return client


def post_movement(api: TestClient, kind: str, amount: int, description: str, day: date, **extra):
    response = api.post(
        "/api/movements",
        json={
            "kind": kind,
            "amount": amount,
            "description": description,
            "date": day.isoformat(),
            **extra,
        },
    )
    assert response.status_code == 201, response.text


def test_overview_endpoint(api: TestClient):
    today = date.today()
    post_movement(api, "income", 300_000, "Sueldo", today)
    post_movement(api, "expense", 100_000, "Arriendo", today)

    body = api.get("/api/reports/overview", params={"range": "3m"}).json()

    assert len(body["months"]) == 3
    assert body["months"][-1]["month"] == today.strftime("%Y-%m")
    assert body["months"][-1]["savings_rate"] == pytest.approx(66.7, abs=0.05)
    assert body["balances"][-1]["net_worth"] == 300_000
    assert body["totals"]["net"] == 200_000


def test_overview_defaults_to_six_months_and_filters_by_account(api: TestClient):
    assert len(api.get("/api/reports/overview").json()["months"]) == 6
    assert api.get("/api/reports/overview", params={"account_id": "wallet"}).status_code == 200


def test_overview_rejects_an_unknown_range(api: TestClient):
    response = api.get("/api/reports/overview", params={"range": "forever"})

    assert response.status_code == 400
    assert "rango" in response.json()["detail"]


def test_categories_endpoint_defaults_to_this_month(api: TestClient):
    today = date.today()
    post_movement(api, "expense", 5_000, "Café", today)

    body = api.get("/api/reports/categories").json()

    assert body["kind"] == "expense"
    assert body["from"] == today.replace(day=1).isoformat()
    assert body["total"] == 5_000
    assert body["items"][0]["name"] == "Sin categoría"


def test_categories_endpoint_takes_a_period_kind_and_account(api: TestClient):
    day = date.today() - timedelta(days=1)
    post_movement(api, "income", 9_000, "Venta", day)

    body = api.get(
        "/api/reports/categories",
        params={
            "kind": "income",
            "from": (day - timedelta(days=2)).isoformat(),
            "to": day.isoformat(),
            "account_id": "wallet",
        },
    ).json()

    assert body["total"] == 9_000


def test_report_endpoints_reject_malformed_dates_and_reversed_periods(api: TestClient):
    assert api.get("/api/reports/categories", params={"from": "ayer"}).status_code == 422
    reversed_period = api.get(
        "/api/reports/categories", params={"from": "2026-12-31", "to": "2026-12-01"}
    )
    assert reversed_period.status_code == 400
    assert api.get("/api/reports/categories", params={"kind": "x"}).status_code == 400


def test_merchants_endpoint(api: TestClient):
    today = date.today()
    post_movement(api, "expense", 10_000, "Jumbo 12", today)
    post_movement(api, "expense", 5_000, "JUMBO 99", today)

    body = api.get("/api/reports/merchants", params={"limit": 5}).json()

    assert [(i["key"], i["count"], i["total"]) for i in body["items"]] == [("jumbo", 2, 15_000)]
    assert api.get("/api/reports/merchants", params={"limit": 0}).status_code == 422


def test_export_endpoint_serves_a_named_csv_download(api: TestClient):
    post_movement(api, "expense", 1_200, "Pan", date(2026, 12, 3))

    response = api.get(
        "/api/reports/export", params={"from": "2026-12-01", "to": "2026-12-31"}
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert (
        response.headers["content-disposition"]
        == 'attachment; filename="sigma-movimientos-2026-12-01_2026-12-31.csv"'
    )
    assert response.content.startswith(b"\xef\xbb\xbfFecha;Tipo;")
    assert "2026-12-03;Gasto;Pan;;Efectivo;-1200;Por revisar;" in response.text


def test_export_endpoint_follows_the_filters(api: TestClient):
    api.post(
        "/api/accounts", json={"id": "bank", "name": "Banco", "kind": "debit", "balance": 5_000}
    )
    post_movement(api, "expense", 1_000, "Efectivo gasto", date(2026, 12, 3), account_id="wallet")
    post_movement(api, "expense", 2_000, "Banco gasto", date(2026, 12, 3), account_id="bank")

    response = api.get(
        "/api/reports/export",
        params={"from": "2026-12-01", "to": "2026-12-31", "account_id": "bank"},
    )

    assert "Banco gasto" in response.text and "Efectivo gasto" not in response.text


def test_reports_need_an_open_database():
    response = TestClient(app).get("/api/reports/overview")

    assert response.status_code == 400
    assert "No hay una base de datos abierta" in response.json()["detail"]

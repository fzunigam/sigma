from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from sigma.api import app
from sigma.db import accounts, movements
from sigma.services import recurring

TODAY = date(2026, 12, 17)


def _spend(db: Path, description: str, amount: int, day: str, status: str = "confirmed"):
    return movements.create_movement(
        db, "expense", amount, description, "cta", date=day, review_status=status
    )


def _wallet(db: Path) -> Path:
    accounts.create_account(db, "cta", "Cuenta", "debit", balance=10_000_000)
    return db


def _names(db: Path, today: date = TODAY) -> list[str]:
    return [item["name"] for item in recurring.detect(db, today)["items"]]


def test_a_monthly_charge_for_the_same_amount_is_detected(db: Path):
    _wallet(db)
    for day in ("2026-09-12", "2026-10-12", "2026-11-12"):
        _spend(db, "NETFLIX.COM 4471", 9_990, day)

    result = recurring.detect(db, TODAY)

    [item] = result["items"]
    assert item["amount"] == 9_990
    assert item["charges"] == 3
    assert item["last_date"] == "2026-11-12"
    assert item["next_date"] == "2026-12-12"
    assert item["overdue"] is True  # December 12th has passed and nothing came
    assert item["search"] == "NETFLIX.COM"
    assert result["totals"] == {"monthly": 9_990, "yearly": 119_880, "count": 1}


def test_a_price_change_within_ten_percent_still_counts_and_uses_the_latest(db: Path):
    _wallet(db)
    for day, amount in (("2026-09-10", 10_000), ("2026-10-10", 10_500), ("2026-11-10", 10_900)):
        _spend(db, "Gimnasio Alfa", amount, day)

    [item] = recurring.detect(db, TODAY)["items"]

    assert (item["amount"], item["charges"]) == (10_900, 3)


def test_an_amount_that_jumps_more_than_ten_percent_breaks_the_pattern(db: Path):
    _wallet(db)
    for day, amount in (("2026-09-10", 10_000), ("2026-10-10", 10_000), ("2026-11-10", 15_000)):
        _spend(db, "Servicio Beta", amount, day)

    assert _names(db) == []


def test_two_charges_are_enough_but_one_is_not(db: Path):
    _wallet(db)
    _spend(db, "Hosting Gamma", 5_000, "2026-10-12")
    assert _names(db) == []

    _spend(db, "Hosting Gamma", 5_000, "2026-11-12")
    assert _names(db) == ["Hosting Gamma"]


def test_frequent_shopping_is_not_a_subscription(db: Path):
    _wallet(db)
    for day, amount in (
        ("2026-11-02", 23_400),
        ("2026-11-09", 31_900),
        ("2026-11-16", 18_250),
        ("2026-11-23", 40_100),
        ("2026-11-30", 27_800),
    ):
        _spend(db, "SUPERMERCADO ALFA 0123", amount, day)

    assert _names(db) == []


def test_weekly_charges_of_the_same_amount_are_not_monthly(db: Path):
    _wallet(db)
    for day in ("2026-11-03", "2026-11-10", "2026-11-17", "2026-11-24"):
        _spend(db, "Pasaje Metro", 800, day)

    assert _names(db) == []


def test_a_subscription_that_stopped_is_not_a_commitment(db: Path):
    _wallet(db)
    for day in ("2026-04-05", "2026-05-05", "2026-06-05"):
        _spend(db, "Revista Delta", 4_000, day)

    assert _names(db) == []


def test_only_confirmed_history_counts(db: Path):
    _wallet(db)
    for day in ("2026-10-05", "2026-11-05"):
        _spend(db, "Streaming Epsilon", 7_000, day, status="to_review")

    assert _names(db) == []


def test_a_month_end_charge_keeps_its_rhythm(db: Path):
    _wallet(db)
    for day in ("2026-08-31", "2026-09-30", "2026-10-31"):
        _spend(db, "Arriendo bodega", 60_000, day)

    [item] = recurring.detect(db, date(2026, 11, 20))["items"]

    assert (item["next_date"], item["overdue"]) == ("2026-11-30", False)


def test_the_total_adds_up_every_active_commitment_next_charge_first(db: Path):
    _wallet(db)
    for day in ("2026-10-20", "2026-11-20"):
        _spend(db, "Nube Zeta", 3_000, day)
    for day in ("2026-10-08", "2026-11-08"):
        _spend(db, "Plan Telefono", 12_000, day)

    result = recurring.detect(db, TODAY)

    assert [i["name"] for i in result["items"]] == ["Plan Telefono", "Nube Zeta"]
    assert result["totals"]["monthly"] == 15_000
    assert result["totals"]["yearly"] == 180_000


def test_the_reconciliation_adjustment_is_never_a_subscription(db: Path):
    _wallet(db)
    for day in ("2026-10-05", "2026-11-05"):
        _spend(db, "Ajuste de conciliación", 500, day)

    assert _names(db) == []


def test_a_dismissed_expense_leaves_the_list_and_can_come_back(db: Path):
    _wallet(db)
    for day in ("2026-10-12", "2026-11-12"):
        _spend(db, "Lavanderia Sur", 6_000, day)

    recurring.mark(db, "dismissed", key=None, description="Lavanderia Sur")
    result = recurring.detect(db, TODAY)
    assert result["items"] == []
    assert result["dismissed"] == [{"key": "lavanderia sur", "label": "Lavanderia Sur"}]

    from sigma.db import recurring as marks

    marks.clear_mark(db, "lavanderia sur")
    assert _names(db) == ["Lavanderia Sur"]


def test_a_confirmed_expense_shows_even_when_the_pattern_is_loose(db: Path):
    _wallet(db)
    _spend(db, "Seguro Omega", 20_000, "2026-09-03")
    _spend(db, "Seguro Omega", 31_000, "2026-11-20")
    assert _names(db) == []

    recurring.mark(db, "confirmed", key=None, description="Seguro Omega")
    [item] = recurring.detect(db, TODAY)["items"]

    assert (item["name"], item["amount"], item["status"]) == ("Seguro Omega", 31_000, "confirmed")


def test_add_month_clamps_to_the_shorter_month():
    assert recurring.add_month(date(2026, 1, 31)) == date(2026, 2, 28)
    assert recurring.add_month(date(2026, 12, 15)) == date(2027, 1, 15)


def test_history_search_stops_at_the_first_word_with_digits():
    assert recurring.history_search("JUMBO 0123 SANTIAGO") == "JUMBO"
    assert recurring.history_search("7-Eleven") == "7-Eleven"


def test_recurring_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SIGMA_SETTINGS_DIR", str(tmp_path / "config"))
    client = TestClient(app)
    client.post("/api/database/create", json={"path": str(tmp_path / "finanzas.db")})
    client.post(
        "/api/accounts",
        json={"id": "cta", "name": "Cuenta", "kind": "debit", "balance": 1_000_000},
    )
    for month in ("2026-09", "2026-10", "2026-11"):
        client.post(
            "/api/movements",
            json={
                "kind": "expense",
                "amount": 4_990,
                "description": "Musica Sigma",
                "account_id": "cta",
                "date": f"{month}-14",
                "review_status": "confirmed",
            },
        )

    assert client.get("/api/recurring").status_code == 200

    marked = client.post(
        "/api/recurring/marks", json={"status": "dismissed", "description": "Musica Sigma"}
    )
    assert marked.json()["key"] == "musica sigma"
    assert client.get("/api/recurring").json()["dismissed"][0]["key"] == "musica sigma"

    assert client.delete("/api/recurring/marks", params={"key": "musica sigma"}).status_code == 204
    assert client.get("/api/recurring").json()["dismissed"] == []

    assert client.post("/api/recurring/marks", json={"status": "confirmed"}).status_code == 422

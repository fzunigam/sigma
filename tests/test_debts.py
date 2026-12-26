"""Me deben: a register of what other people owe, apart from everything else."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sigma.api import app
from sigma.db import debts
from sigma.db.errors import NotFound, ValidationError


def test_a_debt_is_cleaned_and_dated_today_by_default(db: Path):
    debt = debts.create_debt(db, "  Persona   Uno ", 12_000, " Entradas  concierto ")

    assert (debt["person"], debt["note"]) == ("Persona Uno", "Entradas concierto")
    assert debt["date"] == debts.today()
    assert debt["paid_at"] is None


@pytest.mark.parametrize(("person", "amount"), [("   ", 1_000), ("Uno", 0), ("Uno", -5)])
def test_a_debt_needs_someone_and_an_amount(db: Path, person: str, amount: int):
    with pytest.raises(ValidationError):
        debts.create_debt(db, person, amount)
    kept = debts.create_debt(db, "Dos", 2_000)
    with pytest.raises(ValidationError):
        debts.update_debt(db, kept["id"], person=person, amount=amount)

    assert debts.list_debts(db) == [kept]


def test_editing_changes_only_what_is_given(db: Path):
    debt = debts.create_debt(db, "Uno", 10_000, "Almuerzo", "2026-12-01")

    edited = debts.update_debt(db, debt["id"], amount=4_000)

    assert edited == {**debt, "amount": 4_000}
    assert debts.update_debt(db, debt["id"], note="")["note"] == ""


def test_settling_keeps_the_first_date_and_can_be_taken_back(db: Path, monkeypatch):
    debt = debts.create_debt(db, "Uno", 10_000)
    monkeypatch.setattr(debts, "today", lambda: "2026-12-20")
    assert debts.set_paid(db, debt["id"], True)["paid_at"] == "2026-12-20"
    monkeypatch.setattr(debts, "today", lambda: "2026-12-25")
    assert debts.set_paid(db, debt["id"], True)["paid_at"] == "2026-12-20"

    assert debts.set_paid(db, debt["id"], False) == debt


def test_a_deleted_debt_is_gone(db: Path):
    debt = debts.create_debt(db, "Uno", 10_000)
    debts.delete_debt(db, debt["id"])

    assert debts.list_debts(db) == []
    with pytest.raises(NotFound):
        debts.set_paid(db, debt["id"], True)


def test_debts_over_the_api_change_nothing_else(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SIGMA_SETTINGS_DIR", str(tmp_path / "settings"))
    api = TestClient(app)
    api.post("/api/database/create", json={"path": str(tmp_path / "finanzas.db")})
    api.post(
        "/api/accounts",
        json={"id": "wallet", "name": "Efectivo", "kind": "debit", "balance": 100_000},
    )
    api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 5_000, "description": "Taxi", "account_id": "wallet"},
    )
    untouched = ("/api/summary", "/api/movements", "/api/reports/overview", "/api/claims")
    before = [api.get(path).json() for path in untouched]

    created = api.post("/api/debts", json={"person": "Uno", "amount": 30_000})
    assert created.status_code == 201
    url = f"/api/debts/{created.json()['id']}"
    assert api.patch(url, json={"note": "Cena"}).json()["note"] == "Cena"
    assert api.put(f"{url}/paid", json={"paid": True}).json()["paid_at"]
    assert [d["person"] for d in api.get("/api/debts").json()] == ["Uno"]
    assert [api.get(path).json() for path in untouched] == before
    assert api.delete(url).status_code == 204
    assert [api.get(path).json() for path in untouched] == before

    refused = api.post("/api/debts", json={"person": " ", "amount": 1})
    assert (refused.status_code, refused.json()["detail"]) == (400, "Escribe quién te debe.")
    assert api.patch(url, json={"amount": 1}).status_code == 404

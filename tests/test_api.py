from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sigma import database, updates
from sigma.api import app
from sigma.db import accounts, movements


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SIGMA_SETTINGS_DIR", str(tmp_path / "config"))


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def api(client: TestClient, tmp_path: Path) -> TestClient:
    """A client with a database open and one debit account ready."""
    client.post("/api/database/create", json={"path": str(tmp_path / "finanzas.db")})
    client.post(
        "/api/accounts",
        json={"id": "wallet", "name": "Efectivo", "kind": "debit", "balance": 100_000},
    )
    return client


# --- Database file ---------------------------------------------------------


def test_status_before_anything_is_chosen(client: TestClient):
    body = client.get("/api/database").json()
    assert body["is_open"] is False
    assert body["path"] is None
    assert body["version"]


def test_create_and_report_open(client: TestClient, tmp_path: Path):
    path = tmp_path / "finanzas.db"
    body = client.post("/api/database/create", json={"path": str(path)}).json()

    assert body["is_open"] is True
    assert body["name"] == "finanzas"
    assert database.current() == path


def test_creating_over_existing_data_is_a_400(client: TestClient, tmp_path: Path):
    path = tmp_path / "finanzas.db"
    client.post("/api/database/create", json={"path": str(path)})

    response = client.post("/api/database/create", json={"path": str(path)})
    assert response.status_code == 400
    assert "Ya existe" in response.json()["detail"]


def test_opening_a_stray_file_is_a_400(client: TestClient, tmp_path: Path):
    stray = tmp_path / "notas.db"
    stray.write_text("no soy sqlite")

    response = client.post("/api/database/open", json={"path": str(stray)})
    assert response.status_code == 400


def test_working_without_a_database_is_a_400(client: TestClient):
    response = client.get("/api/summary")
    assert response.status_code == 400
    assert "No hay una base de datos abierta" in response.json()["detail"]


def test_restore_round_trip(api: TestClient, tmp_path: Path):
    from sigma.db import connection

    path = database.current()
    snapshot = connection.create_backup(path)
    api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 40_000, "description": "Error"},
    )

    api.post("/api/database/restore", json={"path": str(snapshot)})

    assert api.get("/api/summary").json()["totals"]["available"] == 100_000


def test_theme_is_persisted(client: TestClient):
    assert client.put("/api/theme", json={"theme": "light"}).json()["theme"] == "light"
    assert client.get("/api/database").json()["theme"] == "light"
    assert client.put("/api/theme", json={"theme": "neon"}).status_code == 422


# --- New versions ----------------------------------------------------------


def test_update_check_reports_a_newer_release(client: TestClient, monkeypatch):
    monkeypatch.setattr(updates, "_cached", None)
    monkeypatch.setattr(
        updates, "latest_release", lambda: {"version": "9.0.0", "download_url": "https://x"}
    )

    body = client.get("/api/update").json()

    assert body["available"] is True
    assert body["latest"] == "9.0.0"


def test_update_check_answers_normally_without_internet(client: TestClient, monkeypatch):
    """No connection is not an error: the app must keep working offline."""
    monkeypatch.setattr(updates, "_cached", None)
    monkeypatch.setattr(updates, "latest_release", lambda: None)

    response = client.get("/api/update")

    assert response.status_code == 200
    assert response.json()["available"] is False


def test_installing_from_source_is_refused_in_spanish(client: TestClient):
    """Running from a checkout there is no bundle to replace."""
    response = client.post("/api/update/install")

    assert response.status_code == 400
    assert "código fuente" in response.json()["detail"]


# --- Accounts --------------------------------------------------------------


def test_account_lifecycle(api: TestClient):
    created = api.post(
        "/api/accounts",
        json={"id": "card", "name": "Tarjeta", "kind": "credit", "credit_limit": 500_000},
    )
    assert created.status_code == 201
    assert created.json()["available"] == 500_000

    renamed = api.patch("/api/accounts/card", json={"name": "Tarjeta Banco"})
    assert renamed.json()["name"] == "Tarjeta Banco"

    reidentified = api.put("/api/accounts/card/id", json={"id": "visa"})
    assert reidentified.json()["id"] == "visa"

    assert api.delete("/api/accounts/visa").status_code == 204
    assert [a["id"] for a in api.get("/api/accounts").json()] == ["wallet"]


def test_duplicate_account_is_a_400(api: TestClient):
    response = api.post(
        "/api/accounts", json={"id": "wallet", "name": "Otra", "kind": "debit"}
    )
    assert response.status_code == 400


def test_unknown_account_is_a_404(api: TestClient):
    assert api.patch("/api/accounts/nope", json={"name": "X"}).status_code == 404
    assert api.delete("/api/accounts/nope").status_code == 404


def test_invalid_account_payload_is_a_422(api: TestClient):
    assert (
        api.post("/api/accounts", json={"id": "x", "name": "X", "kind": "ahorro"}).status_code
        == 422
    )


# --- Movements -------------------------------------------------------------


def test_movement_updates_the_summary(api: TestClient):
    response = api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 30_000, "description": "Supermercado"},
    )
    assert response.status_code == 201

    summary = api.get("/api/summary").json()
    assert summary["totals"]["available"] == 70_000
    assert summary["to_review"] == 1
    assert summary["recent"][0]["description"] == "Supermercado"


def test_movement_falls_back_to_the_only_account(api: TestClient):
    body = api.post(
        "/api/movements", json={"kind": "expense", "amount": 1_000, "description": "Café"}
    ).json()
    assert body["account_id"] == "wallet"


def test_movement_falls_back_to_the_configured_default(api: TestClient):
    api.post(
        "/api/accounts",
        json={"id": "bank", "name": "Banco", "kind": "debit", "balance": 50_000},
    )
    api.put(
        "/api/preferences",
        json={"default_expense_account": "bank", "default_income_account": "wallet"},
    )

    expense = api.post(
        "/api/movements", json={"kind": "expense", "amount": 2_000, "description": "Café"}
    ).json()
    income = api.post(
        "/api/movements", json={"kind": "income", "amount": 5_000, "description": "Sueldo"}
    ).json()

    assert expense["account_id"] == "bank"
    assert income["account_id"] == "wallet"


def test_ambiguous_account_is_rejected(api: TestClient):
    api.post("/api/accounts", json={"id": "bank", "name": "Banco", "kind": "debit"})
    response = api.post(
        "/api/movements", json={"kind": "expense", "amount": 1_000, "description": "Café"}
    )
    assert response.status_code == 400
    assert "Elige una cuenta" in response.json()["detail"]


def test_overspending_is_a_400_with_a_readable_message(api: TestClient):
    response = api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 999_999, "description": "Imposible"},
    )
    assert response.status_code == 400
    assert "Saldo insuficiente" in response.json()["detail"]


def test_pending_flag_can_be_toggled(api: TestClient):
    movement = api.post(
        "/api/movements", json={"kind": "expense", "amount": 1_000, "description": "Café"}
    ).json()

    api.put(f"/api/movements/{movement['id']}/review", json={"review_status": "confirmed"})
    assert api.get("/api/summary").json()["to_review"] == 0


def test_delete_movement_restores_the_balance(api: TestClient):
    movement = api.post(
        "/api/movements", json={"kind": "expense", "amount": 30_000, "description": "Error"}
    ).json()

    assert api.delete(f"/api/movements/{movement['id']}").status_code == 204
    assert api.get("/api/summary").json()["totals"]["available"] == 100_000


def test_movements_can_be_filtered_by_month(api: TestClient):
    api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 1_000, "description": "Enero", "date": "2026-01-10"},
    )
    api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 2_000, "description": "Marzo", "date": "2026-03-10"},
    )

    rows = api.get("/api/movements", params={"month": "2026-03"}).json()
    assert [row["description"] for row in rows] == ["Marzo"]


def test_bad_date_format_is_a_422(api: TestClient):
    response = api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 1_000, "description": "X", "date": "10-03-2026"},
    )
    assert response.status_code == 422


# --- Transfers -------------------------------------------------------------


def test_transfer_moves_money_between_accounts(api: TestClient):
    api.post("/api/accounts", json={"id": "bank", "name": "Banco", "kind": "debit"})
    response = api.post(
        "/api/transfers",
        json={"from_account": "wallet", "to_account": "bank", "amount": 40_000},
    )
    assert response.status_code == 201

    balances = {a["id"]: a["balance"] for a in api.get("/api/accounts").json()}
    assert balances == {"wallet": 60_000, "bank": 40_000}


def test_transfer_is_excluded_from_the_month_totals(api: TestClient):
    api.post("/api/accounts", json={"id": "bank", "name": "Banco", "kind": "debit"})
    api.post(
        "/api/transfers",
        json={"from_account": "wallet", "to_account": "bank", "amount": 40_000},
    )

    month = api.get("/api/summary").json()["month"]
    assert month["income"] == 0 and month["expense"] == 0


def test_transfer_from_a_credit_card_is_a_400(api: TestClient):
    api.post(
        "/api/accounts",
        json={"id": "card", "name": "Tarjeta", "kind": "credit", "credit_limit": 100_000},
    )
    response = api.post(
        "/api/transfers",
        json={"from_account": "card", "to_account": "wallet", "amount": 1_000},
    )
    assert response.status_code == 400


def test_delete_transfer_reverses_it(api: TestClient):
    api.post("/api/accounts", json={"id": "bank", "name": "Banco", "kind": "debit"})
    transfer = api.post(
        "/api/transfers",
        json={"from_account": "wallet", "to_account": "bank", "amount": 40_000},
    ).json()

    assert api.delete(f"/api/transfers/{transfer['id']}").status_code == 204
    assert api.get("/api/summary").json()["totals"]["available"] == 100_000


# --- Reconciliations -------------------------------------------------------


def test_reconciliation_flow(api: TestClient):
    api.post(
        "/api/movements",
        json={"kind": "income", "amount": 500_000, "description": "Sueldo", "date": "2026-12-01"},
    )
    api.post(
        "/api/movements",
        json={
            "kind": "expense",
            "amount": 120_000,
            "description": "Arriendo",
            "date": "2026-12-02",
        },
    )

    preview = api.get("/api/reconciliations/preview", params={"account_id": "wallet"}).json()
    assert preview["calculated_balance"] == 480_000
    assert preview["to_review_count"] == 2
    assert preview["statement"] is None

    result = api.post(
        "/api/reconciliations",
        json={"account_id": "wallet", "statement_balance": 480_500, "adjust": True},
    ).json()
    assert result["net_amount"] == 380_000 + 500
    assert result["difference"] == 500
    assert result["calculated_balance"] == 480_000
    assert result["adjusted"] is True

    closed = api.get(f"/api/reconciliations/{result['id']}/movements").json()
    assert {row["description"] for row in closed} == {
        "Sueldo",
        "Arriendo",
        "Ajuste de conciliación",
    }
    assert api.get("/api/summary").json()["to_review"] == 0
    assert api.get("/api/summary").json()["last_reconciled"] == {"wallet": result["date"]}

    history = api.get("/api/reconciliations", params={"account_id": "wallet"}).json()
    assert [row["id"] for row in history] == [result["id"]]
    assert history[0]["account_name"] == "Efectivo"


def test_reconciliation_needs_an_account_and_a_balance(api: TestClient):
    assert api.post("/api/reconciliations").status_code == 422
    assert api.post("/api/reconciliations", json={"account_id": "wallet"}).status_code == 422


def test_reconciliation_refusals_are_readable_400s(api: TestClient):
    negative = api.post(
        "/api/reconciliations", json={"account_id": "wallet", "statement_balance": -1}
    )
    assert negative.status_code == 422

    future = api.post(
        "/api/reconciliations",
        json={"account_id": "wallet", "statement_balance": 0, "date": "2999-01-01"},
    )
    assert future.status_code == 400
    assert "futura" in future.json()["detail"]


def test_reconciling_an_unknown_account_is_a_404(api: TestClient):
    response = api.post(
        "/api/reconciliations", json={"account_id": "nope", "statement_balance": 0}
    )
    assert response.status_code == 404
    assert api.get("/api/reconciliations/preview", params={"account_id": "nope"}).status_code == 404


def test_unknown_reconciliation_is_a_404(api: TestClient):
    assert api.get("/api/reconciliations/nope/movements").status_code == 404


def test_the_movements_list_can_be_narrowed_to_one_reconciliation(api: TestClient):
    api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 1_000, "description": "Café", "date": "2026-12-01"},
    )
    result = api.post(
        "/api/reconciliations", json={"account_id": "wallet", "statement_balance": 99_000}
    ).json()

    rows = api.get("/api/movements", params={"reconciliation_id": result["id"]}).json()

    assert [row["description"] for row in rows] == ["Café"]


# --- Preferences -----------------------------------------------------------


def test_preferences_round_trip(api: TestClient):
    body = api.put(
        "/api/preferences",
        json={"default_expense_account": "wallet", "default_income_account": "wallet"},
    ).json()
    assert body["default_expense_account"] == "wallet"
    assert api.get("/api/preferences").json() == body


def test_preferences_reject_an_unknown_account(api: TestClient):
    response = api.put(
        "/api/preferences",
        json={"default_expense_account": "fantasma", "default_income_account": ""},
    )
    assert response.status_code == 404


# --- Totals ----------------------------------------------------------------


def test_totals_separate_cash_from_card_debt(api: TestClient):
    api.post(
        "/api/accounts",
        json={"id": "card", "name": "Tarjeta", "kind": "credit", "credit_limit": 500_000},
    )
    db = database.current()
    movements.create_movement(db, "expense", 80_000, "Notebook", "card")

    totals = api.get("/api/summary").json()["totals"]
    assert totals == {"available": 100_000, "debt": 80_000, "net": 20_000}


def test_summary_hides_deleted_accounts(api: TestClient):
    db = database.current()
    accounts.create_account(db, "old", "Antigua", "debit", balance=5_000)
    accounts.delete_account(db, "old")

    summary = api.get("/api/summary").json()
    assert [a["id"] for a in summary["accounts"]] == ["wallet"]
    assert summary["totals"]["available"] == 100_000


# --- Editing ---------------------------------------------------------------


def test_movement_can_be_edited(api: TestClient):
    created = api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 30_000, "description": "Supermercdo"},
    ).json()

    response = api.patch(
        f"/api/movements/{created['id']}",
        json={"description": "Supermercado", "amount": 25_000},
    )

    assert response.status_code == 200
    assert response.json()["description"] == "Supermercado"
    assert api.get("/api/summary").json()["totals"]["available"] == 75_000


def test_editing_only_touches_the_fields_that_were_sent(api: TestClient):
    created = api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 30_000, "description": "Feria", "date": "2026-02-03"},
    ).json()

    edited = api.patch(f"/api/movements/{created['id']}", json={"amount": 31_000}).json()

    assert edited["date"] == "2026-02-03"
    assert edited["description"] == "Feria"


def test_editing_beyond_the_balance_is_a_400_with_a_readable_message(api: TestClient):
    created = api.post(
        "/api/movements", json={"kind": "expense", "amount": 1_000, "description": "Café"}
    ).json()

    response = api.patch(f"/api/movements/{created['id']}", json={"amount": 500_000})

    assert response.status_code == 400
    assert "Saldo insuficiente" in response.json()["detail"]


def test_editing_an_unknown_movement_is_a_404(api: TestClient):
    assert api.patch("/api/movements/nope", json={"amount": 1}).status_code == 404


def test_editing_with_an_invalid_payload_is_a_422(api: TestClient):
    created = api.post(
        "/api/movements", json={"kind": "expense", "amount": 1_000, "description": "Café"}
    ).json()

    assert api.patch(f"/api/movements/{created['id']}", json={"amount": 0}).status_code == 422
    assert (
        api.patch(f"/api/movements/{created['id']}", json={"kind": "otro"}).status_code == 422
    )


def test_transfer_carries_and_edits_its_description(api: TestClient):
    api.post("/api/accounts", json={"id": "bank", "name": "Banco", "kind": "debit"})
    created = api.post(
        "/api/transfers",
        json={
            "from_account": "wallet",
            "to_account": "bank",
            "amount": 10_000,
            "description": "Ahorro",
        },
    ).json()

    assert created["description"] == "Ahorro"

    edited = api.patch(
        f"/api/transfers/{created['id']}", json={"description": "Ahorro del mes", "amount": 5_000}
    ).json()

    assert edited["description"] == "Ahorro del mes"
    assert api.get("/api/summary").json()["totals"]["available"] == 100_000


def test_editing_an_unknown_transfer_is_a_404(api: TestClient):
    assert api.patch("/api/transfers/nope", json={"amount": 1}).status_code == 404


# --- Searching -------------------------------------------------------------


def test_movements_can_be_searched(api: TestClient):
    for description, date in (("Dentista", "2025-02-11"), ("Supermercado", "2026-06-30")):
        api.post(
            "/api/movements",
            json={"kind": "expense", "amount": 1_000, "description": description, "date": date},
        )

    found = api.get("/api/movements", params={"search": "dentista"}).json()

    assert [item["description"] for item in found] == ["Dentista"]


def test_search_reaches_past_the_current_month(api: TestClient):
    api.post(
        "/api/movements",
        json={
            "kind": "expense",
            "amount": 1_000,
            "description": "Café",
            "date": "2024-01-02",
        },
    )

    assert len(api.get("/api/movements", params={"search": "cafe"}).json()) == 1


# --- Categories, review and bulk --------------------------------------------


def test_categories_crud(api: TestClient):
    created = api.post(
        "/api/categories", json={"name": "Cafés", "kind": "expense", "color": "blue"}
    )
    assert created.status_code == 201
    cat_id = created.json()["id"]

    names = [c["name"] for c in api.get("/api/categories").json()]
    assert "Cafés" in names and "Supermercado" in names  # starting set on a new file

    patched = api.patch(f"/api/categories/{cat_id}", json={"name": "Café y té", "color": "sky"})
    assert patched.json()["name"] == "Café y té" and patched.json()["color"] == "sky"

    assert api.delete(f"/api/categories/{cat_id}").status_code == 204
    assert cat_id not in [c["id"] for c in api.get("/api/categories").json()]
    archived = api.get("/api/categories", params={"include_archived": True}).json()
    assert cat_id in [c["id"] for c in archived]

    restored = api.put(f"/api/categories/{cat_id}/restore")
    assert restored.json()["deleted_at"] is None


def test_category_errors_are_readable(api: TestClient):
    api.post("/api/categories", json={"name": "Cafés"})
    clash = api.post("/api/categories", json={"name": "cafes"})
    assert clash.status_code == 400 and "Ya existe" in clash.json()["detail"]

    assert api.patch("/api/categories/ghost", json={"name": "X"}).status_code == 404
    bad = api.post("/api/categories", json={"name": "A", "color": "green"})
    assert bad.status_code == 400 and "color" in bad.json()["detail"]


def test_default_categories_endpoint_never_overwrites(api: TestClient):
    before = api.get("/api/categories").json()
    result = api.post("/api/categories/defaults").json()
    assert result["added"] == 0 and len(result["categories"]) == len(before)


def test_movement_with_category_notes_and_review(api: TestClient):
    cat = api.post("/api/categories", json={"name": "Cafés"}).json()
    created = api.post(
        "/api/movements",
        json={
            "kind": "expense", "amount": 2_500, "description": "Café",
            "category_id": cat["id"], "notes": "con Ana", "review_status": "to_review",
        },
    ).json()
    assert created["category_name"] == "Cafés" and created["review_status"] == "to_review"

    confirmed = api.put(
        f"/api/movements/{created['id']}/review", json={"review_status": "confirmed"}
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["review_status"] == "confirmed" and confirmed.json()["pending"] == 0

    cleared = api.patch(f"/api/movements/{created['id']}", json={"category_id": None})
    assert cleared.json()["category_id"] is None


def test_review_status_must_be_valid(api: TestClient):
    created = api.post(
        "/api/movements", json={"kind": "expense", "amount": 1_000, "description": "A"}
    ).json()
    response = api.put(f"/api/movements/{created['id']}/review", json={"review_status": "x"})
    assert response.status_code == 422


def test_listing_filters_and_counts(api: TestClient):
    cat = api.post("/api/categories", json={"name": "Cafés"}).json()
    api.post(
        "/api/movements",
        json={"kind": "expense", "amount": 1_000, "description": "Café",
              "category_id": cat["id"], "review_status": "confirmed", "date": "2026-12-03"},
    )
    api.post(
        "/api/movements",
        json={"kind": "income", "amount": 5_000, "description": "Venta", "date": "2026-12-04"},
    )

    income = api.get("/api/movements", params={"kind": "income"}).json()
    assert [r["description"] for r in income] == ["Venta"]
    by_cat = api.get("/api/movements", params={"category_id": cat["id"]}).json()
    assert [r["description"] for r in by_cat] == ["Café"]
    assert len(api.get("/api/movements", params={"uncategorized": True}).json()) == 1
    assert len(api.get("/api/movements", params={"review_status": "to_review"}).json()) == 1
    assert api.get("/api/movements", params={"sort": "nope"}).status_code == 400
    assert api.get("/api/movements", params={"date_from": "hoy"}).status_code == 422

    counts = api.get("/api/movements/counts", params={"month": "2026-12"}).json()
    assert counts["all"] == 2 and counts["to_review"] == 1 and counts["uncategorized"] == 1
    assert api.get("/api/summary").json()["to_review"] == 1


def test_bulk_confirm_and_categorise(api: TestClient):
    cat = api.post("/api/categories", json={"name": "Cafés"}).json()
    ids = [
        api.post(
            "/api/movements", json={"kind": "expense", "amount": 1_000, "description": f"M{n}"}
        ).json()["id"]
        for n in range(3)
    ]

    done = api.post(
        "/api/movements/bulk",
        json={"ids": ids, "review_status": "confirmed", "category_id": cat["id"]},
    )
    assert done.json() == {"updated": 3}
    rows = api.get("/api/movements").json()
    assert {r["review_status"] for r in rows} == {"confirmed"}
    assert {r["category_name"] for r in rows} == {"Cafés"}

    # An explicit null clears the category; leaving the key out does not touch it.
    api.post("/api/movements/bulk", json={"ids": ids[:1], "review_status": "to_review"})
    api.post("/api/movements/bulk", json={"ids": ids, "category_id": None})
    assert {r["category_id"] for r in api.get("/api/movements").json()} == {None}


def test_bulk_rejects_empty_and_unknown(api: TestClient):
    assert api.post("/api/movements/bulk", json={"ids": []}).status_code == 422
    nothing = api.post("/api/movements/bulk", json={"ids": ["x"]})
    assert nothing.status_code == 400 and "nada que cambiar" in nothing.json()["detail"]
    ghost = api.post("/api/movements/bulk", json={"ids": ["x"], "review_status": "confirmed"})
    assert ghost.status_code == 404


def test_transfer_review_endpoint(api: TestClient):
    api.post("/api/accounts", json={"id": "bank", "name": "Banco", "kind": "debit"})
    transfer = api.post(
        "/api/transfers",
        json={"from_account": "wallet", "to_account": "bank", "amount": 1_000,
              "notes": "ahorro", "review_status": "to_review"},
    ).json()
    assert transfer["notes"] == "ahorro" and transfer["review_status"] == "to_review"

    done = api.put(f"/api/transfers/{transfer['id']}/review", json={"review_status": "confirmed"})
    assert done.json()["review_status"] == "confirmed"

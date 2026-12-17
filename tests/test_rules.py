from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sigma.api import app
from sigma.db import accounts, categories, movements, rules
from sigma.db.errors import ValidationError
from sigma.services import rules_engine


def _seed(db: Path) -> tuple[str, str]:
    accounts.create_account(db, "cta", "Cuenta Corriente", "debit", balance=500_000)
    accounts.create_account(db, "tc", "Tarjeta", "credit", balance=100_000, credit_limit=1_000_000)
    cats = categories.list_categories(db)
    transporte = next(c["id"] for c in cats if c["name"] == "Transporte")
    super_cat = next(c["id"] for c in cats if c["name"] == "Supermercado")
    return transporte, super_cat


def test_rules_crud_priority_and_validation(db: Path):
    transporte, super_cat = _seed(db)

    r1 = rules.create_rule(
        db,
        name="Copec",
        match_value="COPEC",
        priority=20,
        set_description="Copec",
        set_category_id=transporte,
        auto_confirm=True,
    )
    r2 = rules.create_rule(
        db,
        name="Supermercado",
        match_value="^SUPERMERCADO",
        match_type="regex",
        priority=10,
        set_category_id=super_cat,
    )

    listed = rules.list_rules(db)
    assert [r["id"] for r in listed] == [r2["id"], r1["id"]]
    assert listed[1]["auto_confirm"] is True
    assert listed[1]["category_name"] == "Transporte"

    updated = rules.update_rule(db, r1["id"], priority=5, enabled=False)
    assert updated["priority"] == 5
    assert updated["enabled"] is False
    assert [r["id"] for r in rules.list_rules(db, enabled_only=True)] == [r2["id"]]

    # Invalid regex rejected
    with pytest.raises(ValidationError, match="expresión regular"):
        rules.create_rule(
            db, name="Mala", match_value="[unclosed", match_type="regex", set_description="X"
        )

    # Rule without any action rejected
    with pytest.raises(ValidationError, match="al menos una acción"):
        rules.create_rule(db, name="Vacia", match_value="ALGO")

    rules.delete_rule(db, r1["id"])
    assert len(rules.list_rules(db)) == 1


def test_rule_matching_types_and_filters(db: Path):
    transporte, _ = _seed(db)
    all_rules = [
        rules.create_rule(
            db,
            name="Exacto",
            priority=10,
            match_type="exact",
            match_value="METRO SANTIAGO",
            set_category_id=transporte,
        ),
        rules.create_rule(
            db,
            name="Empieza",
            priority=20,
            match_type="starts_with",
            match_value="COMPRA QR",
            account_id="cta",
            kind_filter="expense",
            set_description="Compra QR",
        ),
        rules.create_rule(
            db,
            name="Contiene",
            priority=30,
            match_type="contains",
            match_value="copec",
            set_description="Copec",
            set_category_id=transporte,
        ),
    ]

    # Case- and accent-insensitive exact match
    m1 = rules_engine.evaluate_rules(
        all_rules, raw_description="metro santiago", account_id="cta", kind="expense"
    )
    assert m1["name"] == "Exacto"

    # Account filter respected
    m2 = rules_engine.evaluate_rules(
        all_rules, raw_description="COMPRA QR COPEC", account_id="tc", kind="expense"
    )
    assert m2["name"] == "Contiene"  # Skipped "Empieza" because account_id is tc

    # Priority order: "Empieza" (20) wins over "Contiene" (30) when account matches
    m3 = rules_engine.evaluate_rules(
        all_rules, raw_description="COMPRA QR COPEC", account_id="cta", kind="expense"
    )
    assert m3["name"] == "Empieza"


def test_apply_rule_retroactively_updates_movements_and_converts_transfers(db: Path):
    transporte, _ = _seed(db)
    m1 = movements.create_movement(
        db,
        "expense",
        25_000,
        "COMPRA QR COPEC SUR",
        "cta",
        date="2026-01-10",
        review_status="to_review",
    )
    m2 = movements.create_movement(
        db,
        "expense",
        30_000,
        "COMPRA QR COPEC NORTE",
        "cta",
        date="2026-01-12",
        review_status="to_review",
    )
    m_trf = movements.create_movement(
        db,
        "expense",
        40_000,
        "Traspaso Internet a T. Crédito",
        "cta",
        date="2026-01-14",
        review_status="to_review",
    )

    r_copec = rules.create_rule(
        db,
        name="Copec",
        match_value="COPEC",
        set_description="Copec",
        set_category_id=transporte,
        auto_confirm=True,
    )
    preview = rules_engine.find_matching_movements(db, r_copec)
    assert preview["count"] == 2

    res = rules_engine.apply_rule_retroactively(db, r_copec["id"])
    assert res == {"updated": 2, "converted_to_transfers": 0}
    assert movements.get_movement(db, m1["id"])["description"] == "Copec"
    assert movements.get_movement(db, m1["id"])["category_id"] == transporte
    assert movements.get_movement(db, m1["id"])["review_status"] == "confirmed"
    assert movements.get_movement(db, m2["id"])["raw_description"] == "COMPRA QR COPEC NORTE"

    # Transfer conversion rule: preserves cta balance and reduces tc debt by 40_000
    before_cta = accounts.get_account(db, "cta")["balance"]
    before_tc = accounts.get_account(db, "tc")["balance"]
    r_trf = rules.create_rule(
        db,
        name="Pago Tarjeta",
        match_value="Traspaso Internet a T. Crédito",
        set_description="Pago tarjeta",
        set_transfer_account_id="tc",
        auto_confirm=True,
    )
    res_trf = rules_engine.apply_rule_retroactively(db, r_trf["id"])
    assert res_trf == {"updated": 0, "converted_to_transfers": 1}
    assert accounts.get_account(db, "cta")["balance"] == before_cta
    assert accounts.get_account(db, "tc")["balance"] == before_tc - 40_000
    assert m_trf["id"] not in {a["id"] for a in movements.list_activity(db)}
    trf_rows = [a for a in movements.list_activity(db) if a["record"] == "transfer"]
    assert len(trf_rows) == 1
    assert trf_rows[0]["to_account_id"] == "tc"


def test_rules_http_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SIGMA_SETTINGS_DIR", str(tmp_path / "config"))
    client = TestClient(app)
    client.post("/api/database/create", json={"path": str(tmp_path / "finanzas.db")})
    client.post(
        "/api/accounts",
        json={"id": "cta", "name": "Cuenta", "kind": "debit", "balance": 100_000},
    )
    cats = client.get("/api/categories").json()
    cat_id = cats[0]["id"]
    client.post(
        "/api/movements",
        json={
            "kind": "expense",
            "amount": 5_000,
            "description": "CAFE CENTRAL",
            "account_id": "cta",
        },
    )

    test_res = client.post(
        "/api/rules/test",
        json={"match_type": "contains", "match_value": "CAFE", "sample_text": "CAFE CENTRAL"},
    )
    assert test_res.status_code == 200
    assert test_res.json()["count"] == 1
    assert test_res.json()["sample_matched"] is True

    created = client.post(
        "/api/rules",
        json={
            "name": "Cafeterías",
            "match_value": "CAFE",
            "set_description": "Café",
            "set_category_id": cat_id,
        },
    )
    assert created.status_code == 201
    rule_id = created.json()["id"]

    matches = client.get(f"/api/rules/{rule_id}/matches").json()
    assert matches["count"] == 1

    applied = client.post(f"/api/rules/{rule_id}/apply").json()
    assert applied["updated"] == 1

    assert client.delete(f"/api/rules/{rule_id}").status_code == 204

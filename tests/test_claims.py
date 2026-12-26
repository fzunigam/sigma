"""Rendiciones: marking movements to be paid back and closing them into a claim."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pdfplumber
import pytest
from fastapi.testclient import TestClient

from sigma.api import app
from sigma.db import accounts, claims, movements, reconciliations, rules, transfers
from sigma.db.connection import transaction
from sigma.db.errors import NotFound, ValidationError
from sigma.services import claim_pdf, rules_engine, transfer_matcher


def _add(db: Path, kind="expense", amount=10_000, description="Taxi", **extra) -> dict:
    extra.setdefault("account_id", "wallet")
    extra.setdefault("date", "2026-12-10")
    return movements.create_movement(db, kind, amount, description, **extra)


def test_a_mark_touches_neither_the_balance_nor_the_review(db: Path, wallet: dict):
    row = _add(db, review_status="to_review")
    before = accounts.get_account(db, "wallet")["balance"]

    marked = movements.update_movement(db, row["id"], to_claim=True)

    assert (marked["to_claim"], marked["review_status"]) == (1, "to_review")
    assert accounts.get_account(db, "wallet")["balance"] == before
    confirmed = movements.set_movement_review(db, row["id"], "confirmed")
    assert confirmed["to_claim"] == 1


def test_a_claim_takes_only_what_is_marked_and_nets_the_advance(db: Path, wallet: dict):
    lunch = _add(db, amount=30_000, to_claim=True)
    advance = _add(db, "income", 12_000, "Anticipo", to_claim=True)
    own = _add(db, amount=5_000, description="Propio")

    claim = claims.create_claim(db, "  Viaje   norte ", "2026-12-20")

    assert (claim["name"], claim["total"], claim["movement_count"]) == ("Viaje norte", 18_000, 2)
    rows = claims.claim_movements(db, claim["id"])
    assert {r["id"] for r in rows} == {lunch["id"], advance["id"]}
    assert {(r["claim_name"], r["claim_date"]) for r in rows} == {("Viaje norte", "2026-12-20")}
    assert claims.count_to_claim(db) == 0
    assert movements.get_movement(db, own["id"])["claim_id"] is None


def test_an_empty_claim_is_refused_and_leaves_nothing_behind(db: Path, wallet: dict):
    _add(db)
    with pytest.raises(ValidationError, match="No hay movimientos por rendir"):
        claims.create_claim(db)
    assert claims.list_claims(db) == []


def test_undoing_a_claim_puts_its_live_movements_back(db: Path, wallet: dict):
    kept, deleted = _add(db, to_claim=True), _add(db, to_claim=True)
    claim = claims.create_claim(db)
    movements.delete_movement(db, deleted["id"])
    assert claims.get_claim(db, claim["id"])["total"] == 20_000  # a snapshot

    claims.undo_claim(db, claim["id"])

    assert [r["id"] for r in movements.list_activity(db, to_claim=True)] == [kept["id"]]
    assert claims.list_claims(db) == []
    with pytest.raises(NotFound):
        claims.undo_claim(db, claim["id"])


def test_a_claimed_movement_cannot_be_claimed_twice(db: Path, wallet: dict):
    taken = _add(db, to_claim=True)
    claims.create_claim(db)
    fresh = _add(db)

    with pytest.raises(ValidationError, match="ya está en una rendición"):
        movements.update_movement(db, taken["id"], to_claim=True)
    with pytest.raises(ValidationError, match="ya está en una rendición"):
        movements.bulk_update(db, [fresh["id"], taken["id"]], to_claim=True)
    assert movements.get_movement(db, fresh["id"])["to_claim"] == 0
    # Correcting anything else is still allowed.
    assert movements.update_movement(db, taken["id"], notes="Boleta 12")["notes"] == "Boleta 12"


def test_marking_a_selection_skips_transfers_but_not_silently(db: Path, wallet: dict):
    accounts.create_account(db, "bank", "Banco", "debit")
    row = _add(db)
    transfer = transfers.create_transfer(db, "wallet", "bank", 1_000)

    movements.bulk_update(db, [row["id"], transfer["id"]], to_claim=True)
    assert [r["id"] for r in movements.list_activity(db, to_claim=True)] == [row["id"]]
    with pytest.raises(ValidationError, match="Los traspasos no se rinden"):
        movements.bulk_update(db, [transfer["id"]], to_claim=True)


def test_reconciling_and_claiming_are_independent(db: Path, wallet: dict):
    row = _add(db, to_claim=True)
    reconciliations.run_reconciliation(db, "wallet", 90_000, "2026-12-15")
    assert movements.get_movement(db, row["id"])["to_claim"] == 1

    claim = claims.create_claim(db)

    after = movements.get_movement(db, row["id"])
    assert after["reconciliation_id"] and after["claim_id"] == claim["id"]


@pytest.mark.parametrize("closed", [False, True])
def test_a_movement_to_claim_never_becomes_a_transfer(db: Path, wallet: dict, closed: bool):
    accounts.create_account(db, "bank", "Banco", "debit")
    out = _add(db, description="TEF cliente", to_claim=True, review_status="to_review")
    into = _add(db, "income", description="TEF", account_id="bank", review_status="to_review")
    if closed:
        claims.create_claim(db)

    assert transfer_matcher.find_suggestions(db) == []
    with pytest.raises(ValidationError, match="por rendir"):
        transfer_matcher.link_movements(db, out["id"], into["id"])
    rule = rules.create_rule(
        db, name="TEF", match_type="contains", match_value="TEF cliente",
        set_transfer_account_id="bank",
    )
    result = rules_engine.apply_rule_retroactively(db, rule["id"])
    assert result["converted_to_transfers"] == 0
    assert movements.get_movement(db, out["id"])["deleted_at"] is None


def test_the_whole_flow_over_the_api(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SIGMA_SETTINGS_DIR", str(tmp_path / "config"))
    api = TestClient(app)
    api.post("/api/database/create", json={"path": str(tmp_path / "finanzas.db")})
    api.post(
        "/api/accounts",
        json={"id": "wallet", "name": "Efectivo", "kind": "debit", "balance": 100_000},
    )
    base = {"kind": "expense", "description": "Taxi", "account_id": "wallet"}
    api.post("/api/movements", json={**base, "amount": 4_000, "to_claim": True})
    second = api.post("/api/movements", json={**base, "amount": 6_000}).json()
    third = api.post("/api/movements", json={**base, "amount": 1_000}).json()
    api.patch(f"/api/movements/{second['id']}", json={"to_claim": True})
    api.post("/api/movements/bulk", json={"ids": [third["id"]], "to_claim": True})
    api.post("/api/movements/bulk", json={"ids": [third["id"]], "to_claim": False})

    assert api.get("/api/summary").json()["to_claim"] == 2
    assert len(api.get("/api/movements", params={"to_claim": True}).json()) == 2

    created = api.post("/api/claims", json={"name": "Diciembre"})
    assert (created.status_code, created.json()["total"]) == (201, 10_000)
    claim_id = created.json()["id"]
    assert [c["id"] for c in api.get("/api/claims").json()] == [claim_id]
    assert len(api.get(f"/api/claims/{claim_id}/movements").json()) == 2

    exported = api.get(f"/api/claims/{claim_id}/pdf")
    assert exported.headers["content-type"] == "application/pdf"
    assert "rendicion-diciembre-" in exported.headers["content-disposition"]

    empty = api.post("/api/claims", json={})
    assert empty.status_code == 400 and "por rendir" in empty.json()["detail"]
    assert api.delete(f"/api/claims/{claim_id}").status_code == 204
    assert api.get("/api/summary").json()["to_claim"] == 2
    assert api.get(f"/api/claims/{claim_id}/movements").status_code == 404


# --- PDF -----------------------------------------------------------------------


def _pages(content: bytes) -> list[str]:
    with pdfplumber.open(BytesIO(content)) as pdf:
        return [page.extract_text() for page in pdf.pages]


def test_the_pdf_has_the_detail_and_the_total_but_nothing_private(db: Path, wallet: dict):
    _add(db, amount=30_000, description="Almuerzo «Ñuñoa» 🍜", notes="secreto", to_claim=True)
    _add(db, "income", 12_000, "Anticipo", date="2026-12-01", to_claim=True)
    claim = claims.create_claim(db, "Viaje / Ñuble", "2026-12-20")

    filename, content = claim_pdf.build_claim_pdf(db, claim["id"])

    assert filename == "rendicion-viaje-nuble-2026-12-20.pdf"
    (text,) = _pages(content)
    for expected in ("Viaje / Ñuble", "20/12/2026", "Almuerzo «Ñuñoa»", "$30.000", "-$12.000",
                     "Total a devolver $18.000"):
        assert expected in text
    assert text.index("Anticipo") < text.index("Almuerzo")  # oldest first
    assert "secreto" not in text and "Efectivo" not in text


def test_a_long_pdf_repeats_its_header_and_keeps_every_row(db: Path, wallet: dict):
    for number in range(60):
        _add(db, amount=100, description=f"Gasto {number:02d} " + "detalle " * 12, to_claim=True)
    claim = claims.create_claim(db)

    pages = _pages(claim_pdf.build_claim_pdf(db, claim["id"])[1])

    assert len(pages) > 1
    assert all("Descripción" in page for page in pages if "Gasto" in page)
    assert sum(page.count("Gasto ") for page in pages) == 60
    assert "$6.000" in pages[-1]


@pytest.mark.parametrize("change", ["edit", "delete"])
def test_a_claim_that_no_longer_adds_up_is_not_exported(db: Path, wallet: dict, change: str):
    row = _add(db, to_claim=True)
    _add(db, to_claim=True)
    claim = claims.create_claim(db)
    if change == "edit":
        movements.update_movement(db, row["id"], amount=1)
    else:
        movements.delete_movement(db, row["id"])

    with pytest.raises(ValidationError, match="ya no suman"):
        claim_pdf.build_claim_pdf(db, claim["id"])


def test_a_claim_with_only_a_total_exports_but_cannot_be_undone(db: Path):
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO claims (id, total, movement_count, date, created_at)"
            " VALUES ('old', 45000, 0, '2026-01-11', 'ts')"
        )

    filename, content = claim_pdf.build_claim_pdf(db, "old")

    assert filename == "rendicion-2026-01-11.pdf"
    assert "$45.000" in _pages(content)[0] and "Sin detalle" in _pages(content)[0]
    with pytest.raises(ValidationError, match="solo guarda el total"):
        claims.undo_claim(db, "old")
    assert len(claims.list_claims(db)) == 1

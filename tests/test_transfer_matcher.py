from __future__ import annotations

from pathlib import Path

import pytest

from sigma.db import accounts, movements, rules
from sigma.db.connection import connect, transaction
from sigma.db.errors import ValidationError
from sigma.services import transfer_matcher
from sigma.services.importer import service as import_service
from tests.fixtures.statements import (
    build_bancoestado_cuentarut_xlsx,
    build_minimal_pdf,
    build_santander_cta_cte_xlsx,
)


@pytest.fixture
def trio(db: Path) -> Path:
    accounts.create_account(db, "cta", "Cuenta Corriente", "debit", balance=500_000)
    accounts.create_account(db, "rut", "CuentaRUT", "debit", balance=50_000)
    accounts.create_account(db, "tc", "Tarjeta", "credit", balance=200_000, credit_limit=2_000_000)
    return db


def _balances(db: Path) -> dict[str, int]:
    return {a["id"]: a["balance"] for a in accounts.list_accounts(db)}


def _move(db, kind, amount, description, account, date, *, digest=None, status="to_review"):
    row = movements.create_movement(
        db, kind, amount, description, account, date=date, review_status=status
    )
    if digest:
        with transaction(db) as conn:
            conn.execute("UPDATE movements SET import_hash = ? WHERE id = ?", (digest, row["id"]))
    return row


def _live_transfers(db: Path) -> list[dict]:
    with connect(db) as conn:
        rows = conn.execute("SELECT * FROM transfers WHERE deleted_at IS NULL").fetchall()
    return [dict(r) for r in rows]


# --- Suggestions ----------------------------------------------------------------


def test_a_charge_and_a_deposit_of_the_same_amount_are_suggested(trio: Path):
    out = _move(trio, "expense", 80_000, "Traspaso a CuentaRUT", "cta", "2026-01-10")
    into = _move(trio, "income", 80_000, "TEF DE CUENTA PRINCIPAL", "rut", "2026-01-11")

    [found] = transfer_matcher.find_suggestions(trio)

    assert found["type"] == "pair"
    assert found["confidence"] == "high"
    assert (found["from_account"], found["to_account"]) == ("Cuenta Corriente", "CuentaRUT")
    assert (found["expense"]["id"], found["income"]["id"]) == (out["id"], into["id"])


def test_without_a_hint_in_the_text_the_match_is_only_possible(trio: Path):
    _move(trio, "expense", 25_000, "Pago Andrea", "cta", "2026-01-10")
    _move(trio, "income", 25_000, "Abono varios", "rut", "2026-01-10")

    [found] = transfer_matcher.find_suggestions(trio)

    assert found["confidence"] == "possible"


@pytest.mark.parametrize(
    ("amount_in", "date_in", "account_in"),
    [
        (80_001, "2026-01-10", "rut"),  # not the exact amount
        (80_000, "2026-01-14", "rut"),  # four days apart
        (80_000, "2026-01-10", "cta"),  # same account
    ],
)
def test_pairs_that_do_not_fit_are_not_suggested(trio: Path, amount_in, date_in, account_in):
    _move(trio, "expense", 80_000, "Traspaso a CuentaRUT", "cta", "2026-01-10")
    _move(trio, "income", amount_in, "TEF DE CUENTA PRINCIPAL", account_in, date_in)

    assert transfer_matcher.find_suggestions(trio) == []


def test_three_days_apart_is_still_a_match(trio: Path):
    _move(trio, "expense", 80_000, "Traspaso", "cta", "2026-01-10")
    _move(trio, "income", 80_000, "TEF", "rut", "2026-01-13")

    assert len(transfer_matcher.find_suggestions(trio)) == 1


def test_a_pair_that_is_already_confirmed_is_left_alone(trio: Path):
    _move(trio, "expense", 80_000, "Traspaso", "cta", "2026-01-10", status="confirmed")
    _move(trio, "income", 80_000, "TEF", "rut", "2026-01-10", status="confirmed")

    assert transfer_matcher.find_suggestions(trio) == []


def test_money_cannot_leave_a_card_as_a_transfer(trio: Path):
    _move(trio, "expense", 80_000, "Compra", "tc", "2026-01-10")
    _move(trio, "income", 80_000, "TEF", "rut", "2026-01-10")

    assert transfer_matcher.find_suggestions(trio) == []


def test_a_card_payment_is_matched_with_the_charge_that_paid_it(trio: Path):
    _move(trio, "expense", 120_000, "Traspaso Internet a T. Crédito", "cta", "2025-12-30")
    _move(trio, "income", 120_000, "MONTO CANCELADO", "tc", "2025-12-28")

    [found] = transfer_matcher.find_suggestions(trio)

    assert (found["from_account"], found["to_account"]) == ("Cuenta Corriente", "Tarjeta")
    assert found["confidence"] == "high"


def test_each_movement_is_offered_to_one_partner_only(trio: Path):
    _move(trio, "expense", 50_000, "Traspaso", "cta", "2026-01-10")
    _move(trio, "income", 50_000, "TEF uno", "rut", "2026-01-10")
    _move(trio, "income", 50_000, "TEF dos", "rut", "2026-01-12")

    assert len(transfer_matcher.find_suggestions(trio)) == 1


def test_reconciled_movements_are_never_suggested(trio: Path):
    out = _move(trio, "expense", 80_000, "Traspaso", "cta", "2026-01-10")
    _move(trio, "income", 80_000, "TEF", "rut", "2026-01-10")
    with transaction(trio) as conn:
        conn.execute(
            "INSERT INTO reconciliations (id, net_amount, movement_count, date, created_at)"
            " VALUES ('r1', 0, 1, '2026-01-31', 'ts')"
        )
        conn.execute("UPDATE movements SET reconciliation_id = 'r1' WHERE id = ?", (out["id"],))

    assert transfer_matcher.find_suggestions(trio) == []


# --- Linking --------------------------------------------------------------------


def test_linking_a_pair_makes_one_transfer_and_keeps_every_balance(trio: Path):
    out = _move(trio, "expense", 80_000, "Traspaso a RUT", "cta", "2026-01-10", digest="h-out")
    into = _move(trio, "income", 80_000, "TEF DE CUENTA", "rut", "2026-01-11", digest="h-in")
    before = _balances(trio)

    transfer = transfer_matcher.link_movements(trio, out["id"], into["id"])

    assert _balances(trio) == before
    assert (transfer["from_account"], transfer["to_account"], transfer["amount"]) == (
        "cta",
        "rut",
        80_000,
    )
    assert (transfer["import_hash"], transfer["secondary_import_hash"]) == ("h-out", "h-in")
    assert transfer["review_status"] == "confirmed"
    rows = movements.list_activity(trio)
    assert [r["record"] for r in rows] == ["transfer"]
    assert rows[0]["linked"] == 1


def test_linking_a_card_payment_lowers_the_debt_once(trio: Path):
    out = _move(trio, "expense", 120_000, "Traspaso a T. Crédito", "cta", "2025-12-30")
    into = _move(trio, "income", 120_000, "MONTO CANCELADO", "tc", "2025-12-28")
    before = _balances(trio)

    transfer_matcher.link_movements(trio, out["id"], into["id"])

    assert _balances(trio) == before  # the card already showed the payment; so did the account


def test_linking_demands_the_same_amount(trio: Path):
    out = _move(trio, "expense", 80_000, "Traspaso", "cta", "2026-01-10")
    into = _move(trio, "income", 79_000, "TEF", "rut", "2026-01-10")

    with pytest.raises(ValidationError, match="montos no coinciden"):
        transfer_matcher.link_movements(trio, out["id"], into["id"])
    assert len(movements.list_activity(trio)) == 2


def test_linking_needs_a_charge_and_a_deposit_in_different_accounts(trio: Path):
    one = _move(trio, "expense", 5_000, "Uno", "cta", "2026-01-10")
    two = _move(trio, "expense", 5_000, "Dos", "rut", "2026-01-10")
    same = _move(trio, "income", 5_000, "Tres", "cta", "2026-01-10")

    with pytest.raises(ValidationError, match="un gasto con un ingreso"):
        transfer_matcher.link_movements(trio, one["id"], two["id"])
    with pytest.raises(ValidationError, match="misma cuenta"):
        transfer_matcher.link_movements(trio, one["id"], same["id"])


def test_unlinking_gives_back_the_two_movements_with_their_hashes(trio: Path):
    out = _move(trio, "expense", 80_000, "Traspaso a RUT", "cta", "2026-01-10", digest="h-out")
    into = _move(trio, "income", 80_000, "TEF DE CUENTA", "rut", "2026-01-11", digest="h-in")
    before = _balances(trio)
    transfer = transfer_matcher.link_movements(trio, out["id"], into["id"])

    ids = transfer_matcher.unlink_transfer(trio, transfer["id"])

    assert _balances(trio) == before
    assert _live_transfers(trio) == []
    expense = movements.get_movement(trio, ids["expense_id"])
    income = movements.get_movement(trio, ids["income_id"])
    assert (expense["account_id"], expense["import_hash"]) == ("cta", "h-out")
    assert (income["account_id"], income["import_hash"]) == ("rut", "h-in")
    assert {expense["review_status"], income["review_status"]} == {"to_review"}


def test_only_a_linked_transfer_can_be_unlinked(trio: Path):
    from sigma.db import transfers

    plain = transfers.create_transfer(trio, "cta", "rut", 1_000)

    with pytest.raises(ValidationError, match="vinculando"):
        transfer_matcher.unlink_transfer(trio, plain["id"])


def test_a_movement_repeating_a_transfer_is_suggested_and_absorbed(trio: Path):
    from sigma.db import transfers

    plain = transfers.create_transfer(
        trio, "cta", "rut", 40_000, date="2026-01-10", review_status="to_review"
    )
    echo = _move(trio, "income", 40_000, "TEF DE CUENTA", "rut", "2026-01-11", digest="h-in")
    before = _balances(trio)  # rut counts the money twice at this point

    [found] = transfer_matcher.find_suggestions(trio)
    assert (found["type"], found["transfer_id"]) == ("absorb", plain["id"])

    merged = transfer_matcher.absorb_movement(trio, plain["id"], echo["id"])

    assert _balances(trio)["rut"] == before["rut"] - 40_000
    assert merged["import_hash"] == "h-in"
    assert movements.list_activity(trio, kind="income") == []


# --- Importing -------------------------------------------------------------------


def _tc_pdf(amount: str = "120.000", day: str = "28/12/25") -> bytes:
    return build_minimal_pdf(
        [
            [
                "ESTADO DE CUENTA TARJETA DE CREDITO SANTANDER",
                "FECHA ESTADO DE CUENTA 15/01/2026",
                "PERIODO FACTURADO DESDE 16/12/2025 HASTA 15/01/2026",
                "CUPO TOTAL $ 2.000.000   CUPO UTILIZADO $ 80.000",
                "1. MOVIMIENTOS TARJETA XXXX-1234",
                f"{day} MONTO CANCELADO $ -{amount}",
                "TOTAL MOVIMIENTOS TARJETA XXXX-1234 $ 0",
            ]
        ]
    )


def _cta_xlsx() -> bytes:
    return build_santander_cta_cte_xlsx(
        rows=[("30/12", "INTERNET", "Traspaso Internet a T. Cr?dito", "1002", 120_000, None, 1)],
        include_commissions_summary=False,
    )


def _commit(db: Path, preview: dict, account_id: str, overrides: dict | None = None) -> dict:
    rows = []
    for r in preview["rows"]:
        match = r["transfer_match"]
        rows.append(
            {
                "date": r["date"],
                "kind": r["kind"],
                "amount": r["amount"],
                "raw_description": r["raw_description"],
                "description": r["description"],
                "action": (overrides or {}).get(r["index"], r["action"]),
                "category_id": r["category_id"],
                "transfer_account_id": r["transfer_account_id"],
                "auto_confirm": r["auto_confirm"],
                "counterpart_type": match["type"] if match else None,
                "counterpart_id": match["id"] if match else None,
            }
        )
    return import_service.commit_import(
        db,
        account_id=account_id,
        source=preview["source"],
        filename=preview["filename"],
        rows=rows,
    )


def test_a_card_payment_row_is_offered_as_the_other_half_of_the_account_charge(trio: Path):
    cta = import_service.preview_import(trio, _cta_xlsx(), "cta.xlsx", account_id="cta")
    _commit(trio, cta, "cta")

    preview = import_service.preview_import(trio, _tc_pdf(), "tc.pdf", account_id="tc")

    [row] = preview["rows"]
    assert row["status"] == "transfer_match"
    assert row["action"] == "link_transfer"
    assert row["transfer_match"]["type"] == "movement"
    assert (row["transfer_match"]["from_account"], row["transfer_match"]["to_account"]) == (
        "Cuenta Corriente",
        "Tarjeta",
    )
    assert preview["counts"]["transfer_match"] == 1
    assert preview["counts"]["card_payment"] == 0


def test_importing_the_second_statement_links_instead_of_duplicating(trio: Path):
    cta = import_service.preview_import(trio, _cta_xlsx(), "cta.xlsx", account_id="cta")
    _commit(trio, cta, "cta")
    cta_after_first = _balances(trio)["cta"]
    tc_preview = import_service.preview_import(trio, _tc_pdf(), "tc.pdf", account_id="tc")

    batch = _commit(trio, tc_preview, "tc")

    assert batch["linked_count"] == 1
    assert batch["imported_count"] == 0
    [transfer] = _live_transfers(trio)
    assert (transfer["from_account"], transfer["to_account"]) == ("cta", "tc")
    assert transfer["import_hash"] and transfer["secondary_import_hash"]
    assert _balances(trio)["cta"] == cta_after_first
    assert _balances(trio)["tc"] == 200_000 - 120_000  # the payment is now on the card

    # Either statement, imported again, finds its row already taken care of.
    again_tc = import_service.preview_import(trio, _tc_pdf(), "tc.pdf", account_id="tc")
    again_cta = import_service.preview_import(trio, _cta_xlsx(), "cta.xlsx", account_id="cta")
    assert [r["status"] for r in again_tc["rows"]] == ["duplicate"]
    assert [r["status"] for r in again_cta["rows"]] == ["duplicate"]


def test_the_row_can_still_be_imported_on_its_own(trio: Path):
    cta = import_service.preview_import(trio, _cta_xlsx(), "cta.xlsx", account_id="cta")
    _commit(trio, cta, "cta")
    tc_preview = import_service.preview_import(trio, _tc_pdf(), "tc.pdf", account_id="tc")

    batch = _commit(trio, tc_preview, "tc", {0: "import"})

    assert batch["imported_count"] == 1
    assert _live_transfers(trio) == []


def test_a_row_takes_the_other_half_of_a_transfer_a_rule_already_made(trio: Path):
    rules.create_rule(
        trio,
        name="Pago tarjeta",
        match_value="Traspaso Internet a T. Crédito",
        set_description="Pago tarjeta",
        set_transfer_account_id="tc",
        auto_confirm=True,
    )
    cta = import_service.preview_import(trio, _cta_xlsx(), "cta.xlsx", account_id="cta")
    _commit(trio, cta, "cta")
    before = _balances(trio)
    [existing] = _live_transfers(trio)

    tc_preview = import_service.preview_import(trio, _tc_pdf(), "tc.pdf", account_id="tc")
    [row] = tc_preview["rows"]
    assert row["transfer_match"]["type"] == "transfer"
    batch = _commit(trio, tc_preview, "tc")

    assert batch["linked_count"] == 1
    [transfer] = _live_transfers(trio)
    assert transfer["id"] == existing["id"]
    assert transfer["secondary_import_hash"] is not None
    assert _balances(trio) == before
    assert movements.list_activity(trio, kind="income") == []


def test_a_second_separate_payment_is_not_taken_for_the_other_half(trio: Path):
    rules.create_rule(
        trio,
        name="Pago tarjeta",
        match_value="Traspaso Internet a T. Crédito",
        set_transfer_account_id="tc",
        auto_confirm=True,
    )
    cta = import_service.preview_import(trio, _cta_xlsx(), "cta.xlsx", account_id="cta")
    _commit(trio, cta, "cta")

    # Another charge of the same amount from the same statement is a new payment.
    second = build_santander_cta_cte_xlsx(
        rows=[
            ("30/12", "INTERNET", "Traspaso Internet a T. Cr?dito", "1002", 120_000, None, 1),
            ("31/12", "INTERNET", "Traspaso Internet a T. Cr?dito", "1003", 120_000, None, 1),
        ],
        include_commissions_summary=False,
    )
    preview = import_service.preview_import(trio, second, "cta2.xlsx", account_id="cta")

    assert [r["status"] for r in preview["rows"]] == ["duplicate", "rule_matched"]
    assert all(r["transfer_match"] is None for r in preview["rows"])


def test_a_stale_counterpart_falls_back_to_a_normal_import(trio: Path):
    cta = import_service.preview_import(trio, _cta_xlsx(), "cta.xlsx", account_id="cta")
    _commit(trio, cta, "cta")
    tc_preview = import_service.preview_import(trio, _tc_pdf(), "tc.pdf", account_id="tc")
    # The charge is deleted between the preview and the commit.
    [charge] = movements.list_activity(trio, kind="expense")
    movements.delete_movement(trio, charge["id"])

    batch = _commit(trio, tc_preview, "tc")

    assert (batch["imported_count"], batch["linked_count"]) == (1, 0)


def test_a_cuentarut_deposit_finds_the_charge_in_the_main_account(trio: Path):
    xlsx = build_santander_cta_cte_xlsx(
        rows=[("09/01", "INTERNET", "TRASPASO A CUENTARUT", "1", 150_000, None, 1)],
        include_commissions_summary=False,
    )
    _commit(trio, import_service.preview_import(trio, xlsx, "c.xlsx", account_id="cta"), "cta")

    preview = import_service.preview_import(
        trio, build_bancoestado_cuentarut_xlsx(), "rut.xlsx", account_id="rut"
    )

    deposit = next(r for r in preview["rows"] if r["amount"] == 150_000)
    assert deposit["status"] == "transfer_match"
    assert deposit["transfer_match"]["confidence"] == "high"
    assert [r["status"] for r in preview["rows"] if r["amount"] != 150_000] == ["new"] * 3


def test_a_deposit_without_a_hint_is_only_a_possible_match_and_imports_by_default(trio: Path):
    xlsx = build_santander_cta_cte_xlsx(
        rows=[("09/01", "INTERNET", "PAGO VARIOS", "1", 150_000, None, 1)],
        include_commissions_summary=False,
    )
    _commit(trio, import_service.preview_import(trio, xlsx, "c.xlsx", account_id="cta"), "cta")
    rut = build_bancoestado_cuentarut_xlsx(
        rows=[("10/01/2026", "1", "ABONO CLIENTE", None, 150_000, 1)], include_footer=False
    )

    [row] = import_service.preview_import(trio, rut, "rut.xlsx", account_id="rut")["rows"]

    assert row["status"] == "transfer_match"
    assert row["transfer_match"]["confidence"] == "possible"
    assert row["action"] == "import"


def test_the_matcher_is_silent_when_nothing_fits(db: Path):
    accounts.create_account(db, "cta", "Cuenta", "debit", balance=10_000)
    assert transfer_matcher.find_suggestions(db) == []
    assert transfer_matcher.has_hint("TEF DE CUENTA")
    assert not transfer_matcher.has_hint("TEFAL ollas")


# --- HTTP ------------------------------------------------------------------------


def test_link_and_unlink_endpoints(tmp_path: Path, monkeypatch):
    from fastapi.testclient import TestClient

    from sigma.api import app

    monkeypatch.setenv("SIGMA_SETTINGS_DIR", str(tmp_path / "config"))
    client = TestClient(app)
    client.post("/api/database/create", json={"path": str(tmp_path / "finanzas.db")})
    for account_id, balance in (("cta", 300_000), ("rut", 0)):
        client.post(
            "/api/accounts",
            json={"id": account_id, "name": account_id, "kind": "debit", "balance": balance},
        )
    out = client.post(
        "/api/movements",
        json={"kind": "expense", "amount": 60_000, "description": "Traspaso", "account_id": "cta",
              "date": "2026-01-10"},
    ).json()
    into = client.post(
        "/api/movements",
        json={"kind": "income", "amount": 60_000, "description": "TEF", "account_id": "rut",
              "date": "2026-01-10"},
    ).json()

    [suggestion] = client.get("/api/transfers/suggestions").json()
    assert suggestion["expense"]["id"] == out["id"]

    linked = client.post(
        "/api/transfers/link", json={"expense_id": out["id"], "income_id": into["id"]}
    )
    assert linked.status_code == 201
    assert client.get("/api/transfers/suggestions").json() == []
    rows = client.get("/api/movements").json()
    assert [(r["record"], r["linked"]) for r in rows] == [("transfer", 1)]

    split = client.post(f"/api/transfers/{linked.json()['id']}/unlink")
    assert split.status_code == 200
    assert len(client.get("/api/movements").json()) == 2

    assert client.post("/api/transfers/link", json={"expense_id": out["id"]}).status_code == 422

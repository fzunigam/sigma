from __future__ import annotations

from pathlib import Path

import pytest

from sigma.db import accounts, movements, transfers
from sigma.db.errors import NotFound, ValidationError


def balance(db: Path, account_id: str) -> int:
    return accounts.get_account(db, account_id)["balance"]


# --- Expenses and income ---------------------------------------------------


def test_expense_lowers_a_debit_balance(db: Path, wallet):
    movements.create_movement(db, "expense", 30_000, "Supermercado", "wallet")
    assert balance(db, "wallet") == 70_000


def test_income_raises_a_debit_balance(db: Path, wallet):
    movements.create_movement(db, "income", 500_000, "Sueldo", "wallet")
    assert balance(db, "wallet") == 600_000


def test_expense_on_a_credit_card_increases_debt(db: Path, card):
    movements.create_movement(db, "expense", 120_000, "Notebook", "card")
    account = accounts.get_account(db, "card")
    assert account["balance"] == 120_000
    assert account["available"] == 380_000


def test_income_on_a_credit_card_pays_it_down(db: Path, card):
    movements.create_movement(db, "expense", 120_000, "Notebook", "card")
    movements.create_movement(db, "income", 20_000, "Abono", "card")
    assert balance(db, "card") == 100_000


def test_expense_beyond_available_funds_is_rejected(db: Path, wallet):
    with pytest.raises(ValidationError, match="Saldo insuficiente"):
        movements.create_movement(db, "expense", 100_001, "Imposible", "wallet")
    assert balance(db, "wallet") == 100_000


def test_expense_beyond_credit_limit_is_rejected(db: Path, card):
    with pytest.raises(ValidationError, match="Cupo insuficiente"):
        movements.create_movement(db, "expense", 500_001, "Imposible", "card")
    assert balance(db, "card") == 0


def test_movement_validation(db: Path, wallet):
    with pytest.raises(ValidationError):
        movements.create_movement(db, "expense", 0, "Cero", "wallet")
    with pytest.raises(ValidationError):
        movements.create_movement(db, "expense", -5, "Negativo", "wallet")
    with pytest.raises(ValidationError):
        movements.create_movement(db, "expense", 100, "   ", "wallet")
    with pytest.raises(ValidationError):
        movements.create_movement(db, "gift", 100, "Tipo raro", "wallet")


def test_movements_are_pending_by_default(db: Path, wallet):
    movement = movements.create_movement(db, "expense", 1_000, "Café", "wallet")
    assert movement["pending"] == 1

    excluded = movements.create_movement(db, "expense", 1_000, "Café", "wallet", pending=False)
    assert excluded["pending"] == 0


def test_pending_flag_can_be_toggled(db: Path, wallet):
    movement = movements.create_movement(db, "expense", 1_000, "Café", "wallet")
    assert movements.set_movement_review(db, movement["id"], "confirmed")["pending"] == 0
    assert movements.set_movement_review(db, movement["id"], "to_review")["pending"] == 1


def test_delete_reverses_the_balance_change(db: Path, wallet, card):
    expense = movements.create_movement(db, "expense", 30_000, "Supermercado", "wallet")
    on_card = movements.create_movement(db, "expense", 50_000, "Notebook", "card")

    movements.delete_movement(db, expense["id"])
    movements.delete_movement(db, on_card["id"])

    assert balance(db, "wallet") == 100_000
    assert balance(db, "card") == 0
    assert movements.list_activity(db) == []


def test_deleted_movement_cannot_be_fetched(db: Path, wallet):
    movement = movements.create_movement(db, "expense", 1_000, "Café", "wallet")
    movements.delete_movement(db, movement["id"])
    with pytest.raises(NotFound):
        movements.get_movement(db, movement["id"])



# --- Listing ---------------------------------------------------------------


def test_activity_mixes_movements_and_transfers_newest_first(db: Path, wallet):
    accounts.create_account(db, "bank", "Banco", "debit", balance=10_000)
    movements.create_movement(db, "expense", 1_000, "Antiguo", "wallet", date="2026-01-05")
    transfers.create_transfer(db, "wallet", "bank", 2_000, date="2026-03-10")
    movements.create_movement(db, "income", 3_000, "Reciente", "wallet", date="2026-05-20")

    activity = movements.list_activity(db)
    assert [row["date"] for row in activity] == ["2026-05-20", "2026-03-10", "2026-01-05"]
    assert [row["record"] for row in activity] == ["movement", "transfer", "movement"]


def test_activity_filters_by_month_and_limit(db: Path, wallet):
    movements.create_movement(db, "expense", 1_000, "Enero", "wallet", date="2026-01-15")
    movements.create_movement(db, "expense", 2_000, "Marzo", "wallet", date="2026-03-01")
    movements.create_movement(db, "expense", 3_000, "Marzo", "wallet", date="2026-03-20")

    assert len(movements.list_activity(db, month="2026-03")) == 2
    assert len(movements.list_activity(db, month="2026-02")) == 0
    assert len(movements.list_activity(db, limit=1)) == 1


def test_transfer_row_names_both_ends(db: Path, wallet):
    accounts.create_account(db, "bank", "Banco", "debit")
    transfers.create_transfer(db, "wallet", "bank", 1_000)
    row = movements.list_activity(db)[0]
    assert row["account_name"] == "Efectivo"
    assert row["to_account_name"] == "Banco"


def test_month_summary_ignores_transfers(db: Path, wallet):
    accounts.create_account(db, "bank", "Banco", "debit")
    movements.create_movement(db, "income", 500_000, "Sueldo", "wallet", date="2026-04-01")
    movements.create_movement(db, "expense", 120_000, "Arriendo", "wallet", date="2026-04-05")
    transfers.create_transfer(db, "wallet", "bank", 50_000, date="2026-04-06")

    assert movements.month_summary(db, "2026-04") == {
        "income": 500_000,
        "expense": 120_000,
        "net": 380_000,
    }


def test_month_summary_of_an_empty_month(db: Path, wallet):
    assert movements.month_summary(db, "2026-12") == {"income": 0, "expense": 0, "net": 0}


# --- Editing ---------------------------------------------------------------


def test_edit_changes_the_amount_and_the_balance(db: Path, wallet):
    movement = movements.create_movement(db, "expense", 30_000, "Supermercado", "wallet")

    edited = movements.update_movement(db, movement["id"], amount=25_000)

    assert edited["amount"] == 25_000
    assert balance(db, "wallet") == 75_000


def test_edit_leaves_untouched_fields_alone(db: Path, wallet):
    movement = movements.create_movement(
        db, "expense", 30_000, "Supermercado", "wallet", date="2026-03-04"
    )

    edited = movements.update_movement(db, movement["id"], description="Feria")

    assert edited["description"] == "Feria"
    assert edited["amount"] == 30_000
    assert edited["date"] == "2026-03-04"
    assert balance(db, "wallet") == 70_000


def test_edit_can_turn_an_expense_into_income(db: Path, wallet):
    movement = movements.create_movement(db, "expense", 20_000, "Devolución", "wallet")

    movements.update_movement(db, movement["id"], kind="income")

    assert balance(db, "wallet") == 120_000


def test_edit_can_move_a_movement_to_another_account(db: Path, wallet, card):
    movement = movements.create_movement(db, "expense", 20_000, "Compra", "wallet")

    movements.update_movement(db, movement["id"], account_id="card")

    assert balance(db, "wallet") == 100_000
    assert balance(db, "card") == 20_000


def test_raising_an_expense_only_needs_the_difference(db: Path, wallet):
    """The old amount is given back before the new one is checked."""
    movement = movements.create_movement(db, "expense", 90_000, "Arriendo", "wallet")

    movements.update_movement(db, movement["id"], amount=95_000)

    assert balance(db, "wallet") == 5_000


def test_edit_beyond_available_funds_is_rejected(db: Path, wallet):
    movement = movements.create_movement(db, "expense", 30_000, "Supermercado", "wallet")

    with pytest.raises(ValidationError, match="Saldo insuficiente"):
        movements.update_movement(db, movement["id"], amount=150_000)

    assert balance(db, "wallet") == 70_000


def test_edit_validates_the_new_values(db: Path, wallet):
    movement = movements.create_movement(db, "expense", 1_000, "Café", "wallet")

    with pytest.raises(ValidationError, match="mayor que cero"):
        movements.update_movement(db, movement["id"], amount=0)
    with pytest.raises(ValidationError, match="descripción"):
        movements.update_movement(db, movement["id"], description="   ")
    with pytest.raises(ValidationError, match="'expense' o 'income'"):
        movements.update_movement(db, movement["id"], kind="transfer")


def test_a_reconciled_movement_cannot_go_back_to_pending(db: Path, wallet):
    from sigma.db import reconciliations

    movement = movements.create_movement(db, "expense", 1_000, "Café", "wallet")
    reconciliations.run_reconciliation(db, "wallet", 99_000)

    with pytest.raises(ValidationError, match="ya fue conciliado"):
        movements.update_movement(db, movement["id"], pending=True)


def test_a_reconciled_movement_can_still_be_corrected(db: Path, wallet):
    from sigma.db import reconciliations

    movement = movements.create_movement(db, "expense", 1_000, "Cafe", "wallet")
    reconciliations.run_reconciliation(db, "wallet", 99_000)

    edited = movements.update_movement(db, movement["id"], description="Café")

    assert edited["description"] == "Café"
    assert edited["pending"] == 0


def test_editing_an_unknown_movement_raises(db: Path, wallet):
    with pytest.raises(NotFound):
        movements.update_movement(db, "nope", amount=1)


# --- Searching -------------------------------------------------------------


def test_search_ignores_case_and_accents(db: Path, wallet):
    movements.create_movement(db, "expense", 1_000, "Café con leche", "wallet")
    movements.create_movement(db, "expense", 2_000, "Almuerzo", "wallet")

    found = movements.list_activity(db, search="cafe")

    assert [item["description"] for item in found] == ["Café con leche"]


def test_search_matches_the_account_name(db: Path, wallet, card):
    movements.create_movement(db, "expense", 1_000, "Compra", "card")
    movements.create_movement(db, "expense", 2_000, "Otra", "wallet")

    found = movements.list_activity(db, search="tarjeta")

    assert [item["description"] for item in found] == ["Compra"]


def test_search_looks_across_every_month(db: Path, wallet):
    movements.create_movement(db, "expense", 1_000, "Dentista", "wallet", date="2025-02-11")
    movements.create_movement(db, "expense", 2_000, "Dentista", "wallet", date="2026-06-30")

    assert len(movements.list_activity(db, search="dentista")) == 2


def test_search_finds_transfers_by_their_note_and_by_the_word(db: Path, wallet):
    accounts.create_account(db, "bank", "Banco", "debit")
    transfers.create_transfer(db, "wallet", "bank", 1_000, description="Ahorro del mes")

    assert len(movements.list_activity(db, search="ahorro")) == 1
    assert len(movements.list_activity(db, search="transferencia")) == 1
    assert len(movements.list_activity(db, search="arriendo")) == 0


def test_search_and_a_blank_term_are_not_the_same(db: Path, wallet):
    movements.create_movement(db, "expense", 1_000, "Café", "wallet")

    assert len(movements.list_activity(db, search="   ")) == 1
    assert len(movements.list_activity(db, search="zzz")) == 0


# --- Categories, notes and review status ------------------------------------


def test_a_movement_carries_category_notes_and_raw_description(db: Path, wallet: dict):
    from sigma.db import categories

    cat = categories.create_category(db, "Cafés", color="blue")
    created = movements.create_movement(
        db, "expense", 2_500, "Café", wallet["id"],
        category_id=cat["id"], notes=" con Ana ", raw_description="COMPRA CAFE 123",
    )

    assert created["category_name"] == "Cafés" and created["category_color"] == "blue"
    assert created["notes"] == "con Ana"
    assert created["raw_description"] == "COMPRA CAFE 123"
    assert created["description"] == "Café"


def test_raw_description_defaults_to_what_was_typed_and_survives_edits(db: Path, wallet: dict):
    created = movements.create_movement(db, "expense", 1_000, "Pan", wallet["id"])
    edited = movements.update_movement(db, created["id"], description="Pan amasado")

    assert edited["raw_description"] == "Pan"


def test_review_status_and_pending_stay_in_step(db: Path, wallet: dict):
    pending = movements.create_movement(db, "expense", 1_000, "A", wallet["id"])
    assert (pending["pending"], pending["review_status"]) == (1, "to_review")

    confirmed = movements.create_movement(
        db, "expense", 1_000, "B", wallet["id"], review_status="confirmed"
    )
    assert (confirmed["pending"], confirmed["review_status"]) == (0, "confirmed")

    legacy = movements.create_movement(db, "expense", 1_000, "C", wallet["id"], pending=False)
    assert legacy["review_status"] == "confirmed"

    flipped = movements.set_movement_review(db, legacy["id"], "to_review")
    assert (flipped["pending"], flipped["review_status"]) == (1, "to_review")

    back = movements.set_movement_review(db, legacy["id"], "confirmed")
    assert (back["pending"], back["review_status"]) == (0, "confirmed")


def test_review_status_wins_when_both_are_given(db: Path, wallet: dict):
    created = movements.create_movement(db, "expense", 1_000, "A", wallet["id"])
    updated = movements.update_movement(
        db, created["id"], pending=True, review_status="confirmed"
    )
    assert (updated["pending"], updated["review_status"]) == (0, "confirmed")


def test_an_invalid_review_status_is_rejected(db: Path, wallet: dict):
    created = movements.create_movement(db, "expense", 1_000, "A", wallet["id"])
    with pytest.raises(ValidationError, match="estado de revisión"):
        movements.set_movement_review(db, created["id"], "maybe")


def test_a_reconciled_movement_cannot_go_back_to_review(db: Path, wallet: dict):
    from sigma.db import reconciliations

    created = movements.create_movement(db, "expense", 1_000, "A", wallet["id"])
    reconciliations.run_reconciliation(db, "wallet", 99_000)

    after = movements.get_movement(db, created["id"])
    assert after["review_status"] == "confirmed"
    with pytest.raises(ValidationError, match="conciliado"):
        movements.set_movement_review(db, created["id"], "to_review")


def test_category_can_be_assigned_and_cleared(db: Path, wallet: dict):
    from sigma.db import categories

    cat = categories.create_category(db, "Cafés")
    created = movements.create_movement(db, "expense", 1_000, "A", wallet["id"])

    assigned = movements.update_movement(db, created["id"], category_id=cat["id"])
    assert assigned["category_id"] == cat["id"]

    untouched = movements.update_movement(db, created["id"], notes="nota")
    assert untouched["category_id"] == cat["id"]

    cleared = movements.update_movement(db, created["id"], category_id=None)
    assert cleared["category_id"] is None


def test_assigning_a_missing_category_is_not_found(db: Path, wallet: dict):
    from sigma.db.errors import NotFound

    with pytest.raises(NotFound):
        movements.create_movement(db, "expense", 1_000, "A", wallet["id"], category_id="nope")


@pytest.fixture
def busy(db: Path, wallet: dict, card: dict):
    """A small month with every kind of row, in two accounts and two categories."""
    from sigma.db import categories, transfers

    bank = accounts.create_account(db, "bank", "Banco", "debit")
    food = categories.create_category(db, "Comida", color="blue")
    pay = next(c for c in categories.list_categories(db) if c["name"] == "Sueldo")
    ids = {
        "cafe": movements.create_movement(
            db, "expense", 2_000, "Café", wallet["id"], date="2026-12-03",
            category_id=food["id"], review_status="confirmed",
        )["id"],
        "super": movements.create_movement(
            db, "expense", 30_000, "Supermercado", card["id"], date="2026-12-05",
            notes="para la semana",
        )["id"],
        "pay": movements.create_movement(
            db, "income", 900_000, "Sueldo", wallet["id"], date="2026-12-01",
            category_id=pay["id"], review_status="confirmed",
        )["id"],
        "old": movements.create_movement(
            db, "expense", 1_000, "Pan", wallet["id"], date="2026-11-20",
            review_status="confirmed",
        )["id"],
        "tr": transfers.create_transfer(
            db, wallet["id"], bank["id"], 10_000, date="2026-12-06", description="ahorro"
        )["id"],
    }
    return {"ids": ids, "food": food, "pay": pay}


def descriptions(rows):
    return [r["description"] for r in rows]


def test_filter_by_kind(db: Path, busy):
    assert descriptions(movements.list_activity(db, kind="income")) == ["Sueldo"]
    assert len(movements.list_activity(db, kind="expense")) == 3
    assert [r["record"] for r in movements.list_activity(db, kind="transfer")] == ["transfer"]


def test_filter_by_account_matches_both_ends_of_a_transfer(db: Path, busy, wallet, card):
    assert descriptions(movements.list_activity(db, account_id=card["id"])) == ["Supermercado"]
    # The receiving end of a transfer finds it too, not only the sending one.
    on_bank = movements.list_activity(db, account_id="bank")
    assert [r["record"] for r in on_bank] == ["transfer"]


def test_filter_by_category_and_uncategorized(db: Path, busy):
    food = movements.list_activity(db, category_id=busy["food"]["id"])
    assert descriptions(food) == ["Café"]

    loose = movements.list_activity(db, uncategorized=True)
    assert sorted(descriptions(loose)) == ["Pan", "Supermercado"]


def test_filter_by_review_status(db: Path, busy):
    waiting = movements.list_activity(db, review_status="to_review")
    assert descriptions(waiting) == ["Supermercado"]


def test_filter_by_date_range_and_month(db: Path, busy):
    in_range = movements.list_activity(db, date_from="2026-12-02", date_to="2026-12-05")
    assert sorted(descriptions(in_range)) == ["Café", "Supermercado"]
    assert len(movements.list_activity(db, month="2026-11")) == 1


def test_search_reaches_notes_and_category_names(db: Path, busy):
    assert descriptions(movements.list_activity(db, search="semana")) == ["Supermercado"]
    assert descriptions(movements.list_activity(db, search="COMIDA")) == ["Café"]


def test_sorting(db: Path, busy):
    by_amount = movements.list_activity(db, month="2026-12", sort="amount_desc")
    assert by_amount[0]["description"] == "Sueldo"
    oldest = movements.list_activity(db, sort="date_asc")
    assert oldest[0]["description"] == "Pan"
    with pytest.raises(ValidationError):
        movements.list_activity(db, sort="random")


def test_filters_combine(db: Path, busy):
    rows = movements.list_activity(db, month="2026-12", kind="expense", uncategorized=True)
    assert descriptions(rows) == ["Supermercado"]


def test_counts_per_tab_follow_period_and_account(db: Path, busy, wallet):
    counts = movements.activity_counts(db, month="2026-12")
    assert counts == {
        "all": 4, "expense": 2, "income": 1, "transfer": 1, "to_review": 1, "uncategorized": 1,
    }

    only_wallet = movements.activity_counts(db, month="2026-12", account_id=wallet["id"])
    assert only_wallet["all"] == 3 and only_wallet["to_review"] == 0


def test_bulk_confirms_and_categorises_in_one_step(db: Path, busy):
    ids = [busy["ids"]["super"], busy["ids"]["tr"]]
    assert movements.bulk_update(db, ids, review_status="confirmed") == 2
    assert movements.activity_counts(db)["to_review"] == 0

    movements.bulk_update(db, [busy["ids"]["super"]], category_id=busy["food"]["id"])
    assert movements.get_movement(db, busy["ids"]["super"])["category_name"] == "Comida"

    movements.bulk_update(db, [busy["ids"]["super"]], category_id=None)
    assert movements.get_movement(db, busy["ids"]["super"])["category_id"] is None


def test_bulk_is_all_or_nothing(db: Path, busy):
    from sigma.db.errors import NotFound

    with pytest.raises(NotFound):
        movements.bulk_update(
            db, [busy["ids"]["super"], "ghost"], review_status="confirmed"
        )
    assert movements.get_movement(db, busy["ids"]["super"])["review_status"] == "to_review"


def test_bulk_needs_something_to_do(db: Path, busy):
    with pytest.raises(ValidationError, match="al menos"):
        movements.bulk_update(db, [], review_status="confirmed")
    with pytest.raises(ValidationError, match="nada que cambiar"):
        movements.bulk_update(db, [busy["ids"]["super"]])


def test_counts_can_be_narrowed_to_one_category(db: Path, busy):
    counts = movements.activity_counts(db, category_id=busy["food"]["id"])
    assert counts["all"] == 1 and counts["uncategorized"] == 0

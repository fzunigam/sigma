from __future__ import annotations

from pathlib import Path

import pytest

from sigma.db import accounts, movements, reconciliations, transfers
from sigma.db.connection import connect, transaction
from sigma.db.errors import NotFound, ValidationError
from sigma.db.reconciliations import ADJUSTMENT_DESCRIPTION, adjustment_kind, balance_as_of

PAST = "2026-12-01"


def balance_at(db: Path, account_id: str, day: str) -> int:
    account = accounts.get_account(db, account_id)
    with connect(db) as conn:
        return balance_as_of(conn, account, day)


def adjustments(db: Path, account_id: str) -> list[dict]:
    return [
        row
        for row in movements.list_activity(db, account_id=account_id)
        if row["description"] == ADJUSTMENT_DESCRIPTION
    ]


# --- Calculated balance on a past day ----------------------------------------


def test_balance_as_of_undoes_what_happened_later_in_a_debit_account(db: Path, wallet):
    accounts.create_account(db, "bank", "Banco", "debit")
    movements.create_movement(db, "expense", 10_000, "Uno", "wallet", date="2026-12-01")
    movements.create_movement(db, "expense", 5_000, "Dos", "wallet", date="2026-12-10")
    transfers.create_transfer(db, "wallet", "bank", 3_000, date="2026-12-12")

    assert accounts.get_account(db, "wallet")["balance"] == 82_000
    assert balance_at(db, "wallet", "2026-12-31") == 82_000
    assert balance_at(db, "wallet", "2026-12-11") == 85_000
    assert balance_at(db, "wallet", "2026-12-05") == 90_000
    assert balance_at(db, "wallet", "2026-11-30") == 100_000
    assert balance_at(db, "bank", "2026-12-11") == 0


def test_balance_as_of_reads_a_card_as_debt(db: Path, wallet, card):
    movements.create_movement(db, "expense", 20_000, "Uno", "card", date="2026-12-02")
    movements.create_movement(db, "expense", 10_000, "Dos", "card", date="2026-12-09")
    transfers.create_transfer(db, "wallet", "card", 5_000, date="2026-12-15")

    assert accounts.get_account(db, "card")["balance"] == 25_000
    assert balance_at(db, "card", "2026-12-14") == 30_000
    assert balance_at(db, "card", "2026-12-05") == 20_000
    assert balance_at(db, "card", "2026-12-01") == 0


def test_balance_as_of_ignores_deleted_rows(db: Path, wallet):
    kept = movements.create_movement(db, "expense", 4_000, "Queda", "wallet", date="2026-12-10")
    movements.delete_movement(db, kept["id"])

    assert balance_at(db, "wallet", "2026-12-05") == 100_000


# --- Preview --------------------------------------------------------------------


def test_preview_reports_balance_pending_review_and_last_close(db: Path, wallet):
    movements.create_movement(db, "expense", 10_000, "Uno", "wallet", date=PAST)
    movements.create_movement(
        db, "expense", 2_000, "Confirmado", "wallet", date=PAST, review_status="confirmed"
    )

    preview = reconciliations.reconciliation_preview(db, "wallet")

    assert preview["account"]["id"] == "wallet"
    assert preview["calculated_balance"] == 88_000
    assert preview["to_review_count"] == 1
    assert preview["unreconciled_count"] == 2
    assert preview["last_reconciliation"] is None
    assert preview["statement"] is None


def test_preview_counts_only_what_the_close_would_cover(db: Path, wallet):
    movements.create_movement(db, "expense", 10_000, "Dentro", "wallet", date="2026-12-01")
    movements.create_movement(db, "expense", 5_000, "Fuera", "wallet", date="2026-12-10")

    preview = reconciliations.reconciliation_preview(db, "wallet", "2026-12-05")

    assert preview["calculated_balance"] == 90_000
    assert preview["to_review_count"] == 1
    assert preview["unreconciled_count"] == 1


def test_preview_counts_transfers_waiting_for_review_on_either_end(db: Path, wallet):
    accounts.create_account(db, "bank", "Banco", "debit")
    transfers.create_transfer(
        db, "wallet", "bank", 1_000, date=PAST, review_status="to_review"
    )

    assert reconciliations.reconciliation_preview(db, "wallet")["to_review_count"] == 1
    assert reconciliations.reconciliation_preview(db, "bank")["to_review_count"] == 1


def test_preview_offers_the_last_imported_statement_balance(db: Path, wallet):
    insert_batch(db, "wallet", "2026-11-30", 90_000, created="2026-12-01T10:00:00")
    insert_batch(db, "wallet", "2026-12-15", 77_000, created="2026-12-16T10:00:00")

    statement = reconciliations.reconciliation_preview(db, "wallet")["statement"]

    assert statement == {
        "balance": 77_000,
        "date": "2026-12-15",
        "filename": "cartola.xlsx",
        "used": False,
    }


def test_preview_marks_a_statement_already_used_by_a_close(db: Path, wallet):
    insert_batch(db, "wallet", "2026-12-15", 77_000, created="2026-12-16T10:00:00")
    reconciliations.run_reconciliation(db, "wallet", 100_000, "2026-12-15")

    assert reconciliations.reconciliation_preview(db, "wallet")["statement"]["used"] is True


def test_preview_ignores_statements_without_a_balance_and_other_accounts(db: Path, wallet, card):
    insert_batch(db, "wallet", "2026-12-15", None, created="2026-12-16T10:00:00")
    insert_batch(db, "card", "2026-12-15", 40_000, created="2026-12-16T10:00:00")

    assert reconciliations.reconciliation_preview(db, "wallet")["statement"] is None
    assert reconciliations.reconciliation_preview(db, "card")["statement"]["balance"] == 40_000


def insert_batch(db: Path, account_id: str, end: str, balance: int | None, created: str) -> None:
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO import_batches (id, source, account_id, filename, statement_end_date,"
            " statement_balance, created_at) VALUES (?, 'csv', ?, 'cartola.xlsx', ?, ?, ?)",
            (f"b-{account_id}-{end}", account_id, end, balance, created),
        )


# --- Closing a debit account --------------------------------------------------------


def test_closing_records_both_balances_and_the_difference(db: Path, wallet):
    movements.create_movement(db, "expense", 12_000, "Arriendo", "wallet", date=PAST)

    result = reconciliations.run_reconciliation(db, "wallet", 88_500, "2026-12-05")

    assert result["account_id"] == "wallet"
    assert result["account_name"] == "Efectivo"
    assert result["date"] == "2026-12-05"
    assert result["statement_balance"] == 88_500
    assert result["calculated_balance"] == 88_000
    assert result["difference"] == 500
    assert result["adjusted"] is False
    assert result["net_amount"] == -12_000
    assert result["movement_count"] == 1


def test_a_matching_balance_closes_with_no_difference(db: Path, wallet):
    movements.create_movement(db, "expense", 12_000, "Arriendo", "wallet", date=PAST)

    result = reconciliations.run_reconciliation(db, "wallet", 88_000)

    assert result["difference"] == 0


def test_a_negative_difference_means_the_bank_holds_less(db: Path, wallet):
    result = reconciliations.run_reconciliation(db, "wallet", 99_000)

    assert result["difference"] == -1_000


def test_closing_seals_confirms_and_links_the_movements_up_to_the_cutoff(db: Path, wallet):
    movements.create_movement(db, "income", 50_000, "Sueldo", "wallet", date="2026-12-01")
    movements.create_movement(
        db, "expense", 3_000, "Ya revisado", "wallet", date="2026-12-02", review_status="confirmed"
    )
    later = movements.create_movement(db, "expense", 9_000, "Después", "wallet", date="2026-12-10")

    result = reconciliations.run_reconciliation(db, "wallet", 147_000, "2026-12-05")
    closed = reconciliations.reconciliation_movements(db, result["id"])

    assert {row["description"] for row in closed} == {"Sueldo", "Ya revisado"}
    assert all(row["review_status"] == "confirmed" and row["pending"] == 0 for row in closed)
    assert result["movement_count"] == 2
    assert result["net_amount"] == 47_000
    assert movements.get_movement(db, later["id"])["reconciliation_id"] is None
    assert movements.get_movement(db, later["id"])["review_status"] == "to_review"


def test_closing_one_account_leaves_the_others_alone(db: Path, wallet, card):
    movements.create_movement(db, "expense", 1_000, "Efectivo", "wallet", date=PAST)
    other = movements.create_movement(db, "expense", 2_000, "Tarjeta", "card", date=PAST)

    reconciliations.run_reconciliation(db, "wallet", 99_000)

    assert movements.get_movement(db, other["id"])["reconciliation_id"] is None
    assert movements.get_movement(db, other["id"])["review_status"] == "to_review"


def test_closing_confirms_the_transfers_that_touch_the_account(db: Path, wallet):
    accounts.create_account(db, "bank", "Banco", "debit")
    transfer = transfers.create_transfer(
        db, "wallet", "bank", 1_000, date=PAST, review_status="to_review"
    )

    reconciliations.run_reconciliation(db, "wallet", 99_000)

    assert transfers.get_transfer(db, transfer["id"])["review_status"] == "confirmed"


def test_closing_twice_only_takes_what_is_new(db: Path, wallet):
    movements.create_movement(db, "expense", 10_000, "Primera", "wallet", date="2026-12-01")
    first = reconciliations.run_reconciliation(db, "wallet", 90_000, "2026-12-02")

    movements.create_movement(db, "expense", 4_000, "Segunda", "wallet", date="2026-12-03")
    second = reconciliations.run_reconciliation(db, "wallet", 86_000, "2026-12-04")

    assert (first["net_amount"], first["movement_count"]) == (-10_000, 1)
    assert (second["net_amount"], second["movement_count"]) == (-4_000, 1)
    assert second["difference"] == 0
    assert len(reconciliations.list_reconciliations(db)) == 2


def test_an_account_with_nothing_new_can_still_be_closed(db: Path, wallet):
    result = reconciliations.run_reconciliation(db, "wallet", 100_000)

    assert result["movement_count"] == 0
    assert result["difference"] == 0


def test_a_cutoff_in_the_past_compares_against_that_days_balance(db: Path, wallet):
    movements.create_movement(db, "expense", 10_000, "Antes", "wallet", date="2026-12-01")
    movements.create_movement(db, "expense", 5_000, "Después", "wallet", date="2026-12-10")

    result = reconciliations.run_reconciliation(db, "wallet", 90_000, "2026-12-05")

    assert result["calculated_balance"] == 90_000
    assert result["difference"] == 0


def test_notes_are_kept(db: Path, wallet):
    result = reconciliations.run_reconciliation(
        db, "wallet", 100_000, notes="  Cartola de diciembre "
    )

    assert result["notes"] == "Cartola de diciembre"


# --- Closing a card -----------------------------------------------------------------------


def test_a_card_compares_debt_against_the_used_credit_line(db: Path, wallet, card):
    movements.create_movement(db, "expense", 30_000, "Compra", "card", date=PAST)

    result = reconciliations.run_reconciliation(db, "card", 32_500)

    assert result["calculated_balance"] == 30_000
    assert result["statement_balance"] == 32_500
    assert result["difference"] == 2_500


def test_a_card_whose_bank_debt_is_lower_has_a_negative_difference(db: Path, wallet, card):
    movements.create_movement(db, "expense", 30_000, "Compra", "card", date=PAST)

    assert reconciliations.run_reconciliation(db, "card", 25_000)["difference"] == -5_000


def test_a_card_payment_is_part_of_the_calculated_debt(db: Path, wallet, card):
    movements.create_movement(db, "expense", 30_000, "Compra", "card", date="2026-12-01")
    transfers.create_transfer(db, "wallet", "card", 10_000, date="2026-12-05")

    result = reconciliations.run_reconciliation(db, "card", 20_000, "2026-12-06")

    assert result["calculated_balance"] == 20_000
    assert result["difference"] == 0


# --- Adjustments ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("account_kind", "difference", "kind"),
    [
        ("debit", 500, "income"),
        ("debit", -500, "expense"),
        ("credit", 500, "expense"),
        ("credit", -500, "income"),
    ],
)
def test_the_adjustment_kind_moves_the_balance_the_right_way(account_kind, difference, kind):
    assert adjustment_kind(account_kind, difference) == kind


def test_adjusting_a_debit_account_the_bank_holds_more_books_an_income(db: Path, wallet):
    result = reconciliations.run_reconciliation(db, "wallet", 100_500, adjust=True)

    (adjustment,) = adjustments(db, "wallet")
    assert (adjustment["kind"], adjustment["amount"]) == ("income", 500)
    assert adjustment["review_status"] == "confirmed"
    assert adjustment["category_id"] is None
    assert accounts.get_account(db, "wallet")["balance"] == 100_500
    assert result["difference"] == 500
    assert result["adjusted"] is True
    assert result["movement_count"] == 1
    assert result["net_amount"] == 500


def test_adjusting_a_debit_account_the_bank_holds_less_books_an_expense(db: Path, wallet):
    reconciliations.run_reconciliation(db, "wallet", 99_999, adjust=True)

    (adjustment,) = adjustments(db, "wallet")
    assert (adjustment["kind"], adjustment["amount"]) == ("expense", 1)
    assert accounts.get_account(db, "wallet")["balance"] == 99_999


def test_adjusting_a_card_the_bank_says_owes_more_raises_the_debt(db: Path, wallet, card):
    movements.create_movement(db, "expense", 30_000, "Compra", "card", date=PAST)

    reconciliations.run_reconciliation(db, "card", 30_200, adjust=True)

    (adjustment,) = adjustments(db, "card")
    assert (adjustment["kind"], adjustment["amount"]) == ("expense", 200)
    assert accounts.get_account(db, "card")["balance"] == 30_200


def test_adjusting_a_card_the_bank_says_owes_less_lowers_the_debt(db: Path, wallet, card):
    movements.create_movement(db, "expense", 30_000, "Compra", "card", date=PAST)

    reconciliations.run_reconciliation(db, "card", 29_000, adjust=True)

    (adjustment,) = adjustments(db, "card")
    assert (adjustment["kind"], adjustment["amount"]) == ("income", 1_000)
    assert accounts.get_account(db, "card")["balance"] == 29_000


def test_the_adjustment_is_dated_at_the_cutoff_and_sealed_with_the_close(db: Path, wallet):
    movements.create_movement(db, "expense", 5_000, "Después", "wallet", date="2026-12-10")

    result = reconciliations.run_reconciliation(
        db, "wallet", 100_300, "2026-12-05", adjust=True
    )
    closed = reconciliations.reconciliation_movements(db, result["id"])

    assert [row["description"] for row in closed] == [ADJUSTMENT_DESCRIPTION]
    assert closed[0]["date"] == "2026-12-05"
    assert closed[0]["reconciliation_id"] == result["id"]
    # After the adjustment the books agree with the statement on that day.
    assert balance_at(db, "wallet", "2026-12-05") == 100_300
    assert accounts.get_account(db, "wallet")["balance"] == 95_300


def test_adjust_with_no_difference_books_nothing(db: Path, wallet):
    result = reconciliations.run_reconciliation(db, "wallet", 100_000, adjust=True)

    assert adjustments(db, "wallet") == []
    assert result["adjusted"] is False


def test_without_adjust_the_difference_is_recorded_and_the_books_untouched(db: Path, wallet):
    reconciliations.run_reconciliation(db, "wallet", 100_500)

    assert adjustments(db, "wallet") == []
    assert accounts.get_account(db, "wallet")["balance"] == 100_000


def test_an_adjustment_that_cannot_be_booked_cancels_the_whole_close(db: Path, wallet, card):
    movements.create_movement(db, "expense", 1_000, "Compra", "card", date=PAST)
    # The card was paid off after the cut-off, so a 1.000 credit adjustment today
    # would leave it with a balance in its favour.
    transfers.create_transfer(db, "wallet", "card", 1_000, date="2026-12-10")

    with pytest.raises(ValidationError, match="saldo a favor"):
        reconciliations.run_reconciliation(db, "card", 0, "2026-12-05", adjust=True)

    assert reconciliations.list_reconciliations(db) == []
    assert accounts.get_account(db, "card")["balance"] == 0


def test_an_expense_adjustment_respects_the_card_limit(db: Path, wallet):
    accounts.create_account(db, "small", "Chica", "credit", credit_limit=1_000)

    with pytest.raises(ValidationError, match="Cupo insuficiente"):
        reconciliations.run_reconciliation(db, "small", 2_000, adjust=True)

    assert reconciliations.list_reconciliations(db) == []


# --- Refusals ----------------------------------------------------------------------------------


def test_a_negative_bank_balance_is_refused(db: Path, wallet):
    with pytest.raises(ValidationError, match="no puede ser negativo"):
        reconciliations.run_reconciliation(db, "wallet", -1)


def test_a_future_cutoff_is_refused(db: Path, wallet):
    with pytest.raises(ValidationError, match="no puede ser futura"):
        reconciliations.run_reconciliation(db, "wallet", 100_000, "2999-01-01")


def test_an_invalid_cutoff_is_refused(db: Path, wallet):
    with pytest.raises(ValidationError, match="no es válida"):
        reconciliations.run_reconciliation(db, "wallet", 100_000, "2026-13-45")


def test_an_unknown_or_deleted_account_cannot_be_closed(db: Path, wallet):
    with pytest.raises(NotFound):
        reconciliations.run_reconciliation(db, "nope", 0)

    accounts.delete_account(db, "wallet")
    with pytest.raises(ValidationError, match="eliminada"):
        reconciliations.run_reconciliation(db, "wallet", 0)


# --- History ----------------------------------------------------------------------------------


def test_reconciled_movements_cannot_be_re_flagged(db: Path, wallet):
    movement = movements.create_movement(db, "expense", 10_000, "Compra", "wallet", date=PAST)
    reconciliations.run_reconciliation(db, "wallet", 90_000)

    with pytest.raises(ValidationError, match="ya fue conciliado"):
        movements.set_movement_review(db, movement["id"], "to_review")


def test_deleting_a_reconciled_movement_leaves_the_snapshot_intact(db: Path, wallet):
    """A reconciliation records what was true when it ran; fixing a mistake
    afterwards corrects the balance without rewriting history."""
    movement = movements.create_movement(db, "expense", 10_000, "Error", "wallet", date=PAST)
    result = reconciliations.run_reconciliation(db, "wallet", 90_000)

    movements.delete_movement(db, movement["id"])

    saved = reconciliations.get_reconciliation(db, result["id"])
    assert saved["net_amount"] == -10_000
    assert saved["calculated_balance"] == 90_000
    assert reconciliations.reconciliation_movements(db, result["id"]) == []


def test_history_can_be_narrowed_to_one_account_and_newest_first(db: Path, wallet, card):
    reconciliations.run_reconciliation(db, "wallet", 100_000, "2026-12-01")
    reconciliations.run_reconciliation(db, "card", 0, "2026-12-02")
    reconciliations.run_reconciliation(db, "wallet", 100_000, "2026-12-03")

    every = reconciliations.list_reconciliations(db)
    only_wallet = reconciliations.list_reconciliations(db, account_id="wallet")

    assert [r["date"] for r in every] == ["2026-12-03", "2026-12-02", "2026-12-01"]
    assert [r["date"] for r in only_wallet] == ["2026-12-03", "2026-12-01"]
    assert reconciliations.list_reconciliations(db, limit=1)[0]["date"] == "2026-12-03"


def test_one_close_lists_only_its_own_movements(db: Path, wallet):
    movements.create_movement(db, "expense", 1_000, "Primera", "wallet", date="2026-12-01")
    first = reconciliations.run_reconciliation(db, "wallet", 99_000, "2026-12-02")
    movements.create_movement(db, "expense", 2_000, "Segunda", "wallet", date="2026-12-03")
    second = reconciliations.run_reconciliation(db, "wallet", 97_000, "2026-12-04")

    def closed(reconciliation: dict) -> list[str]:
        rows = reconciliations.reconciliation_movements(db, reconciliation["id"])
        return [row["description"] for row in rows]

    assert closed(first) == ["Primera"]
    assert closed(second) == ["Segunda"]


def test_an_unknown_reconciliation_is_not_found(db: Path):
    with pytest.raises(NotFound):
        reconciliations.get_reconciliation(db, "nope")
    with pytest.raises(NotFound):
        reconciliations.reconciliation_movements(db, "nope")


def test_a_1x_global_reconciliation_still_lists_without_an_account(db: Path, wallet):
    movement = movements.create_movement(db, "expense", 10_000, "Vieja", "wallet", date=PAST)
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO reconciliations (id, net_amount, movement_count, date, created_at)"
            " VALUES ('old', -10000, 1, '2026-06-01', '2026-06-01T10:00:00')"
        )
        conn.execute(
            "UPDATE movements SET reconciliation_id = 'old', pending = 0,"
            " review_status = 'confirmed' WHERE id = ?",
            (movement["id"],),
        )

    (old,) = reconciliations.list_reconciliations(db)

    assert old["account_id"] is None and old["account_name"] is None
    assert old["statement_balance"] is None and old["difference"] is None
    assert old["notes"] == "" and old["adjusted"] is False
    assert [r["id"] for r in reconciliations.reconciliation_movements(db, "old")] == [
        movement["id"]
    ]
    assert reconciliations.last_reconciled(db) == {}


def test_last_reconciled_gives_the_latest_day_of_each_account(db: Path, wallet, card):
    reconciliations.run_reconciliation(db, "wallet", 100_000, "2026-12-01")
    reconciliations.run_reconciliation(db, "wallet", 100_000, "2026-12-08")
    reconciliations.run_reconciliation(db, "card", 0, "2026-12-03")

    assert reconciliations.last_reconciled(db) == {"wallet": "2026-12-08", "card": "2026-12-03"}


def test_renaming_an_account_keeps_its_closes(db: Path, wallet):
    reconciliations.run_reconciliation(db, "wallet", 100_000)

    accounts.rename_account_id(db, "wallet", "cash")

    assert [r["account_id"] for r in reconciliations.list_reconciliations(db)] == ["cash"]

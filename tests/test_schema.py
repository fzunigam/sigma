from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from sigma.db import (
    accounts,
    claims,
    debts,
    movements,
    preferences,
    reconciliations,
    schema,
    transfers,
)
from sigma.db.connection import transaction
from sigma.db.schema import (
    SCHEMA_VERSION,
    create_database,
    is_legacy_database,
    is_sigma_database,
    migrate_legacy_database,
)

LEGACY_SCHEMA = """
CREATE TABLE accounts (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL, balance INTEGER NOT NULL,
    credit_limit INTEGER DEFAULT 0, updated_at TEXT NOT NULL, deleted_at TEXT);
CREATE TABLE movements (
    id TEXT PRIMARY KEY, amount INTEGER NOT NULL, description TEXT NOT NULL,
    account_id TEXT NOT NULL, type TEXT NOT NULL, created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL, deleted_at TEXT);
CREATE TABLE movement_marks (movement_id TEXT PRIMARY KEY, marked INTEGER NOT NULL);
CREATE TABLE transfers (
    id TEXT PRIMARY KEY, from_account TEXT NOT NULL, to_account TEXT NOT NULL,
    amount INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    deleted_at TEXT);
CREATE TABLE render_history (
    id TEXT PRIMARY KEY, net_amount INTEGER NOT NULL, rendered_at TEXT NOT NULL,
    updated_at TEXT NOT NULL, deleted_at TEXT);
"""


@pytest.fixture
def legacy_db(tmp_path: Path) -> Path:
    """A database in the pre-1.0 format, with one of everything."""
    path = tmp_path / "sigma.db"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY_SCHEMA)
    conn.executemany(
        "INSERT INTO accounts (id, name, type, balance, credit_limit, updated_at, deleted_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            ("wallet", "Efectivo", "debit", 70_000, 0, "2026-01-01 10:00:00", None),
            ("card", "Tarjeta", "credit", 120_000, 500_000, "2026-01-01 10:00:00", None),
            ("deleted", "Deleted Account", "debit", 0, 0, "2026-01-01 10:00:00", None),
            ("old", "Antigua", "debit", 0, 0, "2026-01-01 10:00:00", "2026-01-02 10:00:00"),
        ],
    )
    conn.executemany(
        "INSERT INTO movements"
        " (id, amount, description, account_id, type, created_at, updated_at, deleted_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("m1", 30_000, "Supermercado", "wallet", "expense", "2026-01-05", "ts1", None),
            ("m2", 120_000, "Notebook", "card", "expense", "2026-01-06T00:00:00", "ts2", None),
            ("m3", 5_000, "Borrado", "wallet", "expense", "2026-01-07", "ts3", "2026-01-08"),
            ("m4", 9_000, "Huérfano", "deleted", "expense", "2026-01-09", "ts4", None),
        ],
    )
    conn.executemany(
        "INSERT INTO movement_marks (movement_id, marked) VALUES (?, ?)",
        [("m1", 1), ("m2", 0), ("m3", 1), ("m4", 0)],
    )
    conn.execute(
        "INSERT INTO transfers"
        " (id, from_account, to_account, amount, created_at, updated_at, deleted_at)"
        " VALUES ('t1', 'wallet', 'card', 10000, '2026-01-10', 'ts5', NULL)"
    )
    conn.execute(
        "INSERT INTO render_history (id, net_amount, rendered_at, updated_at, deleted_at)"
        " VALUES ('r1', -45000, '2026-01-11', 'ts6', NULL)"
    )
    conn.commit()
    conn.close()
    return path


# --- Creation --------------------------------------------------------------


def test_create_database_writes_the_schema_version(db: Path):
    conn = sqlite3.connect(db)
    version = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    conn.close()
    assert version[0] == str(SCHEMA_VERSION)


def test_create_database_refuses_to_overwrite_existing_data(tmp_path: Path):
    path = tmp_path / "existing.db"
    path.write_bytes(b"no soy una base vacia")
    with pytest.raises(FileExistsError):
        create_database(path)


def test_database_recognition(db: Path, legacy_db: Path, tmp_path: Path):
    assert is_sigma_database(db)
    assert not is_legacy_database(db)

    assert is_legacy_database(legacy_db)
    assert not is_sigma_database(legacy_db)

    other = tmp_path / "cualquier.txt"
    other.write_text("no soy sqlite")
    assert not is_sigma_database(other)
    assert not is_legacy_database(other)

    assert not is_sigma_database(tmp_path / "no-existe.db")


def test_foreign_keys_are_enforced(db: Path):
    with pytest.raises(sqlite3.IntegrityError):
        from sigma.db.connection import transaction

        with transaction(db) as conn:
            conn.execute(
                "INSERT INTO movements"
                " (id, kind, amount, description, account_id, date, created_at)"
                " VALUES ('x', 'expense', 1, 'huérfano', 'no-existe', '2026-01-01', 'ts')"
            )


# --- Migration -------------------------------------------------------------


def test_migration_moves_every_table(legacy_db: Path, tmp_path: Path):
    target = tmp_path / "nueva.db"
    counts = migrate_legacy_database(legacy_db, target)

    assert counts == {
        "accounts": 4,
        "movements": 4,
        "transfers": 1,
        "claims": 1,
    }
    assert is_sigma_database(target)


def test_migration_preserves_balances_and_kinds(legacy_db: Path, tmp_path: Path):
    target = tmp_path / "nueva.db"
    migrate_legacy_database(legacy_db, target)

    wallet = accounts.get_account(target, "wallet")
    assert wallet["kind"] == "debit"
    assert wallet["balance"] == 70_000

    card = accounts.get_account(target, "card")
    assert card["kind"] == "credit"
    assert card["balance"] == 120_000
    assert card["available"] == 380_000


def test_migration_maps_marks_to_pending(legacy_db: Path, tmp_path: Path):
    target = tmp_path / "nueva.db"
    migrate_legacy_database(legacy_db, target)

    waiting = movements.list_activity(target, review_status="to_review")
    assert [(row["description"], row["kind"], row["amount"]) for row in waiting] == [
        ("Supermercado", "expense", 30_000)
    ]


def test_migration_normalises_dates(legacy_db: Path, tmp_path: Path):
    target = tmp_path / "nueva.db"
    migrate_legacy_database(legacy_db, target)

    dates = {row["description"]: row["date"] for row in movements.list_activity(target)}
    assert dates["Supermercado"] == "2026-01-05"
    assert dates["Notebook"] == "2026-01-06"  # the old value carried a time part


def test_migration_keeps_soft_deleted_rows_deleted(legacy_db: Path, tmp_path: Path):
    target = tmp_path / "nueva.db"
    migrate_legacy_database(legacy_db, target)

    descriptions = {row["description"] for row in movements.list_activity(target)}
    assert "Borrado" not in descriptions


def test_migration_hides_the_reserved_deleted_account(legacy_db: Path, tmp_path: Path):
    target = tmp_path / "nueva.db"
    migrate_legacy_database(legacy_db, target)

    visible = {account["id"] for account in accounts.list_accounts(target)}
    assert visible == {"wallet", "card"}

    # Its records still resolve rather than disappearing.
    orphan = [r for r in movements.list_activity(target) if r["description"] == "Huérfano"]
    assert orphan and orphan[0]["account_id"] == "deleted"


def test_migration_carries_render_history_into_claims(legacy_db: Path, tmp_path: Path):
    target = tmp_path / "nueva.db"
    migrate_legacy_database(legacy_db, target)

    history = claims.list_claims(target)
    assert len(history) == 1
    assert (history[0]["total"], history[0]["movement_count"]) == (45_000, 0)
    assert history[0]["date"] == "2026-01-11"


def test_migration_can_carry_the_old_default_accounts(legacy_db: Path, tmp_path: Path):
    target = tmp_path / "nueva.db"
    migrate_legacy_database(
        legacy_db,
        target,
        defaults={"default_expense_account": "wallet", "default_income_account": "card"},
    )

    assert preferences.load_preferences(target) == {
        "default_expense_account": "wallet",
        "default_income_account": "card",
    }


def test_migration_never_touches_the_source(legacy_db: Path, tmp_path: Path):
    before = legacy_db.read_bytes()
    migrate_legacy_database(legacy_db, tmp_path / "nueva.db")
    assert legacy_db.read_bytes() == before


def test_migration_rejects_a_database_that_is_not_legacy(db: Path, tmp_path: Path):
    with pytest.raises(ValueError, match="anterior a 1.0"):
        migrate_legacy_database(db, tmp_path / "nueva.db")


# --- Upgrades between 1.x formats ------------------------------------------


def make_version_1_database(path: Path) -> None:
    """A file exactly as Sigma 1.0.0 left it: no ``transfers.description``."""
    schema.create_database(path)
    with transaction(path) as conn:
        conn.execute("DROP TABLE transfers")
        conn.execute(
            "CREATE TABLE transfers ("
            " id TEXT PRIMARY KEY,"
            " from_account TEXT NOT NULL REFERENCES accounts(id),"
            " to_account TEXT NOT NULL REFERENCES accounts(id),"
            " amount INTEGER NOT NULL CHECK (amount > 0),"
            " date TEXT NOT NULL, created_at TEXT NOT NULL, deleted_at TEXT)"
        )
        conn.execute("UPDATE meta SET value = '1' WHERE key = 'schema_version'")


def test_a_1_0_file_reports_its_version(tmp_path: Path):
    path = tmp_path / "vieja.db"
    make_version_1_database(path)

    assert schema.schema_version(path) == 1
    assert schema.needs_upgrade(path) is True


def test_upgrading_adds_the_transfer_description(tmp_path: Path):
    path = tmp_path / "vieja.db"
    make_version_1_database(path)
    accounts.create_account(path, "wallet", "Efectivo", "debit", balance=10_000)
    accounts.create_account(path, "bank", "Banco", "debit")

    assert schema.upgrade_database(path) == schema.SCHEMA_VERSION

    transfer = transfers.create_transfer(path, "wallet", "bank", 1_000, description="Ahorro")
    assert transfer["description"] == "Ahorro"
    assert schema.needs_upgrade(path) is False


def test_upgrading_keeps_the_rows_that_were_already_there(tmp_path: Path):
    path = tmp_path / "vieja.db"
    make_version_1_database(path)
    accounts.create_account(path, "wallet", "Efectivo", "debit", balance=10_000)
    movements.create_movement(path, "expense", 2_000, "Café", "wallet")

    schema.upgrade_database(path)

    assert len(movements.list_activity(path)) == 1
    assert accounts.get_account(path, "wallet")["balance"] == 8_000


def test_upgrading_twice_does_nothing(tmp_path: Path):
    path = tmp_path / "vieja.db"
    make_version_1_database(path)

    schema.upgrade_database(path)
    assert schema.upgrade_database(path) == schema.SCHEMA_VERSION


def test_a_file_from_a_newer_sigma_is_refused(tmp_path: Path):
    path = tmp_path / "futura.db"
    schema.create_database(path)
    with transaction(path) as conn:
        conn.execute("UPDATE meta SET value = '99' WHERE key = 'schema_version'")

    with pytest.raises(ValueError, match="versión más nueva"):
        schema.upgrade_database(path)


def make_version_3_database(path: Path) -> None:
    """A file as Sigma 1.3.0 left it: the 'investment' account kind and its tables."""
    schema.create_database(path)
    with transaction(path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute(
            "CREATE TABLE accounts_new ("
            " id TEXT PRIMARY KEY, name TEXT NOT NULL,"
            " kind TEXT NOT NULL CHECK (kind IN ('debit', 'credit', 'investment')),"
            " balance INTEGER NOT NULL DEFAULT 0, credit_limit INTEGER NOT NULL DEFAULT 0,"
            " created_at TEXT NOT NULL, deleted_at TEXT)"
        )
        conn.execute("DROP TABLE accounts")
        conn.execute("ALTER TABLE accounts_new RENAME TO accounts")
        conn.execute(
            "CREATE TABLE investment_cash_usd ("
            " account_id TEXT PRIMARY KEY REFERENCES accounts(id), balance INTEGER)"
        )
        conn.execute(
            "CREATE TABLE investment_transactions ("
            " id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id),"
            " kind TEXT NOT NULL, date TEXT NOT NULL)"
        )
        for table in ("investment_holdings", "security_prices", "fx_rates",
                      "investment_value_history"):
            conn.execute(f"CREATE TABLE {table} (x)")
        conn.execute("UPDATE meta SET value = '3' WHERE key = 'schema_version'")


def add_investment_account(path: Path, account_id: str, balance: int) -> None:
    with transaction(path) as conn:
        conn.execute(
            "INSERT INTO accounts (id, name, kind, balance, created_at)"
            " VALUES (?, 'Fintual', 'investment', ?, '2026-08-03T18:16:25')",
            (account_id, balance),
        )
        conn.execute("INSERT INTO investment_cash_usd VALUES (?, 101)", (account_id,))
        conn.execute(
            "INSERT INTO investment_transactions VALUES ('t1', ?, 'buy', '2026-08-04')",
            (account_id,),
        )


def test_upgrading_a_1_3_file_drops_the_investment_tables(tmp_path: Path):
    path = tmp_path / "con-inversiones.db"
    make_version_3_database(path)
    add_investment_account(path, "fintual", 0)

    assert schema.upgrade_database(path) == schema.SCHEMA_VERSION

    with transaction(path) as conn:
        tables = schema._table_names(conn)
        assert not {t for t in tables if "investment" in t or t in ("fx_rates", "security_prices")}
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO accounts (id, name, kind, created_at)"
                " VALUES ('x', 'X', 'investment', '2026-01-01')"
            )


def test_an_empty_investment_account_is_archived_as_debit(tmp_path: Path):
    path = tmp_path / "con-inversiones.db"
    make_version_3_database(path)
    add_investment_account(path, "fintual", 0)

    schema.upgrade_database(path)

    account = accounts.get_account(path, "fintual")
    assert account["kind"] == "debit"
    assert account["deleted_at"] is not None
    assert [a["id"] for a in accounts.list_accounts(path)] == []


def test_an_investment_account_holding_pesos_stays_visible(tmp_path: Path):
    path = tmp_path / "con-inversiones.db"
    make_version_3_database(path)
    with transaction(path) as conn:
        conn.execute(
            "INSERT INTO accounts (id, name, kind, balance, created_at)"
            " VALUES ('wallet', 'Efectivo', 'debit', 10000, '2026-08-03T18:16:25')"
        )
        conn.execute(
            "INSERT INTO movements (id, kind, amount, description, account_id, date,"
            " pending, created_at) VALUES ('m1', 'expense', 2000, 'Café', 'wallet',"
            " '2026-08-04', 1, '2026-08-04T10:00:00')"
        )
        conn.execute("UPDATE accounts SET balance = 8000 WHERE id = 'wallet'")
    add_investment_account(path, "fintual", 50_000)

    schema.upgrade_database(path)

    account = accounts.get_account(path, "fintual")
    assert (account["kind"], account["balance"], account["deleted_at"]) == ("debit", 50_000, None)
    transfers.create_transfer(path, "fintual", "wallet", 1_000)
    assert accounts.get_account(path, "wallet")["balance"] == 9_000
    assert len(movements.list_activity(path)) == 2


def test_upgrading_a_1_0_file_skips_the_investment_steps(tmp_path: Path):
    path = tmp_path / "vieja.db"
    make_version_1_database(path)
    accounts.create_account(path, "wallet", "Efectivo", "debit", balance=10_000)

    assert schema.upgrade_database(path) == schema.SCHEMA_VERSION
    assert accounts.get_account(path, "wallet")["deleted_at"] is None


# --- Version 5: categories, notes and review status -------------------------

V4_MOVEMENTS = """
CREATE TABLE movements (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('expense', 'income')),
    amount INTEGER NOT NULL CHECK (amount > 0),
    description TEXT NOT NULL,
    account_id TEXT NOT NULL REFERENCES accounts(id),
    date TEXT NOT NULL,
    pending INTEGER NOT NULL DEFAULT 1,
    reconciliation_id TEXT REFERENCES reconciliations(id),
    created_at TEXT NOT NULL,
    deleted_at TEXT)
"""
V4_TRANSFERS = """
CREATE TABLE transfers (
    id TEXT PRIMARY KEY,
    from_account TEXT NOT NULL REFERENCES accounts(id),
    to_account TEXT NOT NULL REFERENCES accounts(id),
    amount INTEGER NOT NULL CHECK (amount > 0),
    description TEXT NOT NULL DEFAULT '',
    date TEXT NOT NULL, created_at TEXT NOT NULL, deleted_at TEXT)
"""


def make_version_4_database(path: Path) -> None:
    """A file as Sigma 1.6.0 left it: no categories, notes or review status."""
    schema.create_database(path)
    with transaction(path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        for idx in (
            "idx_movements_category",
            "idx_movements_review",
            "idx_movements_import_hash",
            "idx_transfers_import_hash",
            "idx_movements_import_batch",
            "idx_transfers_import_batch",
        ):
            conn.execute(f"DROP INDEX IF EXISTS {idx}")
        for table, ddl in (("movements", V4_MOVEMENTS), ("transfers", V4_TRANSFERS)):
            conn.execute("DROP TABLE " + table)
            conn.execute(ddl)
        conn.execute("DROP TABLE IF EXISTS rules")
        conn.execute("DROP TABLE IF EXISTS import_batches")
        conn.execute("DROP TABLE categories")
        conn.execute("UPDATE meta SET value = '4' WHERE key = 'schema_version'")


def seed_v4_rows(path: Path) -> None:
    accounts.create_account(path, "wallet", "Efectivo", "debit", balance=50_000)
    accounts.create_account(path, "bank", "Banco", "debit")
    with transaction(path) as conn:
        for id_, pending in (("m1", 1), ("m2", 0)):
            conn.execute(
                "INSERT INTO movements (id, kind, amount, description, account_id, date,"
                " pending, created_at) VALUES (?, 'expense', 1000, 'Café', 'wallet',"
                " '2026-12-01', ?, '2026-12-01T10:00:00')",
                (id_, pending),
            )
        conn.execute(
            "INSERT INTO transfers (id, from_account, to_account, amount, date, created_at)"
            " VALUES ('t1', 'wallet', 'bank', 500, '2026-12-02', '2026-12-02T10:00:00')"
        )


def test_a_new_file_starts_in_the_current_version_with_starting_categories(db: Path):
    from sigma.db import categories

    assert schema.schema_version(db) == SCHEMA_VERSION == 11
    names = [c["name"] for c in categories.list_categories(db)]
    assert "Supermercado" in names and "Sueldo" in names


def test_upgrading_a_v4_file_adds_the_new_columns(tmp_path: Path):
    path = tmp_path / "v4.db"
    make_version_4_database(path)
    assert schema.schema_version(path) == 4

    assert schema.upgrade_database(path) == SCHEMA_VERSION

    with transaction(path) as conn:
        movement_cols = {r["name"] for r in conn.execute("PRAGMA table_info(movements)")}
        transfer_cols = {r["name"] for r in conn.execute("PRAGMA table_info(transfers)")}
        assert "categories" in schema._table_names(conn)
    assert {"category_id", "raw_description", "notes", "review_status"} <= movement_cols
    assert {"notes", "review_status"} <= transfer_cols


def test_upgrading_a_v4_file_maps_pending_to_review_status(tmp_path: Path):
    path = tmp_path / "v4.db"
    make_version_4_database(path)
    seed_v4_rows(path)

    schema.upgrade_database(path)

    by_id = {a["id"]: a for a in movements.list_activity(path)}
    assert by_id["m1"]["review_status"] == "to_review"
    assert by_id["m2"]["review_status"] == "confirmed"
    assert by_id["t1"]["review_status"] == "confirmed"
    assert by_id["m1"]["category_id"] is None
    assert by_id["m1"]["notes"] == ""


def test_upgrading_a_v4_file_copies_the_description_to_raw_description(tmp_path: Path):
    path = tmp_path / "v4.db"
    make_version_4_database(path)
    seed_v4_rows(path)

    schema.upgrade_database(path)

    assert movements.get_movement(path, "m1")["raw_description"] == "Café"


def test_upgrading_a_v4_file_does_not_invent_categories(tmp_path: Path):
    from sigma.db import categories

    path = tmp_path / "v4.db"
    make_version_4_database(path)
    seed_v4_rows(path)

    schema.upgrade_database(path)

    assert categories.list_categories(path) == []
    # ...but they can be offered afterwards, once, without overwriting anything.
    assert categories.seed_defaults(path) > 0
    assert categories.seed_defaults(path) == 0


def test_upgrading_a_v4_file_keeps_balances_and_foreign_keys(tmp_path: Path):
    path = tmp_path / "v4.db"
    make_version_4_database(path)
    seed_v4_rows(path)

    schema.upgrade_database(path)

    assert accounts.get_account(path, "wallet")["balance"] == 50_000
    with transaction(path) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE movements SET review_status = 'nope' WHERE id = 'm1'")


def test_upgrading_a_v4_file_twice_does_nothing(tmp_path: Path):
    path = tmp_path / "v4.db"
    make_version_4_database(path)
    schema.upgrade_database(path)

    assert schema.upgrade_database(path) == SCHEMA_VERSION


# --- Version 6: imports, rules and account institution ---------------------


def make_version_5_database(path: Path) -> None:
    """A file as Sigma 2.0 phase 1 left it: no import_batches, rules or institution."""
    schema.create_database(path)
    with transaction(path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        for idx in (
            "idx_movements_import_hash",
            "idx_transfers_import_hash",
            "idx_movements_import_batch",
            "idx_transfers_import_batch",
        ):
            conn.execute(f"DROP INDEX IF EXISTS {idx}")
        conn.execute("DROP TABLE IF EXISTS rules")
        conn.execute("DROP TABLE IF EXISTS import_batches")
        conn.execute(
            "CREATE TABLE accounts_v5 ("
            " id TEXT PRIMARY KEY, name TEXT NOT NULL,"
            " kind TEXT NOT NULL CHECK (kind IN ('debit', 'credit')),"
            " balance INTEGER NOT NULL DEFAULT 0, credit_limit INTEGER NOT NULL DEFAULT 0,"
            " created_at TEXT NOT NULL, deleted_at TEXT)"
        )
        conn.execute("DROP TABLE accounts")
        conn.execute("ALTER TABLE accounts_v5 RENAME TO accounts")
        conn.execute(
            "CREATE TABLE movements_v5 ("
            " id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('expense', 'income')),"
            " amount INTEGER NOT NULL CHECK (amount > 0), description TEXT NOT NULL,"
            " account_id TEXT NOT NULL REFERENCES accounts(id), date TEXT NOT NULL,"
            " pending INTEGER NOT NULL DEFAULT 1,"
            " reconciliation_id TEXT REFERENCES reconciliations(id),"
            " created_at TEXT NOT NULL, deleted_at TEXT,"
            " category_id TEXT REFERENCES categories(id),"
            " raw_description TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',"
            " review_status TEXT NOT NULL DEFAULT 'confirmed'"
            " CHECK (review_status IN ('to_review', 'confirmed')))"
        )
        conn.execute("DROP TABLE movements")
        conn.execute("ALTER TABLE movements_v5 RENAME TO movements")
        conn.execute(
            "CREATE TABLE transfers_v5 ("
            " id TEXT PRIMARY KEY, from_account TEXT NOT NULL REFERENCES accounts(id),"
            " to_account TEXT NOT NULL REFERENCES accounts(id),"
            " amount INTEGER NOT NULL CHECK (amount > 0),"
            " description TEXT NOT NULL DEFAULT '', date TEXT NOT NULL,"
            " created_at TEXT NOT NULL, deleted_at TEXT,"
            " notes TEXT NOT NULL DEFAULT '',"
            " review_status TEXT NOT NULL DEFAULT 'confirmed'"
            " CHECK (review_status IN ('to_review', 'confirmed')))"
        )
        conn.execute("DROP TABLE transfers")
        conn.execute("ALTER TABLE transfers_v5 RENAME TO transfers")
        conn.execute("UPDATE meta SET value = '5' WHERE key = 'schema_version'")


def test_upgrading_a_v5_file_adds_imports_rules_and_institution(tmp_path: Path):
    path = tmp_path / "v5.db"
    make_version_5_database(path)
    assert schema.schema_version(path) == 5

    assert schema.upgrade_database(path) == SCHEMA_VERSION

    with transaction(path) as conn:
        tables = schema._table_names(conn)
        assert {"import_batches", "rules"} <= tables
        acc_cols = {r["name"] for r in conn.execute("PRAGMA table_info(accounts)")}
        mov_cols = {r["name"] for r in conn.execute("PRAGMA table_info(movements)")}
        trf_cols = {r["name"] for r in conn.execute("PRAGMA table_info(transfers)")}
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert "institution" in acc_cols
    assert {"import_batch_id", "import_hash"} <= mov_cols
    assert {"import_batch_id", "import_hash"} <= trf_cols


def test_import_hash_partial_unique_index_allows_soft_deleted_reimport(db: Path):
    accounts.create_account(db, "cta", "Cuenta", "debit", balance=100_000)
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO movements (id, kind, amount, description, account_id, date,"
            " created_at, import_hash)"
            " VALUES ('m1', 'expense', 1000, 'Café', 'cta', '2026-12-01', 'ts1', 'hash-abc')"
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO movements (id, kind, amount, description, account_id, date,"
                " created_at, import_hash)"
                " VALUES ('m2', 'expense', 1000, 'Café', 'cta', '2026-12-01', 'ts2', 'hash-abc')"
            )
        # Soft-deleting m1 frees the hash for a re-import.
        conn.execute("UPDATE movements SET deleted_at = 'ts-del' WHERE id = 'm1'")
        conn.execute(
            "INSERT INTO movements (id, kind, amount, description, account_id, date,"
            " created_at, import_hash)"
            " VALUES ('m3', 'expense', 1000, 'Café', 'cta', '2026-12-01', 'ts3', 'hash-abc')"
        )


# --- Version 7: reconciliation per account ----------------------------------------


def make_version_6_database(path: Path) -> None:
    """A file as Sigma 2.0 phase 2 left it: global reconciliations without balances."""
    schema.create_database(path)
    with transaction(path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("DROP INDEX IF EXISTS idx_reconciliations_account")
        conn.execute("DROP INDEX IF EXISTS idx_movements_reconciliation")
        conn.execute("DROP TABLE reconciliations")
        conn.execute(
            "CREATE TABLE reconciliations ("
            " id TEXT PRIMARY KEY, net_amount INTEGER NOT NULL,"
            " movement_count INTEGER NOT NULL DEFAULT 0, date TEXT NOT NULL,"
            " created_at TEXT NOT NULL)"
        )
        conn.execute("UPDATE meta SET value = '6' WHERE key = 'schema_version'")


def seed_v6_history(path: Path) -> None:
    """Two 1.x reconciliations: one that closed a movement and one migrated empty."""
    accounts.create_account(path, "wallet", "Efectivo", "debit", balance=90_000)
    with transaction(path) as conn:
        conn.execute(
            "INSERT INTO reconciliations (id, net_amount, movement_count, date, created_at)"
            " VALUES ('r1', -10000, 1, '2026-11-30', '2026-11-30T10:00:00'),"
            "        ('r0', 5000, 0, '2026-10-31', '2026-10-31T10:00:00')"
        )
        conn.execute(
            "INSERT INTO movements (id, kind, amount, description, account_id, date, pending,"
            " reconciliation_id, created_at, review_status) VALUES"
            " ('m1', 'expense', 10000, 'Arriendo', 'wallet', '2026-11-20', 0, 'r1',"
            " '2026-11-20T10:00:00', 'confirmed')"
        )


def test_upgrading_a_v6_file_adds_the_reconciliation_columns(tmp_path: Path):
    path = tmp_path / "v6.db"
    make_version_6_database(path)
    assert schema.schema_version(path) == 6

    assert schema.upgrade_database(path) == SCHEMA_VERSION

    with transaction(path) as conn:
        columns = {r["name"] for r in conn.execute("PRAGMA table_info(reconciliations)")}
        indexes = {r["name"] for r in conn.execute("PRAGMA index_list(reconciliations)")}
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    added = {"account_id", "statement_balance", "calculated_balance", "difference", "notes"}
    assert added <= columns
    assert "idx_reconciliations_account" in indexes


def test_the_1x_global_reconciliations_become_claims(tmp_path: Path):
    path = tmp_path / "v6.db"
    make_version_6_database(path)
    seed_v6_history(path)

    schema.upgrade_database(path)

    by_id = {c["id"]: c for c in claims.list_claims(path)}
    assert set(by_id) == {"r1", "r0"}
    assert (by_id["r1"]["total"], by_id["r1"]["movement_count"]) == (10_000, 1)
    assert (by_id["r0"]["total"], by_id["r0"]["movement_count"]) == (-5_000, 0)
    assert by_id["r1"]["date"] == "2026-11-30"
    assert reconciliations.list_reconciliations(path) == []
    (row,) = claims.claim_movements(path, "r1")
    assert (row["description"], row["reconciliation_id"], row["review_status"]) == (
        "Arriendo", None, "confirmed",
    )
    assert accounts.get_account(path, "wallet")["balance"] == 90_000
    with transaction(path) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_moving_to_claims_spares_account_closes_and_newer_marks(db: Path):
    accounts.create_account(db, "wallet", "Efectivo", "debit", balance=100_000)
    sealed = movements.create_movement(db, "expense", 1_000, "Sellado", "wallet", "2026-12-01")
    close = reconciliations.run_reconciliation(db, "wallet", 99_000, "2026-12-02")
    old = movements.create_movement(db, "expense", 2_000, "Viejo", "wallet", "2026-12-03")
    again = movements.create_movement(
        db, "expense", 3_000, "De nuevo", "wallet", "2026-12-03", to_claim=True
    )
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO reconciliations (id, net_amount, movement_count, date, created_at)"
            " VALUES ('old', -5000, 2, '2026-12-04', 'ts')"
        )
        conn.execute(
            "UPDATE movements SET reconciliation_id = 'old' WHERE id IN (?, ?)",
            (old["id"], again["id"]),
        )
        conn.execute("UPDATE meta SET value = '9' WHERE key = 'schema_version'")

    schema.upgrade_database(db)

    assert [r["id"] for r in reconciliations.list_reconciliations(db)] == [close["id"]]
    assert movements.get_movement(db, sealed["id"])["reconciliation_id"] == close["id"]
    assert movements.get_movement(db, old["id"])["claim_id"] == "old"
    marked = movements.get_movement(db, again["id"])
    assert (marked["to_claim"], marked["claim_id"], marked["reconciliation_id"]) == (1, None, None)


def test_a_v6_file_can_run_an_account_reconciliation_after_upgrading(tmp_path: Path):
    path = tmp_path / "v6.db"
    make_version_6_database(path)
    seed_v6_history(path)
    schema.upgrade_database(path)

    result = reconciliations.run_reconciliation(path, "wallet", 90_000, "2026-12-01")

    assert result["difference"] == 0
    assert len(reconciliations.list_reconciliations(path)) == 1
    assert result["movement_count"] == 1  # what 1.x closed can be reconciled now
    assert reconciliations.last_reconciled(path) == {"wallet": "2026-12-01"}


def test_upgrading_a_v6_file_twice_does_nothing(tmp_path: Path):
    path = tmp_path / "v6.db"
    make_version_6_database(path)
    schema.upgrade_database(path)

    assert schema.upgrade_database(path) == SCHEMA_VERSION


def test_the_upgrade_to_v7_tolerates_columns_that_are_already_there(db: Path):
    with transaction(db) as conn:
        conn.execute("UPDATE meta SET value = '6' WHERE key = 'schema_version'")

    assert schema.upgrade_database(db) == SCHEMA_VERSION


# --- Version 8: linked transfers and recurring verdicts -----------------------------


def make_version_7_database(path: Path) -> None:
    """A file as Sigma 2.0 phase 3 left it: one import hash per transfer, no verdicts."""
    schema.create_database(path)
    with transaction(path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("DROP INDEX IF EXISTS idx_transfers_secondary_hash")
        conn.execute("ALTER TABLE transfers DROP COLUMN secondary_import_hash")
        conn.execute("ALTER TABLE transfers DROP COLUMN linked")
        conn.execute("DROP TABLE recurring_marks")
        conn.execute("UPDATE meta SET value = '7' WHERE key = 'schema_version'")


def test_upgrading_a_v7_file_adds_the_second_hash_and_the_verdicts(tmp_path: Path):
    path = tmp_path / "v7.db"
    make_version_7_database(path)
    assert schema.schema_version(path) == 7

    assert schema.upgrade_database(path) == SCHEMA_VERSION

    with transaction(path) as conn:
        columns = {r["name"] for r in conn.execute("PRAGMA table_info(transfers)")}
        indexes = {r["name"] for r in conn.execute("PRAGMA index_list(transfers)")}
        tables = schema._table_names(conn)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert {"secondary_import_hash", "linked"} <= columns
    assert "idx_transfers_secondary_hash" in indexes
    assert "recurring_marks" in tables


def test_upgrading_a_v7_file_keeps_transfers_and_balances(tmp_path: Path):
    path = tmp_path / "v7.db"
    make_version_7_database(path)
    accounts.create_account(path, "wallet", "Efectivo", "debit", balance=50_000)
    accounts.create_account(path, "bank", "Banco", "debit")
    transfers.create_transfer(path, "wallet", "bank", 20_000, description="Ahorro")

    schema.upgrade_database(path)

    [row] = [r for r in movements.list_activity(path) if r["record"] == "transfer"]
    assert (row["amount"], row["description"]) == (20_000, "Ahorro")
    assert accounts.get_account(path, "wallet")["balance"] == 30_000
    assert accounts.get_account(path, "bank")["balance"] == 20_000


def test_the_upgrade_to_v8_tolerates_objects_that_are_already_there(db: Path):
    with transaction(db) as conn:
        conn.execute("UPDATE meta SET value = '7' WHERE key = 'schema_version'")

    assert schema.upgrade_database(db) == SCHEMA_VERSION


def test_a_secondary_import_hash_is_unique_among_live_transfers(db: Path):
    accounts.create_account(db, "a", "A", "debit", balance=100_000)
    accounts.create_account(db, "b", "B", "debit")
    with transaction(db) as conn:
        for number in (1, 2):
            conn.execute(
                "INSERT INTO transfers (id, from_account, to_account, amount, date, created_at,"
                " secondary_import_hash) VALUES (?, 'a', 'b', 100, '2026-12-01', 'ts', ?)",
                (f"t{number}", "hash-x" if number == 1 else "hash-y"),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE transfers SET secondary_import_hash = 'hash-x' WHERE id = 't2'")
        conn.execute("UPDATE transfers SET deleted_at = 'ts' WHERE id = 't1'")
        conn.execute("UPDATE transfers SET secondary_import_hash = 'hash-x' WHERE id = 't2'")


# --- Version 9: claims ---------------------------------------------------------


def make_version_8_database(path: Path) -> None:
    create_database(path)
    with transaction(path) as conn:
        conn.execute("DROP INDEX idx_movements_claim")
        conn.execute("ALTER TABLE movements DROP COLUMN claim_id")
        conn.execute("ALTER TABLE movements DROP COLUMN to_claim")
        conn.execute("DROP TABLE claims")
        conn.execute("UPDATE meta SET value = '8' WHERE key = 'schema_version'")


def test_upgrading_a_v8_file_adds_claims_and_marks_nothing(tmp_path: Path):
    path = tmp_path / "v8.db"
    make_version_8_database(path)
    with transaction(path) as conn:
        conn.execute(
            "INSERT INTO accounts (id, name, kind, balance, created_at)"
            " VALUES ('wallet', 'Efectivo', 'debit', 40000, 'ts')"
        )
        conn.execute(
            "INSERT INTO movements (id, kind, amount, description, account_id, date, pending,"
            " review_status, created_at)"
            " VALUES ('m1', 'expense', 1000, 'Café', 'wallet', '2026-12-01', 1, 'to_review', 'ts')"
        )

    assert schema.upgrade_database(path) == SCHEMA_VERSION

    [row] = movements.list_activity(path)
    assert (row["to_claim"], row["claim_id"], row["review_status"]) == (0, None, "to_review")
    assert accounts.get_account(path, "wallet")["balance"] == 40_000
    with transaction(path) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.execute("UPDATE meta SET value = '8' WHERE key = 'schema_version'")
    assert schema.upgrade_database(path) == SCHEMA_VERSION  # running it twice is harmless


# --- Version 11: debts ---------------------------------------------------------


def test_upgrading_a_v10_file_adds_debts_and_changes_no_other_row(tmp_path: Path):
    path = tmp_path / "v10.db"
    create_database(path)
    accounts.create_account(path, "wallet", "Efectivo", "debit", balance=50_000)
    accounts.create_account(path, "bank", "Banco", "debit")
    movements.create_movement(path, "expense", 1_000, "Café", "wallet", to_claim=True)
    claims.create_claim(path, "Viaje")
    transfers.create_transfer(path, "wallet", "bank", 20_000)

    def rows() -> dict[str, list[tuple]]:
        with transaction(path) as conn:
            return {
                table: [tuple(row) for row in conn.execute(f"SELECT * FROM {table}")]
                for table in sorted(schema._table_names(conn) - {"meta", "debts"})
            }

    with transaction(path) as conn:
        conn.execute("DROP TABLE debts")
        conn.execute("UPDATE meta SET value = '10' WHERE key = 'schema_version'")
    before = rows()

    assert schema.upgrade_database(path) == SCHEMA_VERSION

    assert rows() == before
    debt = debts.create_debt(path, "Uno", 5_000)
    with transaction(path) as conn:
        conn.execute("UPDATE meta SET value = '10' WHERE key = 'schema_version'")
    assert schema.upgrade_database(path) == SCHEMA_VERSION  # running it twice is harmless
    assert debts.list_debts(path) == [debt]

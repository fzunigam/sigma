"""Database schema, creation and migration from the pre-1.0 format."""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Callable
from pathlib import Path

from sigma.db.connection import connect, now, transaction

SCHEMA_VERSION = 11

SCHEMA = """
CREATE TABLE accounts (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('debit', 'credit')),
    balance      INTEGER NOT NULL DEFAULT 0,
    credit_limit INTEGER NOT NULL DEFAULT 0,
    institution  TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    deleted_at   TEXT
);

CREATE TABLE reconciliations (
    id                 TEXT PRIMARY KEY,
    net_amount         INTEGER NOT NULL,
    movement_count     INTEGER NOT NULL DEFAULT 0,
    date               TEXT NOT NULL,
    created_at         TEXT NOT NULL,
    account_id         TEXT REFERENCES accounts(id),
    statement_balance  INTEGER,
    calculated_balance INTEGER,
    difference         INTEGER,
    notes              TEXT NOT NULL DEFAULT ''
);

CREATE TABLE claims (
    id             TEXT PRIMARY KEY,
    name           TEXT NOT NULL DEFAULT '',
    total          INTEGER NOT NULL,
    movement_count INTEGER NOT NULL,
    date           TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    deleted_at     TEXT
);

CREATE TABLE categories (
    id         TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    kind       TEXT NOT NULL DEFAULT 'expense' CHECK (kind IN ('expense', 'income', 'both')),
    color      TEXT NOT NULL DEFAULT 'slate',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE import_batches (
    id                 TEXT PRIMARY KEY,
    source             TEXT NOT NULL,
    account_id         TEXT REFERENCES accounts(id),
    filename           TEXT NOT NULL DEFAULT '',
    statement_end_date TEXT,
    statement_balance  INTEGER,
    total_rows         INTEGER NOT NULL DEFAULT 0,
    imported_count     INTEGER NOT NULL DEFAULT 0,
    skipped_count      INTEGER NOT NULL DEFAULT 0,
    created_at         TEXT NOT NULL
);

CREATE TABLE rules (
    id                      TEXT PRIMARY KEY,
    name                    TEXT NOT NULL,
    priority                INTEGER NOT NULL DEFAULT 100,
    enabled                 INTEGER NOT NULL DEFAULT 1,
    match_field             TEXT NOT NULL DEFAULT 'raw_description',
    match_type              TEXT NOT NULL
                            CHECK (match_type IN ('contains', 'starts_with', 'exact', 'regex')),
    match_value             TEXT NOT NULL,
    account_id              TEXT REFERENCES accounts(id),
    kind_filter             TEXT CHECK (kind_filter IN ('expense', 'income')),
    set_description         TEXT,
    set_category_id         TEXT REFERENCES categories(id),
    set_transfer_account_id TEXT REFERENCES accounts(id),
    auto_confirm            INTEGER NOT NULL DEFAULT 0,
    created_at              TEXT NOT NULL
);

CREATE TABLE movements (
    id                TEXT PRIMARY KEY,
    kind              TEXT NOT NULL CHECK (kind IN ('expense', 'income')),
    amount            INTEGER NOT NULL CHECK (amount > 0),
    description       TEXT NOT NULL,
    account_id        TEXT NOT NULL REFERENCES accounts(id),
    date              TEXT NOT NULL,
    pending           INTEGER NOT NULL DEFAULT 1,
    reconciliation_id TEXT REFERENCES reconciliations(id),
    created_at        TEXT NOT NULL,
    deleted_at        TEXT,
    category_id       TEXT REFERENCES categories(id),
    raw_description   TEXT NOT NULL DEFAULT '',
    notes             TEXT NOT NULL DEFAULT '',
    review_status     TEXT NOT NULL DEFAULT 'confirmed'
                      CHECK (review_status IN ('to_review', 'confirmed')),
    import_batch_id   TEXT REFERENCES import_batches(id),
    import_hash       TEXT,
    to_claim          INTEGER NOT NULL DEFAULT 0,
    claim_id          TEXT REFERENCES claims(id)
);

CREATE TABLE transfers (
    id              TEXT PRIMARY KEY,
    from_account    TEXT NOT NULL REFERENCES accounts(id),
    to_account      TEXT NOT NULL REFERENCES accounts(id),
    amount          INTEGER NOT NULL CHECK (amount > 0),
    description     TEXT NOT NULL DEFAULT '',
    date            TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    deleted_at      TEXT,
    notes           TEXT NOT NULL DEFAULT '',
    review_status   TEXT NOT NULL DEFAULT 'confirmed'
                    CHECK (review_status IN ('to_review', 'confirmed')),
    import_batch_id TEXT REFERENCES import_batches(id),
    import_hash     TEXT,
    secondary_import_hash TEXT,
    linked          INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE recurring_marks (
    key        TEXT PRIMARY KEY,
    status     TEXT NOT NULL CHECK (status IN ('confirmed', 'dismissed')),
    label      TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE debts (
    id         TEXT PRIMARY KEY,
    person     TEXT NOT NULL,
    amount     INTEGER NOT NULL CHECK (amount > 0),
    note       TEXT NOT NULL DEFAULT '',
    date       TEXT NOT NULL,
    paid_at    TEXT,
    created_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX idx_movements_date ON movements(date);
CREATE INDEX idx_movements_pending ON movements(pending) WHERE deleted_at IS NULL;
CREATE INDEX idx_transfers_date ON transfers(date);
CREATE INDEX idx_movements_category ON movements(category_id);
CREATE INDEX idx_movements_review ON movements(review_status) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX idx_movements_import_hash ON movements(import_hash)
    WHERE import_hash IS NOT NULL AND deleted_at IS NULL;
CREATE UNIQUE INDEX idx_transfers_import_hash ON transfers(import_hash)
    WHERE import_hash IS NOT NULL AND deleted_at IS NULL;
CREATE UNIQUE INDEX idx_transfers_secondary_hash ON transfers(secondary_import_hash)
    WHERE secondary_import_hash IS NOT NULL AND deleted_at IS NULL;
CREATE INDEX idx_movements_import_batch ON movements(import_batch_id);
CREATE INDEX idx_transfers_import_batch ON transfers(import_batch_id);
CREATE INDEX idx_reconciliations_account ON reconciliations(account_id, date);
CREATE INDEX idx_movements_reconciliation ON movements(reconciliation_id);
CREATE INDEX idx_movements_claim ON movements(claim_id);
"""

# A sober starting set, offered only to brand-new files. Colours are tokens of
# the interface palette (`--cat-*` in styles.css), never literal values.
DEFAULT_CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("Supermercado", "expense", "blue"),
    ("Comida fuera", "expense", "fuchsia"),
    ("Transporte", "expense", "sky"),
    ("Hogar y cuentas", "expense", "indigo"),
    ("Salud", "expense", "violet"),
    ("Ocio", "expense", "stone"),
    ("Compras", "expense", "slate"),
    ("Sueldo", "income", "blue"),
    ("Otros ingresos", "income", "sky"),
)


def seed_default_categories(conn: sqlite3.Connection) -> int:
    """Insert the starting categories. Returns how many were written."""
    stamp = now()
    for order, (name, kind, color) in enumerate(DEFAULT_CATEGORIES):
        conn.execute(
            "INSERT INTO categories (id, name, kind, color, sort_order, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (new_id(), name, kind, color, order, stamp),
        )
    return len(DEFAULT_CATEGORIES)


def create_database(db_path: Path) -> None:
    """Create an empty Sigma database at ``db_path``.

    Raises ``FileExistsError`` if a non-empty file is already there, so an
    accidental pick in the save dialog can never wipe existing data.
    """
    if db_path.exists() and db_path.stat().st_size > 0:
        raise FileExistsError(f"Ya existe un archivo con datos en {db_path}")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    with transaction(db_path) as conn:
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT INTO meta (key, value) VALUES ('schema_version', ?)",
            (str(SCHEMA_VERSION),),
        )
        seed_default_categories(conn)


def is_sigma_database(db_path: Path) -> bool:
    """True if the file is a Sigma database in the current format."""
    if not db_path.exists():
        return False
    try:
        with connect(db_path) as conn:
            return _table_names(conn) >= {"accounts", "movements", "reconciliations", "meta"}
    except sqlite3.DatabaseError:
        return False


def is_legacy_database(db_path: Path) -> bool:
    """True if the file is a pre-1.0 Sigma database (``movement_marks`` era)."""
    if not db_path.exists():
        return False
    try:
        with connect(db_path) as conn:
            tables = _table_names(conn)
            return "movement_marks" in tables and "meta" not in tables
    except sqlite3.DatabaseError:
        return False


def _table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {row["name"] for row in rows}


# --- Upgrades between formats ----------------------------------------------


def _add_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    """``ADD COLUMN`` that tolerates the column already being there."""
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _upgrade_to_5(conn: sqlite3.Connection) -> None:
    """Sigma 2.0: categories, notes and a review status on movements and transfers.

    Idempotent on purpose: every statement checks before it acts. Existing rows
    keep their meaning — what was pending reconciliation is now "to review" —
    and no category is invented for them: the starting set is only seeded into
    brand-new files, never into one that already has history.
    """
    if not conn.in_transaction:
        conn.execute("BEGIN")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS categories (
            id         TEXT PRIMARY KEY,
            name       TEXT NOT NULL,
            kind       TEXT NOT NULL DEFAULT 'expense'
                       CHECK (kind IN ('expense', 'income', 'both')),
            color      TEXT NOT NULL DEFAULT 'slate',
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            deleted_at TEXT
        )
        """
    )
    review = "TEXT NOT NULL DEFAULT 'confirmed' CHECK (review_status IN ('to_review', 'confirmed'))"
    _add_column(conn, "movements", "category_id", "TEXT REFERENCES categories(id)")
    _add_column(conn, "movements", "raw_description", "TEXT NOT NULL DEFAULT ''")
    _add_column(conn, "movements", "notes", "TEXT NOT NULL DEFAULT ''")
    _add_column(conn, "movements", "review_status", review)
    _add_column(conn, "transfers", "notes", "TEXT NOT NULL DEFAULT ''")
    _add_column(conn, "transfers", "review_status", review)

    conn.execute("UPDATE movements SET raw_description = description WHERE raw_description = ''")
    conn.execute(
        "UPDATE movements SET review_status ="
        " CASE WHEN pending = 1 THEN 'to_review' ELSE 'confirmed' END"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_movements_category ON movements(category_id)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_movements_review ON movements(review_status)"
        " WHERE deleted_at IS NULL"
    )


def _upgrade_to_6(conn: sqlite3.Connection) -> None:
    """Sigma 2.0 phase 2: import batches, rules, import hashes and account institution."""
    if not conn.in_transaction:
        conn.execute("BEGIN")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS import_batches (
            id                 TEXT PRIMARY KEY,
            source             TEXT NOT NULL,
            account_id         TEXT REFERENCES accounts(id),
            filename           TEXT NOT NULL DEFAULT '',
            statement_end_date TEXT,
            statement_balance  INTEGER,
            total_rows         INTEGER NOT NULL DEFAULT 0,
            imported_count     INTEGER NOT NULL DEFAULT 0,
            skipped_count      INTEGER NOT NULL DEFAULT 0,
            created_at         TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS rules (
            id                      TEXT PRIMARY KEY,
            name                    TEXT NOT NULL,
            priority                INTEGER NOT NULL DEFAULT 100,
            enabled                 INTEGER NOT NULL DEFAULT 1,
            match_field             TEXT NOT NULL DEFAULT 'raw_description',
            match_type              TEXT NOT NULL CHECK (
                                        match_type IN ('contains','starts_with','exact','regex')
                                    ),
            match_value             TEXT NOT NULL,
            account_id              TEXT REFERENCES accounts(id),
            kind_filter             TEXT CHECK (kind_filter IN ('expense','income')),
            set_description         TEXT,
            set_category_id         TEXT REFERENCES categories(id),
            set_transfer_account_id TEXT REFERENCES accounts(id),
            auto_confirm            INTEGER NOT NULL DEFAULT 0,
            created_at              TEXT NOT NULL
        )
        """
    )
    _add_column(conn, "accounts", "institution", "TEXT NOT NULL DEFAULT ''")
    _add_column(conn, "movements", "import_batch_id", "TEXT REFERENCES import_batches(id)")
    _add_column(conn, "movements", "import_hash", "TEXT")
    _add_column(conn, "transfers", "import_batch_id", "TEXT REFERENCES import_batches(id)")
    _add_column(conn, "transfers", "import_hash", "TEXT")

    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_movements_import_hash ON movements(import_hash)"
        " WHERE import_hash IS NOT NULL AND deleted_at IS NULL"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_transfers_import_hash ON transfers(import_hash)"
        " WHERE import_hash IS NOT NULL AND deleted_at IS NULL"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_movements_import_batch ON movements(import_batch_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_transfers_import_batch ON transfers(import_batch_id)"
    )


def _upgrade_to_7(conn: sqlite3.Connection) -> None:
    """Sigma 2.0 phase 3: a reconciliation closes one account against its bank balance.

    Every column is nullable (or has a default) so the 1.x reconciliations,
    which were global and recorded no balances, stay exactly as they were.
    """
    if not conn.in_transaction:
        conn.execute("BEGIN")
    _add_column(conn, "reconciliations", "account_id", "TEXT REFERENCES accounts(id)")
    _add_column(conn, "reconciliations", "statement_balance", "INTEGER")
    _add_column(conn, "reconciliations", "calculated_balance", "INTEGER")
    _add_column(conn, "reconciliations", "difference", "INTEGER")
    _add_column(conn, "reconciliations", "notes", "TEXT NOT NULL DEFAULT ''")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_reconciliations_account"
        " ON reconciliations(account_id, date)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_movements_reconciliation"
        " ON movements(reconciliation_id)"
    )


def _upgrade_to_8(conn: sqlite3.Connection) -> None:
    """Sigma 2.0 phase 4: linked transfers keep both statements' hashes, and
    the user's verdicts on recurring expenses are remembered.

    A transfer linked from the two sides of a payment carries the hash of each
    one, so importing either statement again still recognises its row, and
    ``linked`` marks it so it can be split back into those two sides.
    """
    if not conn.in_transaction:
        conn.execute("BEGIN")
    _add_column(conn, "transfers", "secondary_import_hash", "TEXT")
    _add_column(conn, "transfers", "linked", "INTEGER NOT NULL DEFAULT 0")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_transfers_secondary_hash"
        " ON transfers(secondary_import_hash)"
        " WHERE secondary_import_hash IS NOT NULL AND deleted_at IS NULL"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS recurring_marks (
            key        TEXT PRIMARY KEY,
            status     TEXT NOT NULL CHECK (status IN ('confirmed', 'dismissed')),
            label      TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """
    )


def _upgrade_to_9(conn: sqlite3.Connection) -> None:
    """Claims: movements marked to be paid back, closed apart from reconciliation.

    Nothing is marked for existing rows. The 1.x mark became "to review" in
    version 5, and the two can no longer be told apart.
    """
    if not conn.in_transaction:
        conn.execute("BEGIN")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS claims (
            id             TEXT PRIMARY KEY,
            name           TEXT NOT NULL DEFAULT '',
            total          INTEGER NOT NULL,
            movement_count INTEGER NOT NULL,
            date           TEXT NOT NULL,
            created_at     TEXT NOT NULL,
            deleted_at     TEXT
        )
        """
    )
    _add_column(conn, "movements", "to_claim", "INTEGER NOT NULL DEFAULT 0")
    _add_column(conn, "movements", "claim_id", "TEXT REFERENCES claims(id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_movements_claim ON movements(claim_id)")


def _upgrade_to_10(conn: sqlite3.Connection) -> None:
    """The global reconciliations of 1.x were claims under another name: move them.

    They are the ones without an account. Each keeps its id, date and count, and
    the movements it closed go with it, free again to be reconciled against the
    bank. Balances and review statuses are not touched.
    """
    if not conn.in_transaction:
        conn.execute("BEGIN")
    old = "SELECT id FROM reconciliations WHERE account_id IS NULL"
    conn.execute(
        "INSERT INTO claims (id, name, total, movement_count, date, created_at)"
        " SELECT id, '', -net_amount, movement_count, date, created_at"
        " FROM reconciliations WHERE account_id IS NULL"
    )
    # A movement claimed again since version 9 stays where the person put it.
    conn.execute(
        "UPDATE movements SET claim_id = reconciliation_id"
        f" WHERE reconciliation_id IN ({old}) AND claim_id IS NULL AND to_claim = 0"
    )
    conn.execute(
        f"UPDATE movements SET reconciliation_id = NULL WHERE reconciliation_id IN ({old})"
    )
    conn.execute("DELETE FROM reconciliations WHERE account_id IS NULL")


def _upgrade_to_11(conn: sqlite3.Connection) -> None:
    """Debts: what other people owe. A table of its own, linked to nothing."""
    if not conn.in_transaction:
        conn.execute("BEGIN")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS debts (
            id         TEXT PRIMARY KEY,
            person     TEXT NOT NULL,
            amount     INTEGER NOT NULL CHECK (amount > 0),
            note       TEXT NOT NULL DEFAULT '',
            date       TEXT NOT NULL,
            paid_at    TEXT,
            created_at TEXT NOT NULL,
            deleted_at TEXT
        )
        """
    )


# One entry per version, holding the statements that take the file from the
# previous version to that one. They run in order inside a single transaction.
Step = str | Callable[[sqlite3.Connection], None]
UPGRADES: dict[int, tuple[Step, ...]] = {
    2: ("ALTER TABLE transfers ADD COLUMN description TEXT NOT NULL DEFAULT ''",),
    # 1.3.0 added investment accounts here and 1.4.0 removed them (see
    # docs/decisiones/0006-retirar-inversiones.md). A file that skipped 1.3.0
    # has nothing to add, so this step is empty and step 4 cleans up.
    3: (),
    # Takes the investment feature back out. PRAGMA foreign_keys must run
    # before the transaction starts, and the UPDATE is the first DML so every
    # DDL after it shares that transaction. Investment accounts become debit
    # accounts, archived when their peso balance is zero so nothing disappears
    # from the totals. The accounts table is rebuilt to restore the CHECK.
    4: (
        "PRAGMA foreign_keys = OFF",
        "UPDATE accounts SET kind = 'debit', deleted_at = COALESCE(deleted_at,"
        " CASE WHEN balance = 0 THEN strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime') END)"
        " WHERE kind = 'investment'",
        "DROP TABLE IF EXISTS investment_value_history",
        "DROP TABLE IF EXISTS fx_rates",
        "DROP TABLE IF EXISTS security_prices",
        "DROP TABLE IF EXISTS investment_transactions",
        "DROP TABLE IF EXISTS investment_holdings",
        "DROP TABLE IF EXISTS investment_cash_usd",
        """
        CREATE TABLE accounts_new (
            id           TEXT PRIMARY KEY,
            name         TEXT NOT NULL,
            kind         TEXT NOT NULL CHECK (kind IN ('debit', 'credit')),
            balance      INTEGER NOT NULL DEFAULT 0,
            credit_limit INTEGER NOT NULL DEFAULT 0,
            created_at   TEXT NOT NULL,
            deleted_at   TEXT
        )
        """,
        "INSERT INTO accounts_new SELECT"
        " id, name, kind, balance, credit_limit, created_at, deleted_at FROM accounts",
        "DROP TABLE accounts",
        "ALTER TABLE accounts_new RENAME TO accounts",
    ),
    # Categories, notes and review status. See docs/base-de-datos.md.
    5: (_upgrade_to_5,),
    # Statement imports, automatic rules and account institution.
    6: (_upgrade_to_6,),
    # Reconciliation per account: statement balance, calculated balance, difference.
    7: (_upgrade_to_7,),
    # Linked transfers (second import hash) and recurring-expense verdicts.
    8: (_upgrade_to_8,),
    # Claims: movements marked to be paid back.
    9: (_upgrade_to_9,),
    # Global 1.x reconciliations become claims.
    10: (_upgrade_to_10,),
    # What other people owe, as a plain register.
    11: (_upgrade_to_11,),
}


def schema_version(db_path: Path) -> int:
    """The format version of an existing database. Files from 1.0.0 report 1."""
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT value FROM meta WHERE key = 'schema_version'"
        ).fetchone()
    try:
        return int(row["value"]) if row else 1
    except (TypeError, ValueError):
        return 1


def needs_upgrade(db_path: Path) -> bool:
    return schema_version(db_path) < SCHEMA_VERSION


def upgrade_database(db_path: Path) -> int:
    """Bring an older database up to :data:`SCHEMA_VERSION`.

    Raises ``ValueError`` if the file was written by a newer Sigma: opening it
    anyway would silently drop whatever that version added.
    """
    version = schema_version(db_path)
    if version > SCHEMA_VERSION:
        raise ValueError(
            "Ese archivo fue creado por una versión más nueva de Sigma. "
            "Actualiza la aplicación para abrirlo."
        )
    if version == SCHEMA_VERSION:
        return version

    with transaction(db_path) as conn:
        for step in range(version + 1, SCHEMA_VERSION + 1):
            for statement in UPGRADES[step]:
                if callable(statement):
                    statement(conn)
                else:
                    conn.execute(statement)
        conn.execute(
            "INSERT INTO meta (key, value) VALUES ('schema_version', ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(SCHEMA_VERSION),),
        )
    return SCHEMA_VERSION


# --- Migration from the pre-1.0 format -------------------------------------


def migrate_legacy_database(
    source: Path,
    target: Path,
    defaults: dict[str, str] | None = None,
) -> dict[str, int]:
    """Copy a pre-1.0 database into a fresh 1.0 database at ``target``.

    ``source`` is never modified. Returns the number of rows migrated per table
    so the caller can show a summary and the tests can assert on it.

    Structural changes handled here:

    * ``accounts.type`` becomes ``accounts.kind``.
    * ``movement_marks.marked`` folds into ``movements.pending``.
    * ``movements.created_at`` held the movement's *date*; it becomes ``date``,
      and the real audit timestamp comes from the old ``updated_at``.
    * ``render_history`` becomes ``claims``. Old rows recorded only a
      net amount, so the link back to their movements cannot be recovered:
      already-rendered movements land with ``pending = 0`` and no
      ``claim_id``.
    """
    if not is_legacy_database(source):
        raise ValueError(f"{source} no es una base de datos Sigma anterior a 1.0")

    create_database(target)
    counts = {"accounts": 0, "movements": 0, "transfers": 0, "claims": 0}

    with connect(source) as old, transaction(target) as new:
        for row in old.execute("SELECT * FROM accounts"):
            deleted_at = row["deleted_at"]
            # The old code reassigned orphaned records to a reserved 'deleted'
            # account and left it visible-but-filtered. Keep the row so those
            # records still resolve, but mark it deleted so it stays out of the way.
            if row["id"] == "deleted" and not deleted_at:
                deleted_at = row["updated_at"]
            new.execute(
                "INSERT INTO accounts"
                " (id, name, kind, balance, credit_limit, created_at, deleted_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    row["id"],
                    row["name"],
                    row["type"],
                    row["balance"],
                    row["credit_limit"] or 0,
                    row["updated_at"],
                    deleted_at,
                ),
            )
            counts["accounts"] += 1

        for row in old.execute("SELECT * FROM render_history ORDER BY rendered_at"):
            if row["deleted_at"]:
                continue
            new.execute(
                "INSERT INTO claims (id, total, movement_count, date, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (row["id"], -row["net_amount"], 0, row["rendered_at"], row["updated_at"]),
            )
            counts["claims"] += 1

        movements = old.execute(
            "SELECT m.*, COALESCE(mk.marked, 0) AS marked"
            " FROM movements m LEFT JOIN movement_marks mk ON mk.movement_id = m.id"
        )
        for row in movements:
            new.execute(
                "INSERT INTO movements"
                " (id, kind, amount, description, raw_description, account_id, date, pending,"
                "  review_status, reconciliation_id, created_at, deleted_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)",
                (
                    row["id"],
                    row["type"],
                    row["amount"],
                    row["description"],
                    row["description"],
                    row["account_id"],
                    _date_only(row["created_at"]),
                    int(row["marked"]),
                    "to_review" if row["marked"] else "confirmed",
                    row["updated_at"],
                    row["deleted_at"],
                ),
            )
            counts["movements"] += 1

        for row in old.execute("SELECT * FROM transfers"):
            new.execute(
                "INSERT INTO transfers"
                " (id, from_account, to_account, amount, date, created_at, deleted_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    row["id"],
                    row["from_account"],
                    row["to_account"],
                    row["amount"],
                    _date_only(row["created_at"]),
                    row["updated_at"],
                    row["deleted_at"],
                ),
            )
            counts["transfers"] += 1

        for key, value in (defaults or {}).items():
            new.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value)
            )
        new.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('migrated_at', ?)", (now(),)
        )

    return counts


def _date_only(value: str) -> str:
    """Legacy rows stored dates as ``YYYY-MM-DD`` but a few carried a time part."""
    return value.split("T")[0].split(" ")[0]


def new_id() -> str:
    return str(uuid.uuid4())

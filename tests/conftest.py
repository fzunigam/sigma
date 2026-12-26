from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from sigma.db import accounts, connection
from sigma.db.schema import create_database


@pytest.fixture(autouse=True)
def skip_disk_sync(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not wait for the physical disk on every commit.

    ``synchronous=FULL`` only matters if the machine loses power, which no test
    simulates, and on Windows runners it is most of the suite's time. Commits,
    rollbacks and the journal behave the same. ``durable`` tests opt out.
    """
    if request.node.get_closest_marker("durable"):
        return
    configure = connection._configure

    def configure_without_sync(conn: sqlite3.Connection) -> None:
        configure(conn)
        conn.execute("PRAGMA synchronous = OFF")

    monkeypatch.setattr(connection, "_configure", configure_without_sync)


@pytest.fixture
def db(tmp_path: Path) -> Path:
    """An empty Sigma database in a temporary directory."""
    path = tmp_path / "finanzas.db"
    create_database(path)
    return path


@pytest.fixture
def wallet(db: Path) -> dict:
    return accounts.create_account(db, "wallet", "Efectivo", "debit", balance=100_000)


@pytest.fixture
def card(db: Path) -> dict:
    return accounts.create_account(db, "card", "Tarjeta", "credit", credit_limit=500_000)

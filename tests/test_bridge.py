from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sigma.api import app
from sigma.bridge import Bridge


class Window:
    """Stands in for the pywebview window: answers the save dialog with a path."""

    def __init__(self, answer):
        self.answer = answer
        self.asked: dict = {}

    def create_file_dialog(self, dialog_type, **kwargs):
        self.asked = kwargs
        return self.answer


@pytest.fixture(autouse=True)
def open_database(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SIGMA_SETTINGS_DIR", str(tmp_path / "config"))
    client = TestClient(app)
    client.post("/api/database/create", json={"path": str(tmp_path / "finanzas.db")})
    client.post(
        "/api/accounts",
        json={"id": "wallet", "name": "Efectivo", "kind": "debit", "balance": 10_000},
    )
    client.post(
        "/api/movements",
        json={"kind": "expense", "amount": 1_500, "description": "Pan", "date": "2026-12-03"},
    )


def bridge_with(answer) -> tuple[Bridge, Window]:
    window = Window(answer)
    bridge = Bridge()
    bridge.attach(window)
    return bridge, window


def test_export_writes_the_csv_where_the_person_chose(tmp_path: Path):
    target = tmp_path / "salida.csv"
    bridge, window = bridge_with([str(target)])

    result = bridge.export_movements("2026-12-01", "2026-12-31")

    assert result == {"path": str(target)}
    assert target.read_bytes().startswith(b"\xef\xbb\xbfFecha;Tipo;")
    assert "Pan" in target.read_text(encoding="utf-8")
    assert window.asked["save_filename"] == "sigma-movimientos-2026-12-01_2026-12-31.csv"


def test_export_adds_the_extension_when_the_dialog_returns_a_bare_name(tmp_path: Path):
    bridge, _ = bridge_with(str(tmp_path / "salida"))

    result = bridge.export_movements("2026-12-01", "2026-12-31")

    assert result["path"] == str(tmp_path / "salida.csv")
    assert (tmp_path / "salida.csv").exists()


def test_export_filters_by_account(tmp_path: Path):
    target = tmp_path / "otra.csv"
    bridge, _ = bridge_with(str(target))

    bridge.export_movements("2026-12-01", "2026-12-31", "nope")

    assert "Pan" not in target.read_text(encoding="utf-8")


def test_cancelling_the_dialog_writes_nothing(tmp_path: Path):
    bridge, _ = bridge_with(None)

    assert bridge.export_movements("2026-12-01", "2026-12-31") == {"path": None}


def test_a_bad_period_answers_in_spanish_without_opening_the_dialog():
    bridge, window = bridge_with("ignored")

    result = bridge.export_movements("2026-12-31", "2026-12-01")

    assert result["path"] is None
    assert "anterior" in result["error"]
    assert window.asked == {}
    assert bridge.export_movements("nunca", "2026-12-01")["path"] is None


def test_export_without_a_window_does_nothing():
    assert Bridge().export_movements("2026-12-01", "2026-12-31") == {"path": None}


def test_a_claim_is_saved_as_a_pdf(tmp_path: Path):
    client = TestClient(app)
    client.post(
        "/api/movements",
        json={"kind": "expense", "amount": 900, "description": "Taxi", "to_claim": True},
    )
    claim = client.post("/api/claims", json={"name": "Viaje", "date": "2026-12-05"}).json()
    bridge, window = bridge_with(str(tmp_path / "salida"))

    assert bridge.export_claim(claim["id"]) == {"path": str(tmp_path / "salida.pdf")}
    assert (tmp_path / "salida.pdf").read_bytes().startswith(b"%PDF-")
    assert window.asked["save_filename"] == "rendicion-viaje-2026-12-05.pdf"
    assert "no existe" in bridge.export_claim("nope")["error"]


def test_reveal_uses_explorer_on_windows(tmp_path: Path, monkeypatch):
    target = tmp_path / "finanzas.db"
    target.write_text("", encoding="utf-8")
    calls: list[list[str]] = []

    monkeypatch.setattr("sigma.bridge.sys.platform", "win32")
    monkeypatch.setattr("subprocess.run", lambda args, **kwargs: calls.append(list(args)))

    result = Bridge().reveal(str(target))

    assert result == {"ok": True}
    assert calls == [["explorer", "/select,", str(target.resolve())]]

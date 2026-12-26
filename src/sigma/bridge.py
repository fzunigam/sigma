"""Native file dialogs and OS actions, exposed to the interface through pywebview.

The web layer cannot open a real file dialog, and `<input type="file">` only
yields an upload — never a path the app can keep writing to. It is also
unreliable inside WKWebView. So the dialogs are opened by pywebview and the
chosen path is handed back to JavaScript as ``window.pywebview.api``.

Every method returns a plain dict so the frontend can treat a cancelled dialog
(``{"path": None}``) the same way as a successful one.
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

DIALOG_FILTER = ("Base de datos Sigma (*.db)", "*.db")


class Bridge:
    """Methods callable from JavaScript via ``window.pywebview.api``."""

    def __init__(self) -> None:
        self._window: Any = None

    def attach(self, window: Any) -> None:
        self._window = window

    # -- Dialogs ------------------------------------------------------------

    def choose_database(self) -> dict[str, str | None]:
        """Ask for an existing ``.db`` file to open."""
        import webview

        result = self._dialog(webview.OPEN_DIALOG, allow_multiple=False)
        return {"path": result}

    def choose_new_database(self) -> dict[str, str | None]:
        """Ask where to save a new database.

        Defaults to the user's Google Drive folder when one is present, since
        keeping the file in a synced folder is the whole point of choosing it.
        """
        import webview

        result = self._dialog(
            webview.SAVE_DIALOG,
            directory=str(_default_folder()),
            save_filename="finanzas.db",
        )
        return {"path": result}

    def export_movements(
        self,
        date_from: str,
        date_to: str,
        account_id: str | None = None,
        category_id: str | None = None,
    ) -> dict[str, str | None]:
        """Ask where to save a CSV of the movements of a period, and write it there.

        WKWebView does not download files on its own, and the content never has
        to pass through JavaScript: the file is built here from the open
        database. Answers ``{"path": None}`` if the dialog is cancelled and an
        ``error`` in Spanish if the request itself was wrong.
        """
        from sigma import database
        from sigma.db.errors import SigmaError
        from sigma.services import reports

        if self._window is None:
            return {"path": None}
        try:
            first, last = date.fromisoformat(date_from), date.fromisoformat(date_to)
            content = reports.export_csv(
                database.require_current(), first, last, account_id or None, category_id or None
            )
        except (ValueError, SigmaError) as exc:
            return {"path": None, "error": str(exc)}

        return self._save(content, reports.export_filename(first, last), "Archivo CSV (*.csv)")

    def export_claim(self, claim_id: str) -> dict[str, str | None]:
        """Ask where to save a claim as a PDF, and write it there.

        Answers like :meth:`export_movements`.
        """
        from sigma import database
        from sigma.db.errors import SigmaError
        from sigma.services import claim_pdf

        if self._window is None:
            return {"path": None}
        try:
            filename, content = claim_pdf.build_claim_pdf(database.require_current(), claim_id)
        except SigmaError as exc:
            return {"path": None, "error": str(exc)}
        return self._save(content, filename, "Documento PDF (*.pdf)")

    def open_releases(self) -> dict[str, bool]:
        """Open the downloads page in the default browser.

        Takes no URL on purpose: JavaScript inside the window must not be able
        to hand the OS an arbitrary target. Following the link inside the
        window would replace the app with a web page and leave no way back.
        """
        import subprocess
        import webbrowser

        from sigma.updates import RELEASES_PAGE

        if sys.platform == "darwin":
            subprocess.run(["open", RELEASES_PAGE], check=False)
        elif sys.platform == "win32":
            os.startfile(RELEASES_PAGE)  # type: ignore[attr-defined]
        else:
            webbrowser.open(RELEASES_PAGE)
        return {"ok": True}

    def quit(self) -> dict[str, bool]:
        """Close the window, which ends the process.

        Used after staging an update: the script that swaps the bundle is
        already waiting for this process to go away. Closing happens on its own
        thread so the call from JavaScript can return first.
        """
        import threading

        if self._window is not None:
            threading.Timer(0.1, self._window.destroy).start()
        return {"ok": True}

    def reveal(self, path: str) -> dict[str, bool]:
        """Show a file in Finder (macOS) or File Explorer (Windows)."""
        import subprocess

        target = Path(path).expanduser()
        if not target.exists():
            return {"ok": False}
        if sys.platform == "win32":
            subprocess.run(["explorer", "/select,", str(target.resolve())], check=False)
        else:
            subprocess.run(["open", "-R", str(target)], check=False)
        return {"ok": True}

    def set_appearance(self, theme: str) -> dict[str, bool]:
        """Match the native window chrome to the in-app theme."""
        if self._window is None or theme not in ("dark", "light"):
            return {"ok": False}
        from sigma import native

        native.set_appearance(self._window, theme)
        return {"ok": True}

    # -- Internals ----------------------------------------------------------

    def _save(self, content: bytes, filename: str, file_type: str) -> dict[str, str | None]:
        """Ask where to save ``content`` and write it, keeping the file's extension."""
        import webview

        chosen = self._window.create_file_dialog(
            webview.SAVE_DIALOG,
            directory=str(Path.home() / "Downloads"),
            save_filename=filename,
            file_types=(file_type,),
        )
        if not chosen:
            return {"path": None}
        target = Path(chosen[0] if isinstance(chosen, (list, tuple)) else chosen)
        suffix = Path(filename).suffix
        if target.suffix.lower() != suffix:
            target = target.with_name(target.name + suffix)
        target.write_bytes(content)
        return {"path": str(target)}

    def _dialog(self, dialog_type: int, **kwargs: Any) -> str | None:
        if self._window is None:
            return None
        result = self._window.create_file_dialog(
            dialog_type, file_types=(DIALOG_FILTER[0], "Todos los archivos (*.*)"), **kwargs
        )
        if not result:
            return None
        # OPEN_DIALOG returns a sequence, SAVE_DIALOG a single path.
        return str(result[0]) if isinstance(result, (list, tuple)) else str(result)


def _default_folder() -> Path:
    """A synced cloud folder if one exists, otherwise Documents or home."""
    candidates: list[Path] = []
    if sys.platform == "win32":
        onedrive = os.environ.get("ONEDRIVE")
        if onedrive:
            candidates.append(Path(onedrive))
        candidates.extend(
            [
                Path.home() / "OneDrive",
                Path.home() / "Google Drive",
                Path.home() / "Dropbox",
                Path.home() / "Documents",
            ]
        )
    else:
        candidates.extend(
            [
                Path.home() / "Library" / "CloudStorage",
                Path.home() / "Google Drive",
                Path.home() / "Documents",
            ]
        )
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return Path.home()

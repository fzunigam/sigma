"""Categories: a flat, optional label for movements.

A movement never needs a category, and a category never needs to be perfect, so
nothing here blocks the user: names only have to be unique among the ones in
use, and archiving a category keeps its history readable. Movements that
already carry an archived category keep it; the interface simply stops offering
it for new ones.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sigma.db.connection import connect, fold, now, transaction
from sigma.db.errors import NotFound, ValidationError
from sigma.db.schema import new_id, seed_default_categories

KINDS = ("expense", "income", "both")

# Tokens of the interface palette (`--cat-*`). Green and red are left out
# on purpose: they are the sign of an amount.
COLORS = (
    "slate",
    "blue",
    "sky",
    "teal",
    "indigo",
    "violet",
    "fuchsia",
    "pink",
    "orange",
    "yellow",
    "brown",
    "stone",
)

MAX_NAME = 40

_SELECT = """
SELECT c.id, c.name, c.kind, c.color, c.sort_order, c.created_at, c.deleted_at,
       (SELECT COUNT(*) FROM movements m
         WHERE m.category_id = c.id AND m.deleted_at IS NULL) AS usage
FROM categories c
"""


def list_categories(db_path: Path, include_archived: bool = False) -> list[dict[str, Any]]:
    where = "" if include_archived else " WHERE c.deleted_at IS NULL"
    with connect(db_path) as conn:
        rows = conn.execute(f"{_SELECT}{where} ORDER BY c.sort_order, c.name").fetchall()
    return [dict(row) for row in rows]


def get_category(db_path: Path, category_id: str) -> dict[str, Any] | None:
    with connect(db_path) as conn:
        row = conn.execute(f"{_SELECT} WHERE c.id = ?", (category_id,)).fetchone()
    return dict(row) if row else None


def require_category(
    db_path: Path, category_id: str, *, active: bool = True
) -> dict[str, Any]:
    category = get_category(db_path, category_id)
    if category is None:
        raise NotFound("La categoría no existe.")
    if active and category["deleted_at"]:
        raise ValidationError(
            f"La categoría '{category['name']}' está archivada. Elige otra o restáurala."
        )
    return category


def _clean_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise ValidationError("El nombre de la categoría no puede estar vacío.")
    if len(name) > MAX_NAME:
        raise ValidationError(f"El nombre de la categoría admite hasta {MAX_NAME} letras.")
    return name


def _check_kind(kind: str) -> None:
    if kind not in KINDS:
        raise ValidationError("El tipo de categoría debe ser gastos, ingresos o ambos.")


def _check_color(color: str) -> None:
    if color not in COLORS:
        raise ValidationError("Ese color no está disponible para categorías.")


def _check_unique(conn, name: str, exclude_id: str | None = None) -> None:
    rows = conn.execute(
        "SELECT id, name FROM categories WHERE deleted_at IS NULL AND id IS NOT ?",
        (exclude_id,),
    ).fetchall()
    if any(fold(row["name"]) == fold(name) for row in rows):
        raise ValidationError(f"Ya existe una categoría llamada '{name}'.")


def create_category(
    db_path: Path, name: str, kind: str = "expense", color: str = "slate"
) -> dict[str, Any]:
    name = _clean_name(name)
    _check_kind(kind)
    _check_color(color)

    category_id = new_id()
    with transaction(db_path) as conn:
        _check_unique(conn, name)
        order = conn.execute(
            "SELECT COALESCE(MAX(sort_order), -1) + 1 FROM categories"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO categories (id, name, kind, color, sort_order, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (category_id, name, kind, color, order, now()),
        )
    return require_category(db_path, category_id)


def update_category(
    db_path: Path,
    category_id: str,
    name: str | None = None,
    kind: str | None = None,
    color: str | None = None,
) -> dict[str, Any]:
    """Rename, retype or recolour. Every field is optional."""
    require_category(db_path, category_id)
    if name is not None:
        name = _clean_name(name)
    if kind is not None:
        _check_kind(kind)
    if color is not None:
        _check_color(color)

    with transaction(db_path) as conn:
        if name is not None:
            _check_unique(conn, name, exclude_id=category_id)
            conn.execute("UPDATE categories SET name = ? WHERE id = ?", (name, category_id))
        if kind is not None:
            conn.execute("UPDATE categories SET kind = ? WHERE id = ?", (kind, category_id))
        if color is not None:
            conn.execute("UPDATE categories SET color = ? WHERE id = ?", (color, category_id))
    return require_category(db_path, category_id)


def delete_category(db_path: Path, category_id: str) -> None:
    """Archive a category. Movements keep it, so past months still read the same."""
    require_category(db_path, category_id)
    with transaction(db_path) as conn:
        conn.execute("UPDATE categories SET deleted_at = ? WHERE id = ?", (now(), category_id))


def restore_category(db_path: Path, category_id: str) -> dict[str, Any]:
    """Bring an archived category back, unless its name has been taken since."""
    category = require_category(db_path, category_id, active=False)
    with transaction(db_path) as conn:
        _check_unique(conn, category["name"], exclude_id=category_id)
        conn.execute("UPDATE categories SET deleted_at = NULL WHERE id = ?", (category_id,))
    return require_category(db_path, category_id)


def seed_defaults(db_path: Path) -> int:
    """Offer the starting set to a file that has no categories at all.

    Never touches a file that already has any, archived or not, so running it
    twice — or on a database someone has organised — changes nothing.
    """
    with transaction(db_path) as conn:
        if conn.execute("SELECT 1 FROM categories LIMIT 1").fetchone():
            return 0
        return seed_default_categories(conn)

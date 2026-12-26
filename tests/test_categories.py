from __future__ import annotations

from pathlib import Path

import pytest

from sigma.db import categories, movements
from sigma.db.errors import NotFound, ValidationError
from sigma.db.schema import create_database


@pytest.fixture
def empty(tmp_path: Path) -> Path:
    """A database without the starting categories, so tests control what exists."""
    path = tmp_path / "vacia.db"
    create_database(path)
    from sigma.db.connection import transaction

    with transaction(path) as conn:
        conn.execute("DELETE FROM categories")
    return path


def test_create_and_list(empty: Path):
    food = categories.create_category(empty, "  Comida  ", "expense", "blue")
    pay = categories.create_category(empty, "Sueldo", "income", "sky")

    assert food["name"] == "Comida"
    assert [c["name"] for c in categories.list_categories(empty)] == ["Comida", "Sueldo"]
    assert pay["sort_order"] == 1 and pay["usage"] == 0


def test_names_are_unique_ignoring_case_and_accents(empty: Path):
    categories.create_category(empty, "Educación")
    with pytest.raises(ValidationError, match="Ya existe"):
        categories.create_category(empty, "educacion")


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"name": "  "}, "vacío"),
        ({"name": "x" * 41}, "hasta 40"),
        ({"name": "A", "kind": "otro"}, "tipo de categoría"),
        ({"name": "A", "color": "green"}, "color"),
    ],
)
def test_invalid_values_are_explained_in_spanish(empty: Path, kwargs, message):
    with pytest.raises(ValidationError, match=message):
        categories.create_category(empty, **kwargs)


def test_update_changes_only_what_is_given(empty: Path):
    cat = categories.create_category(empty, "Ocio", "expense", "stone")

    renamed = categories.update_category(empty, cat["id"], name="Salidas")
    assert (renamed["name"], renamed["kind"], renamed["color"]) == ("Salidas", "expense", "stone")

    both = categories.update_category(empty, cat["id"], kind="both", color="violet")
    assert (both["name"], both["kind"], both["color"]) == ("Salidas", "both", "violet")


def test_renaming_to_its_own_name_is_fine_but_to_another_is_not(empty: Path):
    a = categories.create_category(empty, "A")
    categories.create_category(empty, "B")

    categories.update_category(empty, a["id"], name="A")
    with pytest.raises(ValidationError, match="Ya existe"):
        categories.update_category(empty, a["id"], name="b")


def test_archiving_keeps_the_category_on_its_movements(db: Path, wallet: dict):
    cat = categories.create_category(db, "Cafés")
    movement = movements.create_movement(
        db, "expense", 1_000, "Café", wallet["id"], category_id=cat["id"]
    )

    categories.delete_category(db, cat["id"])

    kept = movements.get_movement(db, movement["id"])
    assert kept["category_id"] == cat["id"] and kept["category_name"] == "Cafés"
    assert cat["id"] not in [c["id"] for c in categories.list_categories(db)]
    assert cat["id"] in [c["id"] for c in categories.list_categories(db, include_archived=True)]


def test_an_archived_category_cannot_be_assigned_again(db: Path, wallet: dict):
    cat = categories.create_category(db, "Cafés")
    categories.delete_category(db, cat["id"])

    with pytest.raises(ValidationError, match="archivada"):
        movements.create_movement(db, "expense", 1_000, "Café", wallet["id"], category_id=cat["id"])


def test_restore_brings_it_back_unless_the_name_was_taken(empty: Path):
    old = categories.create_category(empty, "Cafés")
    categories.delete_category(empty, old["id"])
    categories.create_category(empty, "Cafés")

    with pytest.raises(ValidationError, match="Ya existe"):
        categories.restore_category(empty, old["id"])


def test_missing_category_is_not_found(empty: Path):
    with pytest.raises(NotFound):
        categories.update_category(empty, "nope", name="X")


def test_usage_counts_live_movements(db: Path, wallet: dict):
    cat = categories.create_category(db, "Cafés")
    first = movements.create_movement(
        db, "expense", 1_000, "A", wallet["id"], category_id=cat["id"]
    )
    movements.create_movement(db, "expense", 1_000, "B", wallet["id"], category_id=cat["id"])
    movements.delete_movement(db, first["id"])

    assert categories.get_category(db, cat["id"])["usage"] == 1


def test_defaults_are_only_offered_to_a_file_without_categories(db: Path, empty: Path):
    assert categories.seed_defaults(db) == 0  # a new file already has them
    assert categories.seed_defaults(empty) > 0
    assert categories.seed_defaults(empty) == 0


def test_defaults_never_use_colours_with_meaning(db: Path):
    used = {c["color"] for c in categories.list_categories(db)}
    assert used <= set(categories.COLORS)
    assert not used & {"green", "red", "amber", "positive", "negative"}


def test_every_palette_tone_is_accepted_and_painted_in_both_themes(empty: Path):
    styles = (Path(__file__).parents[1] / "web/src/styles.css").read_text(encoding="utf-8")
    for color in categories.COLORS:
        assert categories.create_category(empty, color, color=color)["color"] == color
        assert styles.count(f"--cat-{color}:") == 2

"""The database file, the theme and new versions of the app."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from sigma import __version__, database, installer, settings, updates

router = APIRouter()


class PathPayload(BaseModel):
    path: str = Field(..., min_length=1)


class ThemePayload(BaseModel):
    theme: str = Field(..., pattern="^(dark|light)$")


@router.get("/api/database")
def database_status() -> dict[str, Any]:
    payload = database.status()
    payload["version"] = __version__
    return payload


@router.post("/api/database/create")
def database_create(payload: PathPayload) -> dict[str, Any]:
    database.create(Path(payload.path))
    return database_status()


@router.post("/api/database/open")
def database_open(payload: PathPayload) -> dict[str, Any]:
    database.open_existing(Path(payload.path))
    return database_status()


@router.post("/api/database/migrate")
def database_migrate(payload: PathPayload) -> dict[str, Any]:
    result = database.migrate_legacy(Path(payload.path))
    return {**database_status(), "migrated": result["migrated"]}


@router.post("/api/database/restore")
def database_restore(payload: PathPayload) -> dict[str, Any]:
    database.restore_backup(Path(payload.path))
    return database_status()


@router.put("/api/theme")
def update_theme(payload: ThemePayload) -> dict[str, Any]:
    settings.set_theme(payload.theme)
    return {"theme": payload.theme}


# --- New versions ----------------------------------------------------------
# Kept out of /api/database so the startup status call never waits on the
# network: the interface asks for this one on its own, once, and ignores it if
# it fails.


@router.get("/api/update")
def update_check() -> dict[str, Any]:
    return updates.check()


@router.post("/api/update/install")
def update_install() -> dict[str, Any]:
    """Leave the new version staged and ready. The window closes right after."""
    return installer.install()

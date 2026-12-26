"""Local HTTP API consumed by the interface running in the app window.

The server only ever listens on the loopback interface and talks to one
database at a time — the file the user selected. Every handler resolves that
path through :func:`sigma.database.require_current`, so switching databases
takes effect immediately with no restart.

The routes live in :mod:`sigma.routers`, one module per topic; this module
assembles them, turns every :class:`SigmaError` into a readable answer and
serves the compiled interface.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from sigma import __version__
from sigma.db.errors import DatabaseFileError, NotFound, SigmaError, ValidationError
from sigma.routers import (
    accounts,
    categories,
    claims,
    database,
    debts,
    imports,
    matching,
    movements,
    preferences,
    reconciliations,
    recurring,
    reports,
    rules,
    summary,
)

STATIC_DIR = Path(__file__).parent / "web" / "static"

app = FastAPI(title="Sigma", version=__version__, docs_url=None, redoc_url=None)

STATUS_BY_ERROR = {NotFound: 404, ValidationError: 400, DatabaseFileError: 400}


@app.exception_handler(SigmaError)
async def handle_sigma_error(request: Request, exc: SigmaError) -> JSONResponse:
    status = next(
        (code for kind, code in STATUS_BY_ERROR.items() if isinstance(exc, kind)), 400
    )
    return JSONResponse({"detail": str(exc)}, status_code=status)


for module in (
    database,
    summary,
    accounts,
    categories,
    movements,
    reconciliations,
    claims,
    debts,
    reports,
    preferences,
    rules,
    imports,
    matching,
    recurring,
):
    app.include_router(module.router)


# --- Static interface ------------------------------------------------------
# Mounted last so it never shadows an /api route.


@app.get("/", include_in_schema=False, response_model=None)
def index() -> FileResponse | JSONResponse:
    entry = STATIC_DIR / "index.html"
    if entry.exists():
        return FileResponse(entry)
    return JSONResponse(
        {"detail": "La interfaz no está compilada. Ejecuta 'make web' o 'npm run build'."},
        status_code=503,
    )


if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")

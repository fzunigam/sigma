"""Pieces shared by every router."""

from __future__ import annotations

from typing import Any

from fastapi.responses import Response

# FastAPI needs all three hints together to emit a genuinely bodiless 204.
NO_CONTENT: dict[str, Any] = {
    "status_code": 204,
    "response_class": Response,
    "response_model": None,
}

DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"

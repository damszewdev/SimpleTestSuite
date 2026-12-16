"""Small helpers shared by /api/v1 route modules."""

from __future__ import annotations

from fastapi.responses import JSONResponse


def _fail(message: str, status: int = 400):
    return JSONResponse({"error": message}, status_code=status)

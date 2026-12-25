"""One shared API key for the HTTP API. This is not user accounts."""

import secrets
from typing import Annotated

from fastapi import HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

from app.config import settings

PUBLIC_PATHS = {"/health"}

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(request: Request, key: Annotated[str | None, Security(api_key_header)]) -> None:
    """Deny by default: every route needs the key unless its path is in PUBLIC_PATHS."""
    if request.url.path in PUBLIC_PATHS:
        return
    expected = settings.api_key.get_secret_value() if settings.api_key else ""
    if not expected:
        # A missing setting must never leave the API open
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "API_KEY is not set.")
    # Compare bytes in constant time (compare_digest rejects non-ASCII strings)
    if not secrets.compare_digest((key or "").encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or wrong API key.")

"""One shared API key for the HTTP API. This is not user accounts."""

import secrets

from fastapi import status
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import settings

PUBLIC_PATHS = {"/health"}


class RequireApiKey:
    """Check the key before anything reads the request body.

    This is middleware, not a FastAPI dependency: dependencies run only after
    an uploaded file has already been received. Deny by default: every path
    needs the key unless it is in PUBLIC_PATHS.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan" or (
            scope["type"] == "http" and scope["path"] in PUBLIC_PATHS
        ):
            await self.app(scope, receive, send)
            return

        if scope["type"] != "http":  # no websocket routes: refuse them all
            await send({"type": "websocket.close", "code": 1008})
            return

        expected = settings.api_key.get_secret_value() if settings.api_key else ""
        if not expected:
            # A missing setting must never leave the API open
            code, detail = status.HTTP_503_SERVICE_UNAVAILABLE, "API_KEY is not set."
        else:
            # Header values arrive as latin-1. Compare bytes in constant time.
            key = Headers(scope=scope).get("x-api-key", "")
            if secrets.compare_digest(key.encode("latin-1"), expected.encode()):
                await self.app(scope, receive, send)
                return
            code, detail = status.HTTP_401_UNAUTHORIZED, "Missing or wrong API key."

        await JSONResponse({"detail": detail}, status_code=code)(scope, receive, send)

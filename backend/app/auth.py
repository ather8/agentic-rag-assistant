"""One shared API key for the HTTP API. This is not user accounts."""

import math
import secrets
import time

from fastapi import status
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import settings

PUBLIC_PATHS = {"/health"}
MAX_FAILURES = 10
WINDOW_SECONDS = 5 * 60
LOCKOUT_SECONDS = 5 * 60


class FailureLimiter:
    """Lock an address out after too many wrong keys. In memory: a restart clears it."""

    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.failures: dict[str, list[float]] = {}
        self.locked: dict[str, float] = {}

    def retry_after(self, address: str) -> int:
        """Seconds left on the lockout, or 0 if the address is not locked."""
        left = self.locked.get(address, 0) - self.clock()
        if left <= 0:
            self.locked.pop(address, None)
            return 0
        return math.ceil(left)

    def record_failure(self, address: str) -> None:
        now = self.clock()
        # Forget old entries so memory does not grow with every address ever seen
        self.failures = {
            a: times for a, times in self.failures.items() if now - times[-1] < WINDOW_SECONDS
        }
        recent = [t for t in self.failures.get(address, []) if now - t < WINDOW_SECONDS]
        recent.append(now)
        if len(recent) >= MAX_FAILURES:
            self.locked[address] = now + LOCKOUT_SECONDS
            self.failures.pop(address, None)
        else:
            self.failures[address] = recent


class RequireApiKey:
    """Check the key before anything reads the request body.

    This is middleware, not a FastAPI dependency: dependencies run only after
    an uploaded file has already been received. Deny by default: every path
    needs the key unless it is in PUBLIC_PATHS.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.limiter = FailureLimiter()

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
            client = scope.get("client")
            address = client[0] if client else "unknown"
            wait = self.limiter.retry_after(address)
            if wait:  # even the right key waits, or guessing could simply carry on
                response = JSONResponse(
                    {"detail": "Too many wrong API keys. Try again later."},
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    headers={"Retry-After": str(wait)},
                )
                await response(scope, receive, send)
                return
            # Header values arrive as latin-1. Compare bytes in constant time.
            key = Headers(scope=scope).get("x-api-key", "")
            if secrets.compare_digest(key.encode("latin-1"), expected.encode()):
                await self.app(scope, receive, send)
                return
            if key:  # a request without a key is not a guess
                self.limiter.record_failure(address)
            code, detail = status.HTTP_401_UNAUTHORIZED, "Missing or wrong API key."

        await JSONResponse({"detail": detail}, status_code=code)(scope, receive, send)

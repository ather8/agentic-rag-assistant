"""Stop receiving a request body once it is larger than any valid upload."""

from fastapi import HTTPException
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings

# Room for the multipart wrapping. The exact file size is still checked by the upload route.
MULTIPART_ALLOWANCE = 64 * 1024
TOO_LARGE = "Request body is too large."


class LimitBodySize:
    """Middleware, because the route runs only after the whole upload has been received."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = settings.max_upload_bytes + MULTIPART_ALLOWANCE
        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdecimal() and int(declared) > limit:
            await JSONResponse({"detail": TOO_LARGE}, status_code=413)(scope, receive, send)
            return

        received = 0

        async def limited_receive() -> Message:
            # Chunked requests declare no length, so count what actually arrives
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, limited_receive, send)

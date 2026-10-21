"""Bound request bytes before JSON parsing or multipart temporary-file spooling."""
from starlette.responses import JSONResponse


class RequestBoundsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)
        # The report allowance includes the existing 5 MiB image plus multipart
        # framing. Other mutation/chat JSON has only small, bounded text fields.
        limit = 6 * 1024 * 1024 if scope["path"].rstrip("/") == "/reports" else 64 * 1024

        async def reject():
            await JSONResponse({"detail": "Request body is too large."}, status_code=413)(scope, receive, send)

        for name, value in scope.get("headers", []):
            if name.lower() == b"content-length":
                try:
                    if int(value) > limit:
                        return await reject()
                except ValueError:
                    pass  # Actual bytes, not the claimed length, remain authoritative.
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > limit:
                return await reject()
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        delivered = False

        async def bounded_receive():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, bounded_receive, send)

"""HTTP boundary controls. Deploy behind TLS and an identity-aware proxy."""
import hmac
import logging
import os
import time
import uuid

from starlette.responses import JSONResponse

log = logging.getLogger("workbench.http")

class BoundaryMiddleware:
    def __init__(self, app):
        self.app = app
        self.key = os.environ.get("WORKBENCH_API_KEY", "")
        if os.environ.get("WORKBENCH_ENV") == "production" and len(self.key) < 32:
            raise RuntimeError("Production requires WORKBENCH_API_KEY of at least 32 characters")
        self.max_bytes = int(os.environ.get("WORKBENCH_MAX_BODY_BYTES", "8388608"))
        if self.max_bytes < 1:
            raise ValueError("WORKBENCH_MAX_BODY_BYTES must be positive")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid.uuid4().hex
        headers = dict(scope["headers"])
        path = scope["path"]
        if path.startswith("/api/") and self.key:
            supplied = headers.get(b"x-api-key", b"")
            if not hmac.compare_digest(supplied, self.key.encode()):
                return await JSONResponse({"detail":"Unauthorized"}, status_code=401)(scope, receive, send)
        if scope["method"] in {"POST", "PUT", "PATCH"}:
            length = headers.get(b"content-length")
            if length:
                try:
                    size = int(length)
                except ValueError:
                    return await JSONResponse({"detail":"Invalid content length"}, status_code=400)(scope, receive, send)
                if size < 0 or size > self.max_bytes:
                    return await JSONResponse({"detail":"Request too large"}, status_code=413)(scope, receive, send)
            chunks, size = [], 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > self.max_bytes:
                    return await JSONResponse({"detail":"Request too large"}, status_code=413)(scope, receive, send)
                chunks.append(chunk)
                if not message.get("more_body", False):
                    break
            body = b"".join(chunks)
            sent = False
            original_receive = receive
            async def replay():
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type":"http.request", "body":body, "more_body":False}
                return await original_receive()
            receive = replay
        start = time.monotonic()
        status = 500
        async def traced(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", []).extend([
                    (b"x-request-id", request_id.encode()),
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer")])
            await send(message)
        try:
            await self.app(scope, receive, traced)
        finally:
            log.info("request_id=%s method=%s status=%d duration_ms=%.1f",
                     request_id, scope["method"], status, (time.monotonic()-start)*1000)

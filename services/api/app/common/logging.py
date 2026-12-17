"""Structured logging without personal data (NFR08, CLAUDE.md rule 9).

Only request ID, method, route template, status and duration are logged. Never bodies, query strings,
headers, tokens or health data.
"""

import json
import logging
import sys
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request, Response

ALLOWED_FIELDS = ("request_id", "method", "route", "status", "duration_ms", "event", "job_id", "job_kind")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {"level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        for key in ALLOWED_FIELDS:
            if hasattr(record, key):
                out[key] = getattr(record, key)
        return json.dumps(out)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    # uvicorn's access log prints full paths with query strings; ours replaces it.
    logging.getLogger("uvicorn.access").disabled = True
    # HTTP client libraries log full URLs (which can carry identifiers) at INFO.
    for noisy in ("httpx", "httpcore", "botocore", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


log = logging.getLogger("humantwin.request")


def install_request_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if 8 <= len(incoming) <= 64 and incoming.replace("-", "").isalnum() else uuid.uuid4().hex
        request.state.request_id = rid
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            route = request.scope.get("route")
            log.info(
                "request",
                extra={
                    "request_id": rid,
                    "method": request.method,
                    "route": getattr(route, "path", "unmatched"),
                    "status": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )

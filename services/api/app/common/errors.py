"""One error format for the whole API: {"code", "message", "field"?, "request_id"}."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException


class ErrorBody(BaseModel):
    code: str
    message: str
    field: str | None = None
    request_id: str | None = None


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.field = field


def _body(request: Request, code: str, message: str, field: str | None = None) -> dict[str, Any]:
    rid = getattr(request.state, "request_id", None)
    return ErrorBody(code=code, message=message, field=field, request_id=rid).model_dump(exclude_none=True)


def _friendly(error: dict[str, Any], loc: list[str]) -> str:
    """Plain wording for the few validator messages people see often; otherwise Pydantic's own message."""
    field = loc[-1] if loc else ""
    kind = str(error.get("type", ""))
    if field == "email":
        return "Enter a valid email address."
    if field == "password" and kind == "string_too_short":
        return "Use at least 10 characters for the password."
    msg = str(error.get("msg", "Invalid input"))
    return msg.removeprefix("Value error, ")


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=_body(request, exc.code, exc.message, exc.field))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 401: "unauthorized", 403: "forbidden", 405: "method_not_allowed"}.get(
            exc.status_code, "http_error"
        )
        return JSONResponse(status_code=exc.status_code, content=_body(request, code, str(exc.detail)))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        loc = [str(x) for x in first.get("loc", []) if x not in ("body", "query", "path", "header")]
        # The message names the field and the problem, never echoes the submitted value (it may be health data).
        return JSONResponse(
            status_code=422,
            content=_body(request, "validation_error", _friendly(first, loc), ".".join(loc) or None),
        )

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=500, content=_body(request, "internal_error", "Something went wrong."))

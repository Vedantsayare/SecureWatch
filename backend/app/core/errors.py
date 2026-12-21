"""Application errors and their HTTP rendering."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException

from app.core.ratelimit import client_ip

log = logging.getLogger("securewatch.api")


class AppError(Exception):
    """An expected failure with a stable machine-readable code."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found(what: str) -> AppError:
    return AppError(404, "not_found", f"{what} not found.")


def forbidden() -> AppError:
    return AppError(403, "forbidden", "Your role does not allow this.")


def _body(request: Request, code: str, message: str, **extra: Any) -> dict[str, Any]:
    request_id = getattr(request.state, "request_id", None)
    return {"error": {"code": code, "message": message, "request_id": request_id, **extra}}


HTTP_CODES = {404: "not_found", 405: "method_not_allowed", 401: "unauthenticated"}


async def _watch(request: Request, status: int, code: str) -> None:
    # Imported here: the service layer depends on this module.
    from app.services import selfwatch

    await selfwatch.refused(
        client_ip(request),
        request.method,
        request.url.path,
        status,
        code,
        request.headers.get("user-agent", ""),
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        await _watch(request, exc.status, exc.code)
        return JSONResponse(_body(request, exc.code, exc.message), exc.status)

    @app.exception_handler(HTTPException)
    async def _http_error(request: Request, exc: HTTPException) -> JSONResponse:
        code = HTTP_CODES.get(exc.status_code, "error")
        await _watch(request, exc.status_code, code)
        return JSONResponse(_body(request, code, str(exc.detail)), exc.status_code, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Locations and messages only: echoing the input back could leak a password.
        fields = [
            {"field": ".".join(str(p) for p in e["loc"][1:]), "message": _clean(e["msg"])}
            for e in exc.errors()[:20]
        ]
        return JSONResponse(
            _body(request, "validation_error", "Some values are not valid.", fields=fields), 422
        )

    @app.exception_handler(RateLimitExceeded)
    async def _limited(request: Request, _: RateLimitExceeded) -> JSONResponse:
        await _watch(request, 429, "rate_limited")
        body = _body(request, "rate_limited", "Too many requests. Try again in a minute.")
        return JSONResponse(body, 429, {"Retry-After": "60"})

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.error("unhandled error", exc_info=exc, extra={"path": request.url.path})
        return JSONResponse(_body(request, "internal", "Something went wrong on our side."), 500)


def _clean(message: str) -> str:
    return message.removeprefix("Value error, ")

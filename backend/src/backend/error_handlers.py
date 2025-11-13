"""
Centralized error handling for FastAPI.

Sanitizes all error responses to avoid leaking technical details to clients
and provides a stable error code plus a unique error_id for developer triage.

Usage:
    from .error_handlers import install_exception_handlers
    install_exception_handlers(app)
"""

from __future__ import annotations

import logging
import traceback
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


_STATUS_TO_CODE = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    409: "CONFLICT",
    422: "UNPROCESSABLE_ENTITY",
    429: "TOO_MANY_REQUESTS",
    500: "INTERNAL_SERVER_ERROR",
}

_STATUS_TO_MESSAGE = {
    400: "The request is invalid.",
    401: "Authentication required.",
    403: "You don't have permission to access this resource.",
    404: "We couldn't find what you're looking for.",
    409: "This request conflicts with the current state.",
    422: "The request body is invalid.",
    429: "Too many requests. Please try again later.",
    500: "Something went wrong on our end.",
}


def _build_error_body(status_code: int, *, error_id: str | None = None) -> dict[str, Any]:
    code = _STATUS_TO_CODE.get(status_code, "UNKNOWN_ERROR")
    message = _STATUS_TO_MESSAGE.get(status_code, "Something went wrong.")
    return {
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "error_id": error_id or str(uuid.uuid4()),
            "timestamp": datetime.now(UTC).isoformat(),
        },
    }


async def _http_exception_handler(request: Request, exc: HTTPException):
    # Always sanitize outgoing detail; log the original for developers.
    error_id = str(uuid.uuid4())
    logger.warning(
        "HTTPException (%s) error_id=%s path=%s detail=%r",
        exc.status_code,
        error_id,
        request.url.path,
        exc.detail,
    )
    body = _build_error_body(exc.status_code, error_id=error_id)
    return JSONResponse(status_code=exc.status_code, content=body, headers={"X-Error-ID": error_id})


async def _validation_exception_handler(request: Request, exc: RequestValidationError):
    error_id = str(uuid.uuid4())
    logger.info(
        "RequestValidationError error_id=%s path=%s errors=%r",
        error_id,
        request.url.path,
        exc.errors(),
    )
    body = _build_error_body(422, error_id=error_id)
    # Include validation details for debugging (field errors are not sensitive)
    # Convert errors to JSON-serializable format
    errors = []
    for error in exc.errors():
        error_dict = dict(error)
        # Convert non-serializable objects to strings
        if "ctx" in error_dict and isinstance(error_dict["ctx"], dict):
            error_dict["ctx"] = {k: str(v) for k, v in error_dict["ctx"].items()}
        errors.append(error_dict)
    body["error"]["details"] = errors
    return JSONResponse(status_code=422, content=body, headers={"X-Error-ID": error_id})


async def _unhandled_exception_handler(request: Request, exc: Exception):
    error_id = str(uuid.uuid4())
    logger.error(
        "Unhandled exception error_id=%s path=%s\n%s",
        error_id,
        request.url.path,
        "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
    )
    body = _build_error_body(500, error_id=error_id)
    return JSONResponse(status_code=500, content=body, headers={"X-Error-ID": error_id})


def install_exception_handlers(app):
    app.add_exception_handler(HTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)
    app.add_exception_handler(Exception, _unhandled_exception_handler)

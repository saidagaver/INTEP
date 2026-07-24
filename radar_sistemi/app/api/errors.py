"""
app/api/errors.py — structured, consistent error responses.

Phase 1 audit finding: `app/exceptions/*.py` was ALREADY fully READY to
be converted to HTTP via `to_dict()`/`default_http_status` (see the
module-level docstring in `exceptions/base.py` — "allows the api_gateway
layer to, in the future, convert each exception type to the appropriate
HTTP status code"), BUT no caller was USING it (there was no HTTP
layer). This file automatically converts EVERY `AppException` subclass
into the SAME structured JSON response — with NO NEED for each endpoint
to write ITS OWN try/except.

Response format (SAME envelope for all errors):
    {"error": {"error_code": "...", "message": "...", "details": {...}},
     "request_id": "req_..."}
"""
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ..core.context import current_context
from ..core.logger import get_logger
from ..exceptions import AppException

logger = get_logger("api.errors")


def _error_response(status_code: int, error_code: str, message: str, details: dict) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {"error_code": error_code, "message": message, "details": details},
            "request_id": current_context().request_id,
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppException)
    async def handle_app_exception(request: Request, exc: AppException) -> JSONResponse:
        return _error_response(exc.default_http_status, exc.error_code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error_response(422, "REQUEST_VALIDATION_ERROR", "Giriş validasiyası uğursuz oldu",
                                {"errors": jsonable_encoder(exc.errors())})

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
        # Non-structured (unexpected) errors must NEVER leak the raw
        # `str(exc)`/stack-trace to the caller — it is ONLY fully logged
        # on the server, and a generic 500 is returned to the caller.
        logger.exception(f"İşlənməmiş istisna: {exc}")
        return _error_response(500, "INTERNAL_ERROR", "Daxili server xətası", {})

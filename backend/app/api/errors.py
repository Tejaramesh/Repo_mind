"""API error envelope: every error is {"error": code, "message": text}. No traceback is returned."""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str = "",
        headers: dict[str, str] | None = None,
        extra: dict | None = None,
    ):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message or code.replace("_", " ")
        self.headers = headers or {}
        self.extra = extra or {}


async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
    content = {"error": exc.code, "message": exc.message, **exc.extra}
    return JSONResponse(status_code=exc.status, content=content, headers=exc.headers)


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Field details are not echoed back, so request text never appears in the response.
    return JSONResponse(
        status_code=400,
        content={
            "error": "invalid_request",
            "message": "The request is missing a required field or has an invalid value.",
        },
    )


async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    # Never include the exception message or a traceback (FR-013).
    return JSONResponse(
        status_code=500,
        content={"error": "internal_error", "message": "Something went wrong."},
    )

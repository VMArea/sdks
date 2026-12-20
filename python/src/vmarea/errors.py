"""Typed errors for the VMArea API, mapped from the error catalogue."""
from __future__ import annotations

from typing import Any, Optional


class VMAreaError(Exception):
    def __init__(self, status: int, body: Any, headers: Optional[Any] = None) -> None:
        err = body.get("error", {}) if isinstance(body, dict) else {}
        super().__init__(err.get("message") or f"Request failed with status {status}")
        self.status = status
        self.code: str = err.get("code") or "unknown_error"
        self.details: dict[str, Any] = err.get("details") or {}
        self.request_id: Optional[str] = err.get("requestId") or (headers.get("x-request-id") if headers else None)
        ra = headers.get("retry-after") if headers else None
        detail = self.details.get("retryAfterSeconds")
        self.retry_after_seconds: Optional[float] = float(ra) if ra and ra.replace(".", "", 1).isdigit() else detail


class ValidationError(VMAreaError): ...
class AuthenticationError(VMAreaError): ...
class PaymentRequiredError(VMAreaError): ...
class PermissionError(VMAreaError): ...  # noqa: A001
class NotFoundError(VMAreaError): ...
class ConflictError(VMAreaError): ...
class RateLimitError(VMAreaError): ...
class ServerError(VMAreaError): ...


def error_from_response(status: int, body: Any, headers: Optional[Any] = None) -> VMAreaError:
    if status in (400, 413, 422):
        cls: type[VMAreaError] = ValidationError
    elif status >= 500:
        cls = ServerError
    else:
        cls = {401: AuthenticationError, 402: PaymentRequiredError, 403: PermissionError, 404: NotFoundError,
               409: ConflictError, 429: RateLimitError}.get(status, VMAreaError)
    return cls(status, body, headers)

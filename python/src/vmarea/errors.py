"""Typed errors for the VMArea API, mapped from the error catalogue. No error carries request headers or the API key."""
from __future__ import annotations

import time
from email.utils import parsedate_to_datetime
from typing import Any, Mapping, Optional


class VMAreaError(Exception):
    """Base class for every error this SDK raises."""


class ConfigurationError(VMAreaError):
    """Invalid client configuration, such as a missing API key. Raised before any request is sent."""


class APIConnectionError(VMAreaError):
    """The request never produced an HTTP response (DNS, TLS, reset). Whether the server acted on it is unknown."""


class APITimeoutError(APIConnectionError):
    """The timeout elapsed. Whether the server acted on it is unknown."""


def parse_retry_after(value: Optional[str]) -> Optional[float]:
    """Seconds from a Retry-After header, which is either a number of seconds or an HTTP date."""
    if not value:
        return None
    try:
        n = float(value)
    except ValueError:
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError):
            return None
    return n if n >= 0 else None


class APIError(VMAreaError):
    """The API answered with an error status. `code` is the stable machine-readable code; unknown codes are kept as is."""

    def __init__(self, status: int, body: Any, headers: Optional[Mapping[str, str]] = None) -> None:
        err = body.get("error") if isinstance(body, dict) else None
        err = err if isinstance(err, dict) else {}
        message = err.get("message")
        super().__init__(message if isinstance(message, str) and message else f"Request failed with status {status}")
        self.status = status
        code = err.get("code")
        self.code: str = code if isinstance(code, str) and code else "unknown_error"
        details = err.get("details")
        self.details: dict[str, Any] = details if isinstance(details, dict) else {}
        rid = err.get("requestId")
        self.request_id: Optional[str] = rid if isinstance(rid, str) else (headers.get("x-request-id") if headers else None)
        from_header = parse_retry_after(headers.get("retry-after") if headers else None)
        from_details = self.details.get("retryAfterSeconds")
        self.retry_after_seconds: Optional[float] = from_header if from_header is not None else (
            float(from_details) if isinstance(from_details, (int, float)) and not isinstance(from_details, bool) else None
        )

    @property
    def reason(self) -> Optional[str]:
        """`details["reason"]`, when the API says why: for example which limit a 429 `rate_limited` hit."""
        r = self.details.get("reason")
        return r if isinstance(r, str) else None

    def __repr__(self) -> str:
        return f"{type(self).__name__}(status={self.status}, code={self.code!r}, request_id={self.request_id!r})"


class ValidationError(APIError): ...


class ConsentRequiredError(ValidationError):
    """422 `consent_required`: nothing was charged or created. With `reason` `start_now`, ask the person to agree that the service starts
    now and that they pay for the days used if they cancel within 14 days, then pass `start_now={"wordingVersion": err.wording_version}`.
    Other reasons name another consent."""

    @property
    def wording_version(self) -> Optional[str]:
        """The version to send with `start_now`; set when `reason` is `start_now`."""
        v = self.details.get("wordingVersion")
        return v if isinstance(v, str) else None


class AuthenticationError(APIError): ...
class PaymentRequiredError(APIError): ...
class PermissionDeniedError(APIError): ...
class NotFoundError(APIError): ...
class ConflictError(APIError): ...
class RateLimitError(APIError): ...
class ServerError(APIError): ...


def error_from_response(status: int, body: Any, headers: Optional[Mapping[str, str]] = None) -> APIError:
    """Most specific error class for a response; unknown codes fall back to the HTTP status."""
    err = body.get("error") if isinstance(body, dict) else None
    if status == 422 and isinstance(err, dict) and err.get("code") == "consent_required":
        cls: type[APIError] = ConsentRequiredError
    elif status in (400, 413, 422):
        cls = ValidationError
    elif status >= 500:
        cls = ServerError
    else:
        cls = {401: AuthenticationError, 402: PaymentRequiredError, 403: PermissionDeniedError, 404: NotFoundError,
               409: ConflictError, 429: RateLimitError}.get(status, APIError)
    return cls(status, body, headers)

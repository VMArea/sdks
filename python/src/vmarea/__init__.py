"""vmarea: Python client for the VMArea API."""
from ._core import new_idempotency_key
from .client import AsyncVMArea, VMArea
from .errors import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PaymentRequiredError,
    PermissionError,
    RateLimitError,
    ServerError,
    ValidationError,
    VMAreaError,
)

__all__ = [
    "VMArea", "AsyncVMArea", "new_idempotency_key", "VMAreaError", "ValidationError", "AuthenticationError",
    "PaymentRequiredError", "PermissionError", "NotFoundError", "ConflictError", "RateLimitError", "ServerError",
]

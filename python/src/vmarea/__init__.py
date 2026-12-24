"""vmarea: Python client for the VMArea API (sandboxes, Cloud VMs, CI and billing), sync and async."""
from ._core import DEFAULT_BASE_URL, VERSION, new_idempotency_key
from .async_client import AsyncVMArea
from .client import VMArea
from .errors import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    ConfigurationError,
    ConflictError,
    ConsentRequiredError,
    NotFoundError,
    PaymentRequiredError,
    PermissionDeniedError,
    RateLimitError,
    ServerError,
    ValidationError,
    VMAreaError,
)
from .params import StartNow

__version__ = VERSION
__all__ = [
    "VMArea", "AsyncVMArea", "new_idempotency_key", "DEFAULT_BASE_URL", "__version__",
    "VMAreaError", "ConfigurationError", "APIConnectionError", "APITimeoutError", "APIError", "ValidationError", "AuthenticationError",
    "PaymentRequiredError", "PermissionDeniedError", "NotFoundError", "ConflictError", "ConsentRequiredError", "StartNow", "RateLimitError", "ServerError",
]

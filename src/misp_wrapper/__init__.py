"""Python client and CLI for the MISP 3.0 Automation API."""

__version__ = "0.1.0"

from .client import MISPClient  # noqa: E402
from .exceptions import (  # noqa: E402
    MISPAPIError,
    MISPAuthError,
    MISPConfigError,
    MISPError,
    MISPForbiddenError,
    MISPNotFoundError,
    MISPOperationError,
)
from .operations import load_catalog  # noqa: E402

__all__ = [
    "MISPAPIError",
    "MISPAuthError",
    "MISPClient",
    "MISPConfigError",
    "MISPError",
    "MISPForbiddenError",
    "MISPNotFoundError",
    "MISPOperationError",
    "__version__",
    "load_catalog",
]

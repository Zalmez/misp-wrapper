class MISPError(Exception):
    """Base class for all misp-wrapper errors."""


class MISPConfigError(MISPError):
    """Missing or invalid client configuration."""


class MISPOperationError(MISPError):
    """Unknown operation or invalid arguments for an operation."""


class MISPAPIError(MISPError):
    """MISP answered with a non-success HTTP status."""

    def __init__(self, status_code: int, message: str, body: object = None):
        super().__init__(f"HTTP {status_code}: {message}")
        self.status_code = status_code
        self.message = message
        self.body = body


class MISPAuthError(MISPAPIError):
    """The API key was rejected (HTTP 401, or MISP's 403 "Authentication failed")."""


class MISPForbiddenError(MISPAPIError):
    """MISP refused the action (HTTP 403): missing permission or a rejected write."""


class MISPNotFoundError(MISPAPIError):
    """The requested resource does not exist (HTTP 404)."""

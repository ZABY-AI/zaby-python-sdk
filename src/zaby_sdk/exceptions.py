"""Errors returned by the Zaby API and client transport."""


class ZabyError(Exception):
    """Base class for SDK errors."""


class ConfigurationError(ZabyError):
    """Required or invalid client configuration."""


class APIError(ZabyError):
    """An unsuccessful API response."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        code: str | None = None,
        request_id: str | None = None,
        request_key: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.request_id = request_id
        self.request_key = request_key
        self.retry_after = retry_after


class AuthenticationError(APIError):
    """The API key is invalid or unavailable."""


class PermissionDeniedError(APIError):
    """The operation is outside the caller's grants."""


class NotFoundError(APIError):
    """The resource is absent or unavailable to the caller."""


class ConflictError(APIError):
    """A revision, request key or resource state conflicts."""


class RateLimitError(APIError):
    """The service rate limited the caller."""


class ServiceUnavailableError(APIError):
    """The service or configured worker is temporarily unavailable."""


class TransportError(ZabyError):
    """The HTTP connection failed."""

    def __init__(self, request_key: str | None = None) -> None:
        super().__init__("Zaby API connection failed")
        self.request_key = request_key


class InvalidResponseError(ZabyError):
    """The API response did not match the public contract."""

    def __init__(self, message: str, *, request_key: str | None = None) -> None:
        super().__init__(message)
        self.request_key = request_key


class AgentValidationError(ZabyError):
    """The agent draft failed validation."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("Agent validation failed: " + "; ".join(errors))
        self.errors = errors


class RunStateError(ZabyError):
    """The run did not complete successfully."""

    def __init__(self, status: str) -> None:
        super().__init__(f"Run is {status}")
        self.status = status


class RunTimeoutError(ZabyError):
    """The caller's observation deadline elapsed."""

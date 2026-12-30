"""Shared HTTP contract handling with native synchronous and asynchronous I/O."""

import asyncio
import math
import time
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .exceptions import (
    APIError,
    AuthenticationError,
    ConflictError,
    InvalidResponseError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    ServiceUnavailableError,
    TransportError,
)

T = TypeVar("T", bound=BaseModel)
_RETRYABLE = {429, 502, 503, 504}
_ERRORS = {
    401: AuthenticationError,
    403: PermissionDeniedError,
    404: NotFoundError,
    409: ConflictError,
    429: RateLimitError,
    502: ServiceUnavailableError,
    503: ServiceUnavailableError,
    504: ServiceUnavailableError,
}


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    params: dict[str, Any] = field(default_factory=dict)
    body: dict[str, Any] | None = field(default=None, repr=False)
    headers: dict[str, str] = field(default_factory=dict)
    request_key: str | None = None
    deadline: float | None = None
    content: bytes | None = None
    credential_header: str = "Authorization"

    @property
    def replayable(self) -> bool:
        return self.method == "GET" or self.request_key is not None


class EmptyResponse(BaseModel):
    pass


def retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    if value:
        try:
            seconds = float(value)
            return max(0.0, seconds) if math.isfinite(seconds) else None
        except ValueError:
            try:
                return max(
                    0.0,
                    (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds(),
                )
            except (TypeError, ValueError, OverflowError):
                pass
    return None


def parse_model(model: type[T], payload: Any, *, request_key: str | None = None) -> T:
    try:
        return model.model_validate(payload)
    except ValidationError:
        raise InvalidResponseError(
            f"Unexpected Zaby API response for {model.__name__}",
            request_key=request_key,
        ) from None


def error_from_payload(
    status: int,
    payload: Any,
    *,
    secret: str,
    redactions: tuple[str, ...] = (),
    request_key: str | None = None,
    request_id: str | None = None,
    delay: float | None = None,
) -> APIError:
    root = payload if isinstance(payload, dict) else {}
    error = root.get("error")
    detail = error if isinstance(error, dict) else root
    message = detail.get("message") or detail.get("detail") or detail.get("title")
    code = detail.get("code")
    reqid = root.get("request_id") or request_id

    def safe(value: Any) -> str | None:
        if not isinstance(value, str):
            return None
        for token in (secret, *redactions):
            value = value.replace(token, "[redacted]")
        return value

    return _ERRORS.get(status, APIError)(
        safe(message) or f"Zaby API request failed ({status})",
        status_code=status,
        code=safe(code),
        request_id=safe(reqid),
        request_key=request_key,
        retry_after=delay,
    )


class _Transport:
    def __init__(self, base_url: str, api_key: str, max_retries: int, timeout: float):
        self.base_url = base_url
        self._api_key = api_key
        self.max_retries = max_retries
        self.timeout = timeout

    def options(self, request: Request) -> dict[str, Any]:
        remaining = self.remaining(request)
        if remaining <= 0:
            raise TransportError(request.request_key)
        options: dict[str, Any] = {
            "params": {k: v for k, v in request.params.items() if v is not None},
            "headers": {
                **request.headers,
                request.credential_header: (
                    f"Bearer {self._api_key}"
                    if request.credential_header == "Authorization"
                    else self._api_key
                ),
                "Accept": request.headers.get("Accept", "application/json"),
            },
            "follow_redirects": False,
            "auth": None,
            "timeout": min(self.timeout, remaining),
        }
        if request.body is not None:
            options["json"] = request.body
        if request.content is not None:
            options["content"] = request.content
        return options

    def error(self, response: httpx.Response, request: Request) -> APIError:
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        return error_from_payload(
            response.status_code,
            payload,
            secret=self._api_key,
            redactions=tuple(
                entry["bearer_token"]
                for entry in (request.body or {}).get("mcp_credentials", {}).values()
            )
            if request.path == "/zaby-api/v1/chat/completions"
            else (),
            request_key=request.request_key,
            request_id=response.headers.get("x-request-id"),
            delay=retry_after(response),
        )

    def parse(self, response: httpx.Response, request: Request, model: type[T]) -> T:
        if not response.is_success:
            raise self.error(response, request)
        if response.status_code == 204 and model is EmptyResponse:
            return parse_model(model, {}, request_key=request.request_key)
        try:
            payload = response.json()
        except ValueError:
            raise InvalidResponseError(
                "Zaby API returned invalid JSON", request_key=request.request_key
            ) from None
        return parse_model(model, payload, request_key=request.request_key)

    def bounded(self, request: Request) -> Request:
        deadline = time.monotonic() + self.timeout
        if request.deadline is not None:
            deadline = min(deadline, request.deadline)
        return replace(request, deadline=deadline)

    def remaining(self, request: Request) -> float:
        return (
            self.timeout
            if request.deadline is None
            else max(0.0, request.deadline - time.monotonic())
        )

    def delay(self, attempt: int, response: httpx.Response | None = None) -> float:
        header = retry_after(response) if response is not None else None
        return header if header is not None else 0.25 * (2 ** min(attempt, 4))

    def retry(
        self,
        request: Request,
        attempt: int,
        status: int | None = None,
        *,
        delay: float = 0,
    ) -> bool:
        return (
            request.replayable
            and attempt < self.max_retries
            and (status is None or status in _RETRYABLE)
            and delay < self.remaining(request)
        )


class SyncTransport(_Transport):
    def __init__(self, *args: Any, client: httpx.Client | None = None):
        super().__init__(*args)
        self.client = client if client is not None else httpx.Client()
        self._owned = client is None

    def _send(self, request: Request) -> tuple[httpx.Response, Request]:
        request = self.bounded(request)
        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.request(
                    request.method,
                    self.base_url + request.path,
                    **self.options(request),
                )
            except httpx.RequestError:
                delay = self.delay(attempt)
                if self.retry(request, attempt, delay=delay):
                    time.sleep(delay)
                    continue
                raise TransportError(request.request_key) from None
            delay = self.delay(attempt, response)
            if self.retry(request, attempt, response.status_code, delay=delay):
                response.close()
                time.sleep(delay)
                continue
            return response, request
        raise AssertionError("unreachable retry state")

    def request(self, request: Request, model: type[T]) -> T:
        response, request = self._send(request)
        return self.parse(response, request, model)

    def download(self, request: Request) -> bytes:
        response, request = self._send(request)
        if not response.is_success:
            raise self.error(response, request)
        return response.content

    def close(self) -> None:
        if self._owned:
            self.client.close()


class AsyncTransport(_Transport):
    def __init__(self, *args: Any, client: httpx.AsyncClient | None = None):
        super().__init__(*args)
        self.client = client if client is not None else httpx.AsyncClient()
        self._owned = client is None

    async def _send(self, request: Request) -> tuple[httpx.Response, Request]:
        request = self.bounded(request)
        for attempt in range(self.max_retries + 1):
            try:
                async with asyncio.timeout(self.remaining(request)):
                    response = await self.client.request(
                        request.method,
                        self.base_url + request.path,
                        **self.options(request),
                    )
            except (httpx.RequestError, TimeoutError):
                delay = self.delay(attempt)
                if self.retry(request, attempt, delay=delay):
                    await asyncio.sleep(delay)
                    continue
                raise TransportError(request.request_key) from None
            delay = self.delay(attempt, response)
            if self.retry(request, attempt, response.status_code, delay=delay):
                await response.aclose()
                await asyncio.sleep(delay)
                continue
            return response, request
        raise AssertionError("unreachable retry state")

    async def request(self, request: Request, model: type[T]) -> T:
        response, request = await self._send(request)
        return self.parse(response, request, model)

    async def download(self, request: Request) -> bytes:
        response, request = await self._send(request)
        if not response.is_success:
            raise self.error(response, request)
        return response.content

    async def close(self) -> None:
        if self._owned:
            await self.client.aclose()

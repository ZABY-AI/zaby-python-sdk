"""OpenAI-compatible discovery, invocation and streaming."""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Iterator, Sequence
from contextlib import asynccontextmanager, contextmanager
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx

from ._transport import (
    AsyncTransport,
    Request,
    SyncTransport,
    error_from_payload,
    parse_model,
)
from .exceptions import InvalidResponseError, TransportError
from .models import ChatChunk, ChatCompletion, LegacyModel, LegacyModelPage
from .sse import SSEEvent, aiter_sse, iter_sse


def _chat_request(
    model: str,
    messages: str | Sequence[dict[str, Any]],
    *,
    stream: bool,
    idempotency_key: str | None,
    tools: list[dict[str, Any]] | None,
    tool_choice: str | dict[str, Any] | None,
    max_completion_tokens: int | None,
) -> Request:
    key = idempotency_key if idempotency_key is not None else str(uuid4())
    if not key.strip():
        raise ValueError("Idempotency key cannot be empty")
    body: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": messages}]
        if isinstance(messages, str)
        else list(messages),
        "stream": stream,
    }
    if tools is not None:
        body["tools"] = tools
    if tool_choice is not None:
        body["tool_choice"] = tool_choice
    if max_completion_tokens is not None:
        body["max_completion_tokens"] = max_completion_tokens
    if stream:
        body["stream_options"] = {"include_usage": True}
    return Request(
        "POST",
        "/zaby-api/v1/chat/completions",
        body=body,
        headers={
            "Idempotency-Key": key,
            "Accept": "text/event-stream" if stream else "application/json",
        },
        request_key=key,
    )


def _chunk(event: SSEEvent, secret: str, request_key: str | None) -> ChatChunk | None:
    if not event.data:
        return None
    try:
        payload = json.loads(event.data)
    except ValueError:
        raise InvalidResponseError(
            "Invalid OpenAI-compatible stream data", request_key=request_key
        ) from None
    if isinstance(payload, dict) and "error" in payload:
        raise error_from_payload(500, payload, secret=secret, request_key=request_key)
    return parse_model(ChatChunk, payload, request_key=request_key)


class Models:
    def __init__(self, transport: SyncTransport):
        self._transport = transport

    def list(self) -> LegacyModelPage:
        return self._transport.request(
            Request("GET", "/zaby-api/v1/models"), LegacyModelPage
        )

    def get(self, model: str) -> LegacyModel:
        return self._transport.request(
            Request("GET", f"/zaby-api/v1/models/{quote(model, safe='')}"), LegacyModel
        )


class AsyncModels:
    def __init__(self, transport: AsyncTransport):
        self._transport = transport

    async def list(self) -> LegacyModelPage:
        return await self._transport.request(
            Request("GET", "/zaby-api/v1/models"), LegacyModelPage
        )

    async def get(self, model: str) -> LegacyModel:
        return await self._transport.request(
            Request("GET", f"/zaby-api/v1/models/{quote(model, safe='')}"), LegacyModel
        )


class Chat:
    def __init__(self, transport: SyncTransport):
        self._transport = transport
        self.completions = self

    def create(
        self,
        model: str,
        messages: str | Sequence[dict[str, Any]],
        *,
        idempotency_key: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        max_completion_tokens: int | None = None,
    ) -> ChatCompletion:
        request = _chat_request(
            model,
            messages,
            stream=False,
            idempotency_key=idempotency_key,
            tools=tools,
            tool_choice=tool_choice,
            max_completion_tokens=max_completion_tokens,
        )
        return self._transport.request(request, ChatCompletion)

    @contextmanager
    def stream(
        self,
        model: str,
        messages: str | Sequence[dict[str, Any]],
        *,
        idempotency_key: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        max_completion_tokens: int | None = None,
    ) -> Iterator[Iterator[ChatChunk]]:
        request = _chat_request(
            model,
            messages,
            stream=True,
            idempotency_key=idempotency_key,
            tools=tools,
            tool_choice=tool_choice,
            max_completion_tokens=max_completion_tokens,
        )
        transport = self._transport
        request = transport.bounded(request)
        for attempt in range(transport.max_retries + 1):
            opened = False
            try:
                with transport.client.stream(
                    request.method,
                    transport.base_url + request.path,
                    **transport.options(request),
                ) as response:
                    if not response.is_success:
                        response.read()
                        delay = transport.delay(attempt, response)
                        if transport.retry(
                            request, attempt, response.status_code, delay=delay
                        ):
                            time.sleep(delay)
                            continue
                        raise transport.error(response, request)
                    opened = True

                    def chunks() -> Iterator[ChatChunk]:
                        try:
                            for event in iter_sse(response.iter_lines()):
                                if event.data == "[DONE]":
                                    return
                                if (
                                    chunk := _chunk(
                                        event, transport._api_key, request.request_key
                                    )
                                ) is not None:
                                    yield chunk
                        except httpx.RequestError:
                            raise TransportError(request.request_key) from None
                        raise InvalidResponseError(
                            "Chat stream closed before its terminal event",
                            request_key=request.request_key,
                        )

                    yield chunks()
                    return
            except httpx.RequestError:
                delay = transport.delay(attempt)
                if not opened and transport.retry(request, attempt, delay=delay):
                    time.sleep(delay)
                    continue
                raise TransportError(request.request_key) from None


class AsyncChat:
    def __init__(self, transport: AsyncTransport):
        self._transport = transport
        self.completions = self

    async def create(
        self,
        model: str,
        messages: str | Sequence[dict[str, Any]],
        *,
        idempotency_key: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        max_completion_tokens: int | None = None,
    ) -> ChatCompletion:
        request = _chat_request(
            model,
            messages,
            stream=False,
            idempotency_key=idempotency_key,
            tools=tools,
            tool_choice=tool_choice,
            max_completion_tokens=max_completion_tokens,
        )
        return await self._transport.request(request, ChatCompletion)

    @asynccontextmanager
    async def stream(
        self,
        model: str,
        messages: str | Sequence[dict[str, Any]],
        *,
        idempotency_key: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        max_completion_tokens: int | None = None,
    ) -> AsyncIterator[AsyncIterator[ChatChunk]]:
        request = _chat_request(
            model,
            messages,
            stream=True,
            idempotency_key=idempotency_key,
            tools=tools,
            tool_choice=tool_choice,
            max_completion_tokens=max_completion_tokens,
        )
        transport = self._transport
        request = transport.bounded(request)
        for attempt in range(transport.max_retries + 1):
            opened = False
            try:
                async with transport.client.stream(
                    request.method,
                    transport.base_url + request.path,
                    **transport.options(request),
                ) as response:
                    if not response.is_success:
                        await response.aread()
                        delay = transport.delay(attempt, response)
                        if transport.retry(
                            request, attempt, response.status_code, delay=delay
                        ):
                            await asyncio.sleep(delay)
                            continue
                        raise transport.error(response, request)
                    opened = True

                    async def chunks() -> AsyncIterator[ChatChunk]:
                        try:
                            async for event in aiter_sse(response.aiter_lines()):
                                if event.data == "[DONE]":
                                    return
                                if (
                                    chunk := _chunk(
                                        event, transport._api_key, request.request_key
                                    )
                                ) is not None:
                                    yield chunk
                        except httpx.RequestError:
                            raise TransportError(request.request_key) from None
                        raise InvalidResponseError(
                            "Chat stream closed before its terminal event",
                            request_key=request.request_key,
                        )

                    yield chunks()
                    return
            except httpx.RequestError:
                delay = transport.delay(attempt)
                if not opened and transport.retry(request, attempt, delay=delay):
                    await asyncio.sleep(delay)
                    continue
                raise TransportError(request.request_key) from None

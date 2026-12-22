import asyncio
import json
from uuid import uuid4

import httpx
import pytest
from test_lifecycle import WORKSPACE, Wire

from zaby_sdk import AgentConfig, AsyncZaby, Zaby
from zaby_sdk.exceptions import (
    AuthenticationError,
    ConfigurationError,
    ServiceUnavailableError,
)
from zaby_sdk.sse import iter_sse


def test_settings_precedence_and_native_workspace(monkeypatch):
    monkeypatch.setenv("ZABY_API_KEY", "environment-key")
    monkeypatch.setenv("ZABY_API_URL", "https://environment.test")
    monkeypatch.setenv("ZABY_WORKSPACE_ID", str(WORKSPACE))
    with Zaby(api_key="explicit", base_url="https://explicit.test") as client:
        assert client.base_url == "https://explicit.test"
        assert client.workspace_id == WORKSPACE
        assert "explicit" not in repr(client)
    monkeypatch.delenv("ZABY_WORKSPACE_ID")
    with Zaby() as client, pytest.raises(ConfigurationError, match="workspace_id"):
        client.agents.list()


def test_keyed_retry_and_request_key_on_failure():
    seen = []
    wire = Wire()

    def handler(request):
        seen.append(json.loads(request.content)["request_key"])
        if len(seen) == 1:
            return httpx.Response(
                503, headers={"Retry-After": "0"}, json={"title": "Starting"}
            )
        return wire(request)

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as http,
        Zaby(
            api_key="zk_test",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
        ) as client,
    ):
        client.agents.create(AgentConfig(name="Support"))
    assert len(seen) == 2
    assert seen[0] == seen[1]

    request_key = uuid4()
    with (
        httpx.Client(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(503, json={"title": "Unavailable"})
            )
        ) as http,
        Zaby(
            api_key="zk_test",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
            max_retries=0,
        ) as client,
        pytest.raises(ServiceUnavailableError) as error,
    ):
        client.agents.create(AgentConfig(name="Support"), idempotency_key=request_key)
    assert error.value.request_key == str(request_key)


def test_error_redaction_and_no_follow_redirects():
    def handler(request):
        assert request.url.host == "zaby.test"
        return httpx.Response(
            401,
            json={
                "title": "Key zk_secret denied",
                "code": "invalid_key",
                "request_id": "r-1",
            },
        )

    with (
        httpx.Client(
            transport=httpx.MockTransport(handler), follow_redirects=True
        ) as http,
        Zaby(
            api_key="zk_secret",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
        ) as client,
        pytest.raises(AuthenticationError) as error,
    ):
        client.agents.list()
    assert "zk_secret" not in str(error.value)
    assert error.value.request_id == "r-1"


def test_sse_comments_ids_and_multiline():
    events = list(
        iter_sse(
            [
                ": keepalive",
                "",
                "id: 3",
                "event: custom",
                "data: one",
                "data: two",
                "",
                "data: next",
                "",
            ]
        )
    )
    assert events[0].comments == ("keepalive",)
    assert events[1].event == "custom"
    assert events[1].data == "one\ntwo"
    assert events[2].id == "3"


def test_sync_and_async_chat_stream():
    def handler(request):
        assert request.url.path == "/zaby-api/v1/chat/completions"
        assert json.loads(request.content)["messages"] == [
            {"role": "user", "content": "Hi"}
        ]
        assert request.headers["idempotency-key"]
        body = (
            ": heartbeat\n\n"
            'data: {"id":"chat-1","model":"agent:support","choices":[{"delta":{"content":"hé"}}]}\n\n'
            'data: {"id":"chat-1","model":"agent:support","choices":[],"usage":{"total_tokens":5}}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(
            200, content=body.encode(), headers={"Content-Type": "text/event-stream"}
        )

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as http,
        Zaby(
            api_key="zk_test", base_url="https://zaby.test", http_client=http
        ) as client,
        client.chat.stream("agent:support", "Hi") as stream,
    ):
        chunks = list(stream)
        assert chunks[0].text == "hé"
        assert chunks[1].usage == {"total_tokens": 5}

    async def scenario():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http,
            AsyncZaby(
                api_key="zk_test", base_url="https://zaby.test", http_client=http
            ) as client,
            client.chat.stream("agent:support", "Hi") as stream,
        ):
            chunks = [chunk async for chunk in stream]
            assert chunks[0].text == "hé"
            assert chunks[1].usage == {"total_tokens": 5}

    asyncio.run(scenario())


def test_redirect_is_never_followed_and_unkeyed_requests_are_not_retried():
    from zaby_sdk.exceptions import APIError

    calls = []

    def redirect(request):
        calls.append(request.url.host)
        return httpx.Response(
            302, headers={"Location": "https://unrelated.test/capture"}
        )

    with (
        httpx.Client(
            transport=httpx.MockTransport(redirect), follow_redirects=True
        ) as http,
        Zaby(
            api_key="zk_test",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
        ) as client,
        pytest.raises(APIError) as error,
    ):
        client.agents.list()
    assert error.value.status_code == 302
    assert calls == ["zaby.test"]

    attempts = []

    def unavailable(request):
        attempts.append(request)
        return httpx.Response(503, headers={"Retry-After": "0"})

    with (
        httpx.Client(transport=httpx.MockTransport(unavailable)) as http,
        Zaby(
            api_key="zk_test",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
        ) as client,
        pytest.raises(ServiceUnavailableError),
    ):
        client.agents.validate(uuid4(), expected_revision=1)
    assert len(attempts) == 1


def test_stream_fragmentation_and_late_error():
    from zaby_sdk.exceptions import APIError

    class Fragmented(httpx.SyncByteStream):
        def __iter__(self):
            data = (
                'data: {"id":"stream","model":"agent:support","choices":[{"delta":{"content":"hé"}}]}\n\n'
                'data: {"error":{"message":"Mid-stream failure","code":"unavailable"}}\n\n'
            ).encode()
            for offset in range(0, len(data), 3):
                yield data[offset : offset + 3]

    with (
        httpx.Client(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(200, stream=Fragmented())
            )
        ) as http,
        Zaby(
            api_key="zk_test", base_url="https://zaby.test", http_client=http
        ) as client,
        client.chat.stream("agent:support", "Hi") as stream,
    ):
        assert next(stream).text == "hé"
        with pytest.raises(APIError, match="Mid-stream failure"):
            next(stream)


def test_async_retry_reuses_request_key():
    async def scenario():
        attempts = []
        wire = Wire()

        def handler(request):
            attempts.append(json.loads(request.content)["request_key"])
            if len(attempts) == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
            return wire(request)

        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http,
            AsyncZaby(
                api_key="zk_test",
                base_url="https://zaby.test",
                workspace_id=WORKSPACE,
                http_client=http,
            ) as client,
        ):
            await client.agents.create(AgentConfig(name="Support"))
        assert len(attempts) == 2 and attempts[0] == attempts[1]

    asyncio.run(scenario())


def test_borrowed_auth_cannot_replace_workspace_key():
    wire = Wire()
    with (
        httpx.Client(
            auth=("borrowed-user", "borrowed-password"),
            transport=httpx.MockTransport(wire),
        ) as http,
        Zaby(
            api_key="zk_test",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
        ) as client,
    ):
        client.agents.list()

    async def scenario():
        async with (
            httpx.AsyncClient(
                auth=("borrowed-user", "borrowed-password"),
                transport=httpx.MockTransport(wire),
            ) as http,
            AsyncZaby(
                api_key="zk_test",
                workspace_id=WORKSPACE,
                base_url="https://zaby.test",
                http_client=http,
            ) as client,
        ):
            await client.agents.list()

    asyncio.run(scenario())


def test_request_key_survives_invalid_mutation_response():
    from zaby_sdk.exceptions import InvalidResponseError

    sent_keys = []

    def invalid(request):
        sent_keys.append(json.loads(request.content)["request_key"])
        return httpx.Response(201, content=b"not JSON")

    with (
        httpx.Client(transport=httpx.MockTransport(invalid)) as http,
        Zaby(
            api_key="zk_test",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
        ) as client,
        pytest.raises(InvalidResponseError) as error,
    ):
        client.agents.create(AgentConfig(name="Support"))
    assert error.value.request_key == sent_keys[0]


def test_poll_deadline_and_oversized_retry_delay():
    from test_lifecycle import DEPLOYMENT

    from zaby_sdk.exceptions import RunTimeoutError

    wire = Wire()
    calls = []

    def handler(request):
        calls.append(request)
        if request.method == "GET":
            return httpx.Response(503, headers={"Retry-After": "1e300"})
        return wire(request)

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as http,
        Zaby(
            api_key="zk_test",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
        ) as client,
    ):
        handle = client.runs.create(DEPLOYMENT, input="Hello")
        with pytest.raises(RunTimeoutError):
            handle.wait(timeout=0)
        assert len(calls) == 1
        with pytest.raises(ServiceUnavailableError):
            handle.wait(timeout=0.1)
        assert len(calls) == 2
        assert calls[-1].extensions["timeout"]["read"] <= 0.1

    async def scenario():
        async def delayed(request):
            if request.method == "GET":
                await asyncio.sleep(0.1)
            return wire(request)

        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(delayed)) as http,
            AsyncZaby(
                api_key="zk_test",
                workspace_id=WORKSPACE,
                base_url="https://zaby.test",
                http_client=http,
            ) as client,
        ):
            handle = await client.runs.create(DEPLOYMENT, input="Hello")
            with pytest.raises(RunTimeoutError):
                await handle.wait(timeout=0.01)

    asyncio.run(scenario())


def test_insecure_remote_origin_requires_explicit_opt_in():
    with pytest.raises(ConfigurationError, match="require HTTPS"):
        Zaby(api_key="zk_test", base_url="http://remote.example")
    with Zaby(
        api_key="zk_test", base_url="http://remote.example", allow_insecure=True
    ) as client:
        assert client.base_url == "http://remote.example"
    with Zaby(api_key="zk_test", base_url="http://127.0.0.1:8080") as client:
        assert client.base_url == "http://127.0.0.1:8080"


def test_stream_read_error_is_typed_inside_context():
    from zaby_sdk.exceptions import TransportError

    class BrokenStream(httpx.SyncByteStream):
        def __iter__(self):
            raise httpx.ReadError("broken connection")
            yield b""

    with (
        httpx.Client(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(200, stream=BrokenStream())
            )
        ) as http,
        Zaby(
            api_key="zk_test", base_url="https://zaby.test", http_client=http
        ) as client,
        client.chat.stream(
            "agent:support", "Hi", idempotency_key="stable-key"
        ) as stream,
    ):
        with pytest.raises(TransportError) as error:
            next(stream)
        assert error.value.request_key == "stable-key"


def test_sync_poll_does_not_report_late_completion_as_in_time():
    import time

    from test_lifecycle import DEPLOYMENT

    from zaby_sdk.exceptions import RunTimeoutError

    wire = Wire()

    def delayed(request):
        if request.method == "GET":
            time.sleep(0.02)
        return wire(request)

    with (
        httpx.Client(transport=httpx.MockTransport(delayed)) as http,
        Zaby(
            api_key="zk_test",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
        ) as client,
    ):
        handle = client.runs.create(DEPLOYMENT, input="Hello")
        with pytest.raises(RunTimeoutError):
            handle.wait(timeout=0.001)
        assert handle.record.status == "completed"

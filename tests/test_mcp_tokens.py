import json
from uuid import uuid4

import httpx
import pytest

from zaby_sdk import Zaby
from zaby_sdk.chat import _chat_request
from zaby_sdk.exceptions import APIError


def test_mcp_tokens_are_scoped_to_one_request():
    token = "fixture-private-token"
    credentials = {str(uuid4()): {"bearer_token": token}}

    def respond(request):
        body = json.loads(request.content)
        assert request.headers["authorization"] == "Bearer zk_test"
        if "mcp_credentials" in body:
            assert body["mcp_credentials"] == credentials
            return httpx.Response(400, json={"error": {"message": token}})
        return httpx.Response(
            200, json={"id": "next", "model": "agent:test", "choices": []}
        )

    with (
        httpx.Client(transport=httpx.MockTransport(respond)) as http,
        Zaby(
            api_key="zk_test", base_url="https://zaby.test", http_client=http
        ) as client,
    ):
        with pytest.raises(APIError) as exc:
            client.chat.create("agent:test", "test", mcp_credentials=credentials)
        assert token not in str(exc.value)
        assert client.chat.create("agent:test", "next").id == "next"


@pytest.mark.parametrize(
    "token", ["", "zk_test", "bad\\nheader".replace("\\n", "\n"), "Bearer x", "é"]
)
def test_invalid_tokens(token):
    with pytest.raises(ValueError):
        _chat_request(
            "model",
            "test",
            stream=False,
            idempotency_key=None,
            tools=None,
            tool_choice=None,
            max_completion_tokens=None,
            mcp_credentials={str(uuid4()): {"bearer_token": token}},
        )


def test_async_stream_scopes_bearer():
    import asyncio

    from zaby_sdk import AsyncZaby

    credentials = {str(uuid4()): {"bearer_token": "stream-fixture"}}

    def respond(request):
        body = json.loads(request.content)
        assert body["stream"] and body["mcp_credentials"] == credentials
        return httpx.Response(
            200, text="data: [DONE]\n\n", headers={"content-type": "text/event-stream"}
        )

    async def check():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http,
            AsyncZaby(
                api_key="zk_test", base_url="https://zaby.test", http_client=http
            ) as client,
            client.chat.stream(
                "agent:test", "hello", mcp_credentials=credentials
            ) as chunks,
        ):
            assert [chunk async for chunk in chunks] == []

    asyncio.run(check())

import asyncio
import json
from uuid import uuid4

import httpx
import pytest

from zaby_sdk import AsyncZaby, TableFieldInput, Zaby
from zaby_sdk.exceptions import (
    ConfigurationError,
    ConflictError,
    ServiceUnavailableError,
)

ORG, WORKSPACE, TABLE, FIELD, ROW = [uuid4() for _ in range(5)]
ROOT = f"/api/v1/workspaces/{WORKSPACE}/tables"
FIELD_BODY = {
    "id": str(FIELD),
    "name": "Title",
    "field_type": "text",
    "required": True,
    "position": 0,
    "status": "active",
}
TABLE_BODY = {
    "id": str(TABLE),
    "workspace_id": str(WORKSPACE),
    "name": "Tickets",
    "slug": "tickets",
    "schema_version": 1,
    "fields": [FIELD_BODY],
}
ROW_BODY = {
    "id": str(ROW),
    "table_id": str(TABLE),
    "values": {str(FIELD): "first"},
    "version": 1,
}


def options():
    return {
        "api_key": "workspace-key",
        "base_url": "https://api.example.test",
        "workspace_id": WORKSPACE,
        "organization_id": ORG,
    }


class Wire:
    def __init__(self):
        self.row_keys = []
        self.calls = set()

    def __call__(self, request):
        assert request.headers["authorization"] == "Bearer workspace-key"
        assert request.headers["X-Organization-Id"] == str(ORG)
        method, route = request.method, request.url.path.removeprefix(ROOT)
        self.calls.add((method, route))
        if method == "GET" and route == "":
            return httpx.Response(200, json=[TABLE_BODY])
        if method == "POST" and route == "":
            assert json.loads(request.content)["fields"][0]["required"]
            return httpx.Response(201, json=TABLE_BODY)
        if route == f"/{TABLE}" and method in ("GET", "PATCH"):
            if method == "PATCH":
                assert json.loads(request.content)["expected_schema_version"] == 1
            return httpx.Response(200, json=TABLE_BODY)
        if route == f"/{TABLE}/rows" and method == "GET":
            assert request.url.params["field_id"] == str(FIELD)
            assert request.url.params["equals"] == "first"
            return httpx.Response(200, json={"rows": [ROW_BODY], "next": str(ROW)})
        if route == f"/{TABLE}/rows" and method == "POST":
            self.row_keys.append(request.headers["idempotency-key"])
            assert request.headers["X-Base-Generation"] == "2"
            assert json.loads(request.content) == {"values": {str(FIELD): "first"}}
            if len(self.row_keys) == 1:
                return httpx.Response(503, headers={"Retry-After": "0"}, json={})
            return httpx.Response(201, json=ROW_BODY)
        if route == f"/{TABLE}/rows/{ROW}" and method == "PATCH":
            assert json.loads(request.content)["expected_version"] == 1
            return httpx.Response(409, json={"title": "Row changed"})
        if route == f"/{TABLE}/rows/{ROW}" and method == "DELETE":
            assert request.headers["If-Match"] == "1"
            return httpx.Response(200, json=ROW_BODY)
        raise AssertionError((method, route))


def test_sync_tables_and_rows():
    wire = Wire()
    with (
        httpx.Client(transport=httpx.MockTransport(wire)) as http,
        Zaby(**options(), http_client=http) as client,
    ):
        assert client.tables.list()[0].fields[0].id == FIELD
        table = client.tables.create(
            name="Tickets",
            slug="tickets",
            fields=[TableFieldInput(name="Title", field_type="text", required=True)],
        )
        assert (
            client.tables.rename(table.id, name="Tickets", expected_schema_version=1).id
            == TABLE
        )
        row = client.tables.rows.create(
            table.id, {FIELD: "first"}, base_generation=2, idempotency_key="stable-row"
        )
        assert wire.row_keys == ["stable-row", "stable-row"]
        page = client.tables.rows.list(table.id, field_id=FIELD, equals="first")
        assert page.next == ROW and page.rows[0] == row
        with pytest.raises(ConflictError):
            client.tables.rows.update(
                table.id, row.id, {FIELD: "new"}, expected_version=1
            )
        assert client.tables.rows.delete(table.id, row.id, expected_version=1).id == ROW


def test_async_tables_and_rows():
    wire = Wire()

    async def exercise():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(wire)) as http,
            AsyncZaby(**options(), http_client=http) as client,
        ):
            assert (await client.tables.list())[0].id == TABLE
            assert (await client.tables.get(TABLE)).schema_version == 1
            assert (
                await client.tables.rows.create(
                    TABLE,
                    {FIELD: "first"},
                    base_generation=2,
                    idempotency_key="stable-row",
                )
            ).id == ROW
            assert wire.row_keys == ["stable-row", "stable-row"]
            assert (
                await client.tables.rows.list(TABLE, field_id=FIELD, equals="first")
            ).next == ROW

    asyncio.run(exercise())


def test_unassigned_schema_write_replays_same_key(monkeypatch):
    calls = []

    def unavailable(request):
        calls.append(request)
        return httpx.Response(503, headers={"Retry-After": "0"}, json={})

    with (
        httpx.Client(transport=httpx.MockTransport(unavailable)) as http,
        Zaby(**options(), http_client=http) as client,
    ):
        with pytest.raises(ServiceUnavailableError):
            client.tables.create(name="Tickets", slug="tickets", fields=[])
        assert len(calls) == 3
        assert len({call.headers["Idempotency-Key"] for call in calls}) == 1
    monkeypatch.delenv("ZABY_ORGANIZATION_ID", raising=False)
    with (
        Zaby(
            api_key="key", base_url="https://api.example.test", workspace_id=WORKSPACE
        ) as client,
        pytest.raises(ConfigurationError, match="organization_id"),
    ):
        client.tables.list()


def test_async_binary_attachment_upload_and_download():
    from zaby_sdk import TableAttachment

    attachment_id = uuid4()
    payload = b"verified attachment"
    model = {
        "id": str(attachment_id),
        "table_id": str(TABLE),
        "field_id": str(FIELD),
        "filename": "sample.txt",
        "content_type": "text/plain",
        "size_bytes": len(payload),
        "sha256": "a" * 64,
        "status": "uploaded",
        "scan_status": "clean",
        "version": 2,
        "upload_path": "/expected/content",
    }

    def wire(request):
        assert request.headers["Authorization"] == "Bearer workspace-key"
        if request.method == "PUT":
            assert (
                request.url.path
                == f"{ROOT}/{TABLE}/attachments/{attachment_id}/content"
            )
            assert request.headers["Content-Type"] == "text/plain"
            assert request.content == payload
            return httpx.Response(200, json=model)
        assert (
            request.url.path == f"{ROOT}/{TABLE}/attachments/{attachment_id}/download"
        )
        assert request.headers["Accept"] == "application/octet-stream"
        return httpx.Response(200, content=payload)

    async def exercise():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(wire)) as http,
            AsyncZaby(**options(), http_client=http) as client,
        ):
            attachment = await client.tables.attachments.put_upload(
                TABLE, attachment_id, payload, content_type="text/plain"
            )
            assert isinstance(attachment, TableAttachment)
            assert (
                await client.tables.attachments.download(TABLE, attachment_id)
                == payload
            )

    asyncio.run(exercise())

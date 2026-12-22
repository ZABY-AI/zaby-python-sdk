"""Typed row CRUD with idempotency and optimistic version checks."""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import JsonValue

from .._transport import AsyncTransport, SyncTransport
from ..resources import ID, _id
from .models import Row, RowPage
from .requests import _TableRequests, _values


class TableRows:
    def __init__(self, transport: SyncTransport, requests: _TableRequests):
        self._transport = transport
        self._requests = requests

    def list(
        self,
        table_id: ID,
        *,
        limit: int = 100,
        after: ID | None = None,
        field_id: ID | None = None,
        equals: str | None = None,
    ) -> RowPage:
        return self._transport.request(
            self._requests.rows(table_id, limit, after, field_id, equals), RowPage
        )

    def get(self, table_id: ID, row_id: ID) -> Row:
        return self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/rows/{_id(row_id)}"), Row
        )

    def create(
        self,
        table_id: ID,
        values: Mapping[ID, JsonValue],
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Row:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/rows",
                body={"values": _values(values)},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Row,
        )

    def update(
        self,
        table_id: ID,
        row_id: ID,
        values: Mapping[ID, JsonValue],
        *,
        expected_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Row:
        return self._transport.request(
            self._requests.request(
                "PATCH",
                f"/{_id(table_id)}/rows/{_id(row_id)}",
                body={"values": _values(values), "expected_version": expected_version},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Row,
        )

    def delete(
        self,
        table_id: ID,
        row_id: ID,
        *,
        expected_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Row:
        return self._transport.request(
            self._requests.request(
                "DELETE",
                f"/{_id(table_id)}/rows/{_id(row_id)}",
                generation=base_generation,
                version=expected_version,
                key=idempotency_key,
                durable=True,
            ),
            Row,
        )


class AsyncTableRows:
    def __init__(self, transport: AsyncTransport, requests: _TableRequests):
        self._transport = transport
        self._requests = requests

    async def list(
        self,
        table_id: ID,
        *,
        limit: int = 100,
        after: ID | None = None,
        field_id: ID | None = None,
        equals: str | None = None,
    ) -> RowPage:
        return await self._transport.request(
            self._requests.rows(table_id, limit, after, field_id, equals), RowPage
        )

    async def get(self, table_id: ID, row_id: ID) -> Row:
        return await self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/rows/{_id(row_id)}"), Row
        )

    async def create(
        self,
        table_id: ID,
        values: Mapping[ID, JsonValue],
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Row:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/rows",
                body={"values": _values(values)},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Row,
        )

    async def update(
        self,
        table_id: ID,
        row_id: ID,
        values: Mapping[ID, JsonValue],
        *,
        expected_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Row:
        return await self._transport.request(
            self._requests.request(
                "PATCH",
                f"/{_id(table_id)}/rows/{_id(row_id)}",
                body={"values": _values(values), "expected_version": expected_version},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Row,
        )

    async def delete(
        self,
        table_id: ID,
        row_id: ID,
        *,
        expected_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Row:
        return await self._transport.request(
            self._requests.request(
                "DELETE",
                f"/{_id(table_id)}/rows/{_id(row_id)}",
                generation=base_generation,
                version=expected_version,
                key=idempotency_key,
                durable=True,
            ),
            Row,
        )

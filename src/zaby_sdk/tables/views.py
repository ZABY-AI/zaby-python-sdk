"""Saved table views and version-bound row queries."""

from __future__ import annotations

from .._transport import AsyncTransport, EmptyResponse, SyncTransport
from ..resources import ID, _id
from .models import RowPage, View, ViewConfig, _ViewList
from .requests import _TableRequests


class TableViews:
    def __init__(self, transport: SyncTransport, requests: _TableRequests):
        self._transport = transport
        self._requests = requests

    def list(self, table_id: ID) -> list[View]:
        return self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/views"), _ViewList
        ).root

    def get(self, table_id: ID, view_id: ID) -> View:
        return self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/views/{_id(view_id)}"),
            View,
        )

    def create(
        self,
        table_id: ID,
        config: ViewConfig,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> View:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/views",
                body=config.model_dump(mode="json"),
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            View,
        )

    def update(
        self,
        table_id: ID,
        view_id: ID,
        config: ViewConfig,
        *,
        expected_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> View:
        return self._transport.request(
            self._requests.request(
                "PATCH",
                f"/{_id(table_id)}/views/{_id(view_id)}",
                body={
                    **config.model_dump(mode="json"),
                    "expected_version": str(expected_version),
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            View,
        )

    def delete(
        self,
        table_id: ID,
        view_id: ID,
        *,
        expected_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> None:
        self._transport.request(
            self._requests.request(
                "DELETE",
                f"/{_id(table_id)}/views/{_id(view_id)}",
                generation=base_generation,
                version=expected_version,
                key=idempotency_key,
                durable=True,
            ),
            EmptyResponse,
        )

    def rows(
        self,
        table_id: ID,
        view_id: ID,
        *,
        limit: int = 100,
        after: ID | None = None,
        view_version: int | None = None,
    ) -> RowPage:
        return self._transport.request(
            self._requests.request(
                "GET",
                f"/{_id(table_id)}/views/{_id(view_id)}/rows",
                params={
                    "limit": limit,
                    "after": _id(after) if after is not None else None,
                    "view_version": view_version,
                },
            ),
            RowPage,
        )


class AsyncTableViews:
    def __init__(self, transport: AsyncTransport, requests: _TableRequests):
        self._transport = transport
        self._requests = requests

    async def list(self, table_id: ID) -> list[View]:
        return (
            await self._transport.request(
                self._requests.request("GET", f"/{_id(table_id)}/views"), _ViewList
            )
        ).root

    async def get(self, table_id: ID, view_id: ID) -> View:
        return await self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/views/{_id(view_id)}"),
            View,
        )

    async def create(
        self,
        table_id: ID,
        config: ViewConfig,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> View:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/views",
                body=config.model_dump(mode="json"),
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            View,
        )

    async def update(
        self,
        table_id: ID,
        view_id: ID,
        config: ViewConfig,
        *,
        expected_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> View:
        return await self._transport.request(
            self._requests.request(
                "PATCH",
                f"/{_id(table_id)}/views/{_id(view_id)}",
                body={
                    **config.model_dump(mode="json"),
                    "expected_version": str(expected_version),
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            View,
        )

    async def delete(
        self,
        table_id: ID,
        view_id: ID,
        *,
        expected_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> None:
        await self._transport.request(
            self._requests.request(
                "DELETE",
                f"/{_id(table_id)}/views/{_id(view_id)}",
                generation=base_generation,
                version=expected_version,
                key=idempotency_key,
                durable=True,
            ),
            EmptyResponse,
        )

    async def rows(
        self,
        table_id: ID,
        view_id: ID,
        *,
        limit: int = 100,
        after: ID | None = None,
        view_version: int | None = None,
    ) -> RowPage:
        return await self._transport.request(
            self._requests.request(
                "GET",
                f"/{_id(table_id)}/views/{_id(view_id)}/rows",
                params={
                    "limit": limit,
                    "after": _id(after) if after is not None else None,
                    "view_version": view_version,
                },
            ),
            RowPage,
        )

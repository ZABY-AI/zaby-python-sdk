"""Shared request construction for table namespaces."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID, uuid4

from pydantic import JsonValue

from .._transport import Request
from ..exceptions import ConfigurationError
from ..resources import ID, _id, _Requests
from .models import TableFieldInput


class _TableRequests:
    def __init__(self, requests: _Requests, organization_id: UUID | None):
        self._requests = requests
        self._organization_id = organization_id

    def request(
        self,
        method: str,
        suffix: str = "",
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        content: bytes | None = None,
        content_type: str = "application/octet-stream",
        download: bool = False,
        key: str | None = None,
        generation: int | None = None,
        version: int | None = None,
        durable: bool = False,
    ) -> Request:
        if self._organization_id is None:
            raise ConfigurationError(
                "Table operations require organization_id or ZABY_ORGANIZATION_ID"
            )
        path = f"/api/v1/workspaces/{self._requests.workspace_id}/tables{suffix}"
        headers = {"X-Organization-Id": str(self._organization_id)}
        if method != "GET":
            key = key if key is not None else str(uuid4())
            if not key or len(key) > 200 or not all("!" <= c <= "~" for c in key):
                raise ConfigurationError("Invalid table idempotency key")
            headers["Idempotency-Key"] = key
        if generation is not None:
            headers["X-Base-Generation"] = str(generation)
        if version is not None:
            headers["If-Match"] = str(version)
        if content is not None:
            headers["Content-Type"] = content_type
        if download:
            headers["Accept"] = "application/octet-stream"
        return Request(
            method,
            path,
            params or {},
            body,
            headers,
            key if durable else None,
            content=content,
        )

    def create_table(
        self,
        name: str,
        slug: str,
        fields: list[TableFieldInput],
        base_id: ID | None,
        generation: int | None,
        key: str | None,
    ) -> Request:
        return self.request(
            "POST",
            body={
                "name": name,
                "slug": slug,
                "fields": [field.model_dump(mode="json") for field in fields],
                "base_id": _id(base_id) if base_id is not None else None,
            },
            generation=generation,
            key=key,
            durable=True,
        )

    def rows(
        self,
        table_id: ID,
        limit: int,
        after: ID | None,
        field_id: ID | None,
        equals: str | None,
    ) -> Request:
        if (field_id is None) != (equals is None):
            raise ConfigurationError("Row filters require field_id and equals together")
        return self.request(
            "GET",
            f"/{_id(table_id)}/rows",
            params={
                "limit": limit,
                "after": _id(after) if after is not None else None,
                "field_id": _id(field_id) if field_id is not None else None,
                "equals": equals,
            },
        )


def _values(values: Mapping[ID, JsonValue]) -> dict[str, JsonValue]:
    return {_id(key): value for key, value in values.items()}

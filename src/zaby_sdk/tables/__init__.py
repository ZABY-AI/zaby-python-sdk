"""Machine-authorized workspace table schema and data operations."""

from __future__ import annotations

from .._transport import AsyncTransport, SyncTransport
from ..resources import ID, _id
from .models import (
    FieldMigration,
    Table,
    TableBaseContext,
    TableCapacity,
    TableDeletion,
    TableField,
    TableFieldInput,
    WorkspaceTableLimits,
    _TableList,
)
from .requests import _TableRequests
from .rows import AsyncTableRows, TableRows
from .transfers import (
    AsyncTableAttachments,
    AsyncTableBulk,
    TableAttachments,
    TableBulk,
)
from .views import AsyncTableViews, TableViews


class Tables:
    def __init__(self, transport: SyncTransport, requests: _TableRequests):
        self._transport = transport
        self._requests = requests
        self.rows = TableRows(transport, requests)
        self.views = TableViews(transport, requests)
        self.bulk = TableBulk(transport, requests)
        self.attachments = TableAttachments(transport, requests)

    def list(self) -> list[Table]:
        return self._transport.request(self._requests.request("GET"), _TableList).root

    def get(self, table_id: ID) -> Table:
        return self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}"), Table
        )

    def create(
        self,
        *,
        name: str,
        slug: str,
        fields: list[TableFieldInput],
        base_id: ID | None = None,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return self._transport.request(
            self._requests.create_table(
                name, slug, fields, base_id, base_generation, idempotency_key
            ),
            Table,
        )

    def rename(
        self,
        table_id: ID,
        *,
        name: str,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return self._transport.request(
            self._requests.request(
                "PATCH",
                f"/{_id(table_id)}",
                body={"name": name, "expected_schema_version": expected_schema_version},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Table,
        )

    def add_field(
        self,
        table_id: ID,
        field: TableFieldInput,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableField:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields",
                body=field.model_dump(mode="json"),
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableField,
        )

    def rename_field(
        self,
        table_id: ID,
        field_id: ID,
        *,
        name: str,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return self._transport.request(
            self._requests.request(
                "PATCH",
                f"/{_id(table_id)}/fields/{_id(field_id)}",
                body={"name": name, "expected_schema_version": expected_schema_version},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Table,
        )

    def delete(
        self,
        table_id: ID,
        *,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableDeletion:
        return self._transport.request(
            self._requests.request(
                "DELETE",
                f"/{_id(table_id)}",
                generation=base_generation,
                version=expected_schema_version,
                key=idempotency_key,
                durable=True,
            ),
            TableDeletion,
        )

    def deletion(self, table_id: ID) -> TableDeletion:
        return self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/deletion"), TableDeletion
        )

    def base_context(self, table_id: ID) -> TableBaseContext:
        return self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/base-context"),
            TableBaseContext,
        )

    def limits(self) -> WorkspaceTableLimits:
        return self._transport.request(
            self._requests.request("GET", "/limits"), WorkspaceTableLimits
        )

    def capacity(self, table_id: ID) -> TableCapacity:
        return self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/capacity"), TableCapacity
        )

    def reorder_fields(
        self,
        table_id: ID,
        field_ids: list[ID],
        *,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/reorder",
                body={
                    "field_ids": [_id(field) for field in field_ids],
                    "expected_schema_version": expected_schema_version,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Table,
        )

    def deprecate_field(
        self,
        table_id: ID,
        field_id: ID,
        *,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/{_id(field_id)}/deprecate",
                body={"expected_schema_version": expected_schema_version},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Table,
        )

    def change_field_options(
        self,
        table_id: ID,
        field_id: ID,
        options: list[str],
        *,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/{_id(field_id)}/options",
                body={
                    "options": options,
                    "expected_schema_version": expected_schema_version,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Table,
        )

    def change_field_required(
        self,
        table_id: ID,
        field_id: ID,
        *,
        required: bool,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableField:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/{_id(field_id)}/required",
                body={
                    "required": required,
                    "expected_schema_version": expected_schema_version,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableField,
        )

    def change_field_uniqueness(
        self,
        table_id: ID,
        field_id: ID,
        *,
        unique: bool,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableField:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/{_id(field_id)}/uniqueness",
                body={
                    "unique": unique,
                    "expected_schema_version": expected_schema_version,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableField,
        )

    def change_field_type(
        self,
        table_id: ID,
        field_id: ID,
        *,
        field_type: str,
        expected_schema_version: int,
        options: list[str] | None = None,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> FieldMigration:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/{_id(field_id)}/type-change",
                body={
                    "field_type": field_type,
                    "expected_schema_version": expected_schema_version,
                    "options": options,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            FieldMigration,
        )


class AsyncTables:
    def __init__(self, transport: AsyncTransport, requests: _TableRequests):
        self._transport = transport
        self._requests = requests
        self.rows = AsyncTableRows(transport, requests)
        self.views = AsyncTableViews(transport, requests)
        self.bulk = AsyncTableBulk(transport, requests)
        self.attachments = AsyncTableAttachments(transport, requests)

    async def list(self) -> list[Table]:
        return (
            await self._transport.request(self._requests.request("GET"), _TableList)
        ).root

    async def get(self, table_id: ID) -> Table:
        return await self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}"), Table
        )

    async def create(
        self,
        *,
        name: str,
        slug: str,
        fields: list[TableFieldInput],
        base_id: ID | None = None,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return await self._transport.request(
            self._requests.create_table(
                name, slug, fields, base_id, base_generation, idempotency_key
            ),
            Table,
        )

    async def rename(
        self,
        table_id: ID,
        *,
        name: str,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return await self._transport.request(
            self._requests.request(
                "PATCH",
                f"/{_id(table_id)}",
                body={"name": name, "expected_schema_version": expected_schema_version},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Table,
        )

    async def add_field(
        self,
        table_id: ID,
        field: TableFieldInput,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableField:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields",
                body=field.model_dump(mode="json"),
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableField,
        )

    async def rename_field(
        self,
        table_id: ID,
        field_id: ID,
        *,
        name: str,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return await self._transport.request(
            self._requests.request(
                "PATCH",
                f"/{_id(table_id)}/fields/{_id(field_id)}",
                body={"name": name, "expected_schema_version": expected_schema_version},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Table,
        )

    async def delete(
        self,
        table_id: ID,
        *,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableDeletion:
        return await self._transport.request(
            self._requests.request(
                "DELETE",
                f"/{_id(table_id)}",
                generation=base_generation,
                version=expected_schema_version,
                key=idempotency_key,
                durable=True,
            ),
            TableDeletion,
        )

    async def deletion(self, table_id: ID) -> TableDeletion:
        return await self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/deletion"), TableDeletion
        )

    async def base_context(self, table_id: ID) -> TableBaseContext:
        return await self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/base-context"),
            TableBaseContext,
        )

    async def limits(self) -> WorkspaceTableLimits:
        return await self._transport.request(
            self._requests.request("GET", "/limits"), WorkspaceTableLimits
        )

    async def capacity(self, table_id: ID) -> TableCapacity:
        return await self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/capacity"), TableCapacity
        )

    async def reorder_fields(
        self,
        table_id: ID,
        field_ids: list[ID],
        *,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/reorder",
                body={
                    "field_ids": [_id(field) for field in field_ids],
                    "expected_schema_version": expected_schema_version,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Table,
        )

    async def deprecate_field(
        self,
        table_id: ID,
        field_id: ID,
        *,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/{_id(field_id)}/deprecate",
                body={"expected_schema_version": expected_schema_version},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Table,
        )

    async def change_field_options(
        self,
        table_id: ID,
        field_id: ID,
        options: list[str],
        *,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> Table:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/{_id(field_id)}/options",
                body={
                    "options": options,
                    "expected_schema_version": expected_schema_version,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            Table,
        )

    async def change_field_required(
        self,
        table_id: ID,
        field_id: ID,
        *,
        required: bool,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableField:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/{_id(field_id)}/required",
                body={
                    "required": required,
                    "expected_schema_version": expected_schema_version,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableField,
        )

    async def change_field_uniqueness(
        self,
        table_id: ID,
        field_id: ID,
        *,
        unique: bool,
        expected_schema_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableField:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/{_id(field_id)}/uniqueness",
                body={
                    "unique": unique,
                    "expected_schema_version": expected_schema_version,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableField,
        )

    async def change_field_type(
        self,
        table_id: ID,
        field_id: ID,
        *,
        field_type: str,
        expected_schema_version: int,
        options: list[str] | None = None,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> FieldMigration:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/fields/{_id(field_id)}/type-change",
                body={
                    "field_type": field_type,
                    "expected_schema_version": expected_schema_version,
                    "options": options,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            FieldMigration,
        )

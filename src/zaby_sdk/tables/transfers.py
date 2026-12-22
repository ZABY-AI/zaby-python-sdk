"""Bulk table transfers and scanned attachments."""

from __future__ import annotations

from .._transport import AsyncTransport, SyncTransport
from ..resources import ID, _id
from .models import (
    BulkExport,
    BulkImport,
    BulkJob,
    TableAttachment,
    TableBulkUpload,
    _AttachmentList,
)
from .requests import _TableRequests


class TableBulk:
    def __init__(self, transport: SyncTransport, requests: _TableRequests):
        self._transport = transport
        self._requests = requests

    def create_upload(
        self,
        table_id: ID,
        *,
        format: str,
        size_bytes: int,
        sha256: str,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableBulkUpload:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/bulk-uploads",
                body={"format": format, "size_bytes": size_bytes, "sha256": sha256},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableBulkUpload,
        )

    def get_upload(self, table_id: ID, upload_id: ID) -> TableBulkUpload:
        return self._transport.request(
            self._requests.request(
                "GET", f"/{_id(table_id)}/bulk-uploads/{_id(upload_id)}"
            ),
            TableBulkUpload,
        )

    def put_upload(
        self,
        table_id: ID,
        upload_id: ID,
        content: bytes,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableBulkUpload:
        return self._transport.request(
            self._requests.request(
                "PUT",
                f"/{_id(table_id)}/bulk-uploads/{_id(upload_id)}/content",
                content=content,
                generation=base_generation,
                key=idempotency_key,
            ),
            TableBulkUpload,
        )

    def commit_upload(
        self,
        table_id: ID,
        upload_id: ID,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableBulkUpload:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/bulk-uploads/{_id(upload_id)}/commit",
                generation=base_generation,
                key=idempotency_key,
            ),
            TableBulkUpload,
        )

    def import_rows(
        self,
        table_id: ID,
        config: BulkImport,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> BulkJob:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/bulk-imports",
                body=config.model_dump(mode="json"),
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            BulkJob,
        )

    def export_rows(
        self,
        table_id: ID,
        config: BulkExport,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> BulkJob:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/bulk-exports",
                body=config.model_dump(mode="json"),
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            BulkJob,
        )

    def get(self, table_id: ID, job_id: ID) -> BulkJob:
        return self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/bulk-jobs/{_id(job_id)}"),
            BulkJob,
        )

    def cancel(
        self,
        table_id: ID,
        job_id: ID,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> BulkJob:
        return self._transport.request(
            self._requests.request(
                "DELETE",
                f"/{_id(table_id)}/bulk-jobs/{_id(job_id)}",
                generation=base_generation,
                key=idempotency_key,
            ),
            BulkJob,
        )

    def download(self, table_id: ID, job_id: ID) -> bytes:
        return self._transport.download(
            self._requests.request(
                "GET",
                f"/{_id(table_id)}/bulk-jobs/{_id(job_id)}/download",
                download=True,
            )
        )

    def errors(self, table_id: ID, job_id: ID) -> bytes:
        return self._transport.download(
            self._requests.request(
                "GET", f"/{_id(table_id)}/bulk-jobs/{_id(job_id)}/errors", download=True
            )
        )


class TableAttachments:
    def __init__(self, transport: SyncTransport, requests: _TableRequests):
        self._transport = transport
        self._requests = requests

    def list(self, table_id: ID, row_id: ID) -> list[TableAttachment]:
        return self._transport.request(
            self._requests.request(
                "GET", f"/{_id(table_id)}/rows/{_id(row_id)}/attachments"
            ),
            _AttachmentList,
        ).root

    def get(self, table_id: ID, attachment_id: ID) -> TableAttachment:
        return self._transport.request(
            self._requests.request(
                "GET", f"/{_id(table_id)}/attachments/{_id(attachment_id)}"
            ),
            TableAttachment,
        )

    def create_upload(
        self,
        table_id: ID,
        row_id: ID,
        field_id: ID,
        *,
        filename: str,
        content_type: str,
        size_bytes: int,
        sha256: str,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableAttachment:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/rows/{_id(row_id)}/fields/{_id(field_id)}/attachment-uploads",
                body={
                    "filename": filename,
                    "content_type": content_type,
                    "size_bytes": size_bytes,
                    "sha256": sha256,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableAttachment,
        )

    def put_upload(
        self,
        table_id: ID,
        attachment_id: ID,
        content: bytes,
        *,
        content_type: str,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableAttachment:
        return self._transport.request(
            self._requests.request(
                "PUT",
                f"/{_id(table_id)}/attachments/{_id(attachment_id)}/content",
                content=content,
                content_type=content_type,
                generation=base_generation,
                key=idempotency_key,
            ),
            TableAttachment,
        )

    def commit_upload(
        self,
        table_id: ID,
        attachment_id: ID,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableAttachment:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/attachments/{_id(attachment_id)}/commit",
                generation=base_generation,
                key=idempotency_key,
            ),
            TableAttachment,
        )

    def attach(
        self,
        table_id: ID,
        row_id: ID,
        field_id: ID,
        attachment_id: ID,
        *,
        expected_row_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableAttachment:
        return self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/rows/{_id(row_id)}/fields/{_id(field_id)}/attachments/{_id(attachment_id)}/attach",
                body={"expected_row_version": expected_row_version},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableAttachment,
        )

    def remove(
        self,
        table_id: ID,
        row_id: ID,
        field_id: ID,
        attachment_id: ID,
        *,
        expected_row_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableAttachment:
        return self._transport.request(
            self._requests.request(
                "DELETE",
                f"/{_id(table_id)}/rows/{_id(row_id)}/fields/{_id(field_id)}/attachments/{_id(attachment_id)}",
                version=expected_row_version,
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableAttachment,
        )

    def download(self, table_id: ID, attachment_id: ID) -> bytes:
        return self._transport.download(
            self._requests.request(
                "GET",
                f"/{_id(table_id)}/attachments/{_id(attachment_id)}/download",
                download=True,
            )
        )


class AsyncTableBulk:
    def __init__(self, transport: AsyncTransport, requests: _TableRequests):
        self._transport = transport
        self._requests = requests

    async def create_upload(
        self,
        table_id: ID,
        *,
        format: str,
        size_bytes: int,
        sha256: str,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableBulkUpload:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/bulk-uploads",
                body={"format": format, "size_bytes": size_bytes, "sha256": sha256},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableBulkUpload,
        )

    async def get_upload(self, table_id: ID, upload_id: ID) -> TableBulkUpload:
        return await self._transport.request(
            self._requests.request(
                "GET", f"/{_id(table_id)}/bulk-uploads/{_id(upload_id)}"
            ),
            TableBulkUpload,
        )

    async def put_upload(
        self,
        table_id: ID,
        upload_id: ID,
        content: bytes,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableBulkUpload:
        return await self._transport.request(
            self._requests.request(
                "PUT",
                f"/{_id(table_id)}/bulk-uploads/{_id(upload_id)}/content",
                content=content,
                generation=base_generation,
                key=idempotency_key,
            ),
            TableBulkUpload,
        )

    async def commit_upload(
        self,
        table_id: ID,
        upload_id: ID,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableBulkUpload:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/bulk-uploads/{_id(upload_id)}/commit",
                generation=base_generation,
                key=idempotency_key,
            ),
            TableBulkUpload,
        )

    async def import_rows(
        self,
        table_id: ID,
        config: BulkImport,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> BulkJob:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/bulk-imports",
                body=config.model_dump(mode="json"),
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            BulkJob,
        )

    async def export_rows(
        self,
        table_id: ID,
        config: BulkExport,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> BulkJob:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/bulk-exports",
                body=config.model_dump(mode="json"),
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            BulkJob,
        )

    async def get(self, table_id: ID, job_id: ID) -> BulkJob:
        return await self._transport.request(
            self._requests.request("GET", f"/{_id(table_id)}/bulk-jobs/{_id(job_id)}"),
            BulkJob,
        )

    async def cancel(
        self,
        table_id: ID,
        job_id: ID,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> BulkJob:
        return await self._transport.request(
            self._requests.request(
                "DELETE",
                f"/{_id(table_id)}/bulk-jobs/{_id(job_id)}",
                generation=base_generation,
                key=idempotency_key,
            ),
            BulkJob,
        )

    async def download(self, table_id: ID, job_id: ID) -> bytes:
        return await self._transport.download(
            self._requests.request(
                "GET",
                f"/{_id(table_id)}/bulk-jobs/{_id(job_id)}/download",
                download=True,
            )
        )

    async def errors(self, table_id: ID, job_id: ID) -> bytes:
        return await self._transport.download(
            self._requests.request(
                "GET", f"/{_id(table_id)}/bulk-jobs/{_id(job_id)}/errors", download=True
            )
        )


class AsyncTableAttachments:
    def __init__(self, transport: AsyncTransport, requests: _TableRequests):
        self._transport = transport
        self._requests = requests

    async def list(self, table_id: ID, row_id: ID) -> list[TableAttachment]:
        return (
            await self._transport.request(
                self._requests.request(
                    "GET", f"/{_id(table_id)}/rows/{_id(row_id)}/attachments"
                ),
                _AttachmentList,
            )
        ).root

    async def get(self, table_id: ID, attachment_id: ID) -> TableAttachment:
        return await self._transport.request(
            self._requests.request(
                "GET", f"/{_id(table_id)}/attachments/{_id(attachment_id)}"
            ),
            TableAttachment,
        )

    async def create_upload(
        self,
        table_id: ID,
        row_id: ID,
        field_id: ID,
        *,
        filename: str,
        content_type: str,
        size_bytes: int,
        sha256: str,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableAttachment:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/rows/{_id(row_id)}/fields/{_id(field_id)}/attachment-uploads",
                body={
                    "filename": filename,
                    "content_type": content_type,
                    "size_bytes": size_bytes,
                    "sha256": sha256,
                },
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableAttachment,
        )

    async def put_upload(
        self,
        table_id: ID,
        attachment_id: ID,
        content: bytes,
        *,
        content_type: str,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableAttachment:
        return await self._transport.request(
            self._requests.request(
                "PUT",
                f"/{_id(table_id)}/attachments/{_id(attachment_id)}/content",
                content=content,
                content_type=content_type,
                generation=base_generation,
                key=idempotency_key,
            ),
            TableAttachment,
        )

    async def commit_upload(
        self,
        table_id: ID,
        attachment_id: ID,
        *,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableAttachment:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/attachments/{_id(attachment_id)}/commit",
                generation=base_generation,
                key=idempotency_key,
            ),
            TableAttachment,
        )

    async def attach(
        self,
        table_id: ID,
        row_id: ID,
        field_id: ID,
        attachment_id: ID,
        *,
        expected_row_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableAttachment:
        return await self._transport.request(
            self._requests.request(
                "POST",
                f"/{_id(table_id)}/rows/{_id(row_id)}/fields/{_id(field_id)}/attachments/{_id(attachment_id)}/attach",
                body={"expected_row_version": expected_row_version},
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableAttachment,
        )

    async def remove(
        self,
        table_id: ID,
        row_id: ID,
        field_id: ID,
        attachment_id: ID,
        *,
        expected_row_version: int,
        base_generation: int | None = None,
        idempotency_key: str | None = None,
    ) -> TableAttachment:
        return await self._transport.request(
            self._requests.request(
                "DELETE",
                f"/{_id(table_id)}/rows/{_id(row_id)}/fields/{_id(field_id)}/attachments/{_id(attachment_id)}",
                version=expected_row_version,
                generation=base_generation,
                key=idempotency_key,
                durable=True,
            ),
            TableAttachment,
        )

    async def download(self, table_id: ID, attachment_id: ID) -> bytes:
        return await self._transport.download(
            self._requests.request(
                "GET",
                f"/{_id(table_id)}/attachments/{_id(attachment_id)}/download",
                download=True,
            )
        )

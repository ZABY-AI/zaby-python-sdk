"""Installed SDK qualification against the mounted restricted-role table API."""

import asyncio
import json
import os
import time
from hashlib import sha256
from uuid import uuid4

from zaby_sdk import (
    AsyncZaby,
    BulkExport,
    BulkImport,
    TableFieldInput,
    ViewConfig,
    ViewFilter,
    Zaby,
)
from zaby_sdk.exceptions import ConflictError, PermissionDeniedError


def exercise() -> dict[str, str]:
    with Zaby() as client:
        slug = f"sdk-{uuid4().hex}"
        fields = [TableFieldInput(name="Title", field_type="text", required=True)]
        key = str(uuid4())
        table = client.tables.create(
            name="SDK tickets", slug=slug, fields=fields, idempotency_key=key
        )
        repeated = client.tables.create(
            name="SDK tickets", slug=slug, fields=fields, idempotency_key=key
        )
        assert repeated.id == table.id
        assert client.tables.base_context(table.id).generation is None
        field = table.fields[0]
        row_key = str(uuid4())
        row = client.tables.rows.create(
            table.id, {field.id: "initial"}, idempotency_key=row_key
        )
        assert (
            client.tables.rows.create(
                table.id, {field.id: "initial"}, idempotency_key=row_key
            ).id
            == row.id
        )
        updated = client.tables.rows.update(
            table.id, row.id, {field.id: "updated"}, expected_version=row.version
        )
        try:
            client.tables.rows.update(
                table.id, row.id, {field.id: "stale"}, expected_version=row.version
            )
        except ConflictError:
            pass
        else:
            raise AssertionError("Stale row update was accepted")
        page = client.tables.rows.list(
            table.id, limit=1, field_id=field.id, equals="updated"
        )
        assert page.rows == [updated]
        config = ViewConfig(
            name="Updated",
            filter=ViewFilter(field_id=field.id, op="eq", value="updated"),
        )
        view = client.tables.views.create(table.id, config)
        saved = client.tables.views.rows(table.id, view.id, view_version=view.version)
        assert saved.rows == [updated]
        client.tables.views.delete(table.id, view.id, expected_version=view.version)
        return {"table": str(table.id), "field": str(field.id), "row": str(row.id)}


def wait_job(client: Zaby, table_id, job_id):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        job = client.tables.bulk.get(table_id, job_id)
        if job.status not in {"queued", "running"}:
            return job
        time.sleep(0.1)
    raise AssertionError("Bulk worker did not finish")


def transfer_exercise() -> None:
    with Zaby() as client:
        table = client.tables.create(
            name="Transfers",
            slug=f"transfers-{uuid4().hex}",
            fields=[
                TableFieldInput(name="Name", field_type="text", required=True),
                TableFieldInput(name="File", field_type="attachment"),
            ],
        )
        field, attachment_field = table.fields
        data = (json.dumps({str(field.id): "imported"}) + "\nnot-json\n").encode()
        key = str(uuid4())
        upload = client.tables.bulk.create_upload(
            table.id,
            format="jsonl",
            size_bytes=len(data),
            sha256=sha256(data).hexdigest(),
            idempotency_key=key,
        )
        assert (
            client.tables.bulk.create_upload(
                table.id,
                format="jsonl",
                size_bytes=len(data),
                sha256=sha256(data).hexdigest(),
                idempotency_key=key,
            ).id
            == upload.id
        )
        upload = client.tables.bulk.put_upload(table.id, upload.id, data)
        upload = client.tables.bulk.commit_upload(table.id, upload.id)
        job = client.tables.bulk.import_rows(
            table.id, BulkImport(format="jsonl", upload_id=upload.id, atomic=False)
        )
        job = wait_job(client, table.id, job.id)
        assert (
            job.status == "completed_with_errors"
            and job.success_count == 1
            and job.failure_count == 1
        ), job
        assert client.tables.bulk.errors(table.id, job.id)
        rows = client.tables.rows.list(table.id).rows
        assert len(rows) == 1
        row = rows[0]
        payload = b"Zaby Python SDK attachment"
        attachment = client.tables.attachments.create_upload(
            table.id,
            row.id,
            attachment_field.id,
            filename="sdk.txt",
            content_type="text/plain",
            size_bytes=len(payload),
            sha256=sha256(payload).hexdigest(),
        )
        attachment = client.tables.attachments.put_upload(
            table.id, attachment.id, payload, content_type="text/plain"
        )
        attachment = client.tables.attachments.commit_upload(table.id, attachment.id)
        attachment = client.tables.attachments.attach(
            table.id,
            row.id,
            attachment_field.id,
            attachment.id,
            expected_row_version=row.version,
        )
        assert (
            attachment.scan_status == "clean"
            and client.tables.attachments.download(table.id, attachment.id) == payload
        )
        assert client.tables.attachments.list(table.id, row.id)[0].id == attachment.id
        row = client.tables.rows.get(table.id, row.id)
        client.tables.attachments.remove(
            table.id,
            row.id,
            attachment_field.id,
            attachment.id,
            expected_row_version=row.version,
        )
        export = client.tables.bulk.export_rows(table.id, BulkExport(format="jsonl"))
        export = wait_job(client, table.id, export.id)
        assert export.status == "completed", export
        assert b"imported" in client.tables.bulk.download(table.id, export.id)
        with Zaby(api_key=os.environ["SDK_TABLES_READ_KEY"]) as reader:
            assert reader.tables.get(table.id).id == table.id
            try:
                reader.tables.bulk.export_rows(table.id, BulkExport(format="jsonl"))
            except PermissionDeniedError:
                pass
            else:
                raise AssertionError("Read-only key exported a table")


async def async_exercise(results: dict[str, str]) -> None:
    async with AsyncZaby() as client:
        table = await client.tables.get(results["table"])
        assert table.id.hex == results["table"].replace("-", "")
        row = await client.tables.rows.get(table.id, results["row"])
        assert row.values[results["field"]] == "updated"
        temporary = await client.tables.rows.create(
            table.id, {results["field"]: "delete me"}
        )
        deleted = await client.tables.rows.delete(
            table.id, temporary.id, expected_version=temporary.version
        )
        assert deleted.id == temporary.id
        assert len((await client.tables.rows.list(table.id)).rows) == 1


if __name__ == "__main__":
    result = exercise()
    asyncio.run(async_exercise(result))
    transfer_exercise()
    print(json.dumps(result))

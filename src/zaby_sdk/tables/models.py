"""Models for authorized workspace table resources."""

from datetime import datetime
from uuid import UUID

from pydantic import Field, JsonValue, RootModel

from ..models import RequestModel, ResponseModel


class TableFieldInput(RequestModel):
    name: str
    field_type: str
    required: bool = False
    options: list[str] = Field(default_factory=list)
    unique: bool = False


class TableField(ResponseModel):
    id: UUID
    name: str
    field_type: str
    required: bool
    position: int
    status: str
    unique: bool = False
    options: list[str] = Field(default_factory=list)


class Table(ResponseModel):
    id: UUID
    workspace_id: UUID
    base_id: UUID | None = None
    name: str
    slug: str
    schema_version: int
    fields: list[TableField]


class TableBaseContext(ResponseModel):
    base_id: UUID | None = None
    generation: int | None = None


class TableCapacity(ResponseModel):
    table_id: UUID
    row_count: int
    row_limit: int
    configured_row_limit: int
    max_row_bytes: int


class WorkspaceTableLimits(ResponseModel):
    max_tables: int
    max_fields_per_table: int
    plan_rows_per_table: int


class FieldMigration(ResponseModel):
    id: UUID
    table_id: UUID
    field_id: UUID
    from_type: str
    to_type: str
    converted_rows: int
    schema_version: int


class Row(ResponseModel):
    id: UUID
    table_id: UUID
    values: dict[str, JsonValue]
    version: int


class RowPage(ResponseModel):
    rows: list[Row]
    next: UUID | None = None


class TableDeletion(ResponseModel):
    table_id: UUID
    status: str
    schema_version: int
    accepted_at: datetime
    finished_at: datetime | None = None
    last_attempt_at: datetime | None = None
    retry_at: datetime | None = None
    last_error: str | None = None
    removed_rows: int
    removed_links: int
    attempts: int


class _TableList(RootModel[list[Table]]):
    pass


class ViewFilter(RequestModel):
    field_id: UUID
    op: str
    value: JsonValue


class ViewSortField(RequestModel):
    field_id: UUID
    desc: bool = False


class ViewSort(ViewSortField):
    then: list[ViewSortField] = Field(default_factory=list)


class CompoundFilter(RequestModel):
    version: int = 1
    op: str
    clauses: list[ViewFilter]


class ViewConfig(RequestModel):
    name: str
    filter: ViewFilter | None = None
    filter_expr: CompoundFilter | None = None
    sort: ViewSort | None = None
    presentation: dict[str, JsonValue] | None = None


class View(ResponseModel):
    id: UUID
    table_id: UUID
    name: str
    version: int
    filter: ViewFilter | None = None
    filter_expr: CompoundFilter | None = None
    sort: ViewSort | None = None
    presentation: dict[str, JsonValue] = Field(default_factory=dict)


class _ViewList(RootModel[list[View]]):
    pass


class TableBulkUpload(ResponseModel):
    id: UUID
    status: str
    size_bytes: int
    sha256: str
    upload_path: str
    commit_path: str
    direct_upload: dict[str, JsonValue] | None = Field(default=None, repr=False)


class BulkJob(ResponseModel):
    id: UUID
    table_id: UUID
    operation: str
    format: str
    status: str
    checkpoint: int
    success_count: int
    failure_count: int
    errors: JsonValue
    cancel_requested: bool
    attempts: int
    format_manifest: JsonValue
    input_bytes: int | None = None
    output_bytes: int | None = None
    last_error: str | None = None


class BulkImport(RequestModel):
    format: str
    atomic: bool | None = None
    column_mapping: dict[str, UUID] | None = None
    data: str | None = None
    match_field_id: UUID | None = None
    mode: str | None = None
    upload_id: UUID | None = None


class BulkExport(RequestModel):
    format: str
    csv_formula_escape: bool | None = None
    include_row_metadata: bool | None = None
    view_id: UUID | None = None


class TableAttachment(ResponseModel):
    id: UUID
    table_id: UUID
    field_id: UUID
    row_id: UUID | None = None
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    status: str
    scan_status: str
    version: int
    upload_path: str
    commit_path: str | None = None
    download_path: str | None = None
    direct_upload: dict[str, JsonValue] | None = Field(default=None, repr=False)


class _AttachmentList(RootModel[list[TableAttachment]]):
    pass

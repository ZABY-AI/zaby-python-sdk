"""Knowledge catalog, exact uploads, durable ingestion runs and cited search."""

from __future__ import annotations

from datetime import datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import Field, JsonValue

from ._transport import AsyncTransport, Request, SyncTransport
from .models import Page, RequestModel, ResponseModel
from .resources import ID, _id, _Requests


class KnowledgeConfig(RequestModel):
    name: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    settings: dict[str, JsonValue] = Field(default_factory=dict)
    embedding_model: str | None = None


class KnowledgePermissions(ResponseModel):
    view: bool
    edit: bool
    manage: bool


class KnowledgeCrawlRun(ResponseModel):
    id: UUID
    source_id: UUID
    status: Literal["PENDING", "RUNNING", "SUCCEEDED", "FAILED"]
    discovered: int = 0
    accepted: int = 0
    excluded: int = 0
    indexed: int = 0
    failed: int = 0
    error_message: str | None = None


class GithubRepositoryConfig(RequestModel):
    owner: str = Field(min_length=1, max_length=100)
    repo: str = Field(min_length=1, max_length=100)
    ref: str = Field(default="main", min_length=1, max_length=256)
    root_path: str = Field(default="", max_length=1000)


class KnowledgeSource(ResponseModel):
    id: UUID
    connector_type: str
    display_name: str
    status: str
    last_crawl_run: KnowledgeCrawlRun | None = None
    auth_mode: str | None = None
    config_revision: int | None = None
    credential_binding_id: UUID | None = None


class KnowledgeBase(ResponseModel):
    id: UUID
    workspace_id: UUID
    name: str
    status: Literal["DRAFT", "ACTIVE", "PAUSED", "ARCHIVED"]
    revision: int
    effective_permissions: KnowledgePermissions
    sources: list[KnowledgeSource] = Field(default_factory=list)
    source: KnowledgeSource | None = None
    crawl_run: KnowledgeCrawlRun | None = None


class KnowledgeSources(ResponseModel):
    items: list[KnowledgeSource]


class KnowledgeUpload(ResponseModel):
    upload_id: UUID
    state: str
    upload_url: str
    expires_at: datetime
    max_bytes: int


class KnowledgeUploadState(ResponseModel):
    upload_id: UUID
    state: str


class KnowledgeDocument(ResponseModel):
    id: UUID
    knowledge_base_id: UUID
    title: str
    status: str
    engine_version_id: str | None = None
    checksum_sha256: str | None = None


class KnowledgeDocuments(ResponseModel):
    items: list[KnowledgeDocument]
    ingestion_available: bool
    retrieval_mode: str | None = None
    semantic_search_available: bool = False


class KnowledgeDocumentResult(ResponseModel):
    document: KnowledgeDocument


class KnowledgeIngestion(ResponseModel):
    id: UUID
    document_id: UUID
    status: Literal["PENDING", "RUNNING", "SUCCEEDED", "FAILED", "DEAD_LETTERED"]
    error_message: str | None = None
    stage: str | None = None
    retryable: bool | None = None


class KnowledgeIngestionResult(ResponseModel):
    ingestion: KnowledgeIngestion


class KnowledgeIngestions(ResponseModel):
    ingestions: list[KnowledgeIngestion]


class KnowledgeCompletedUpload(KnowledgeIngestionResult):
    document: KnowledgeDocument


class KnowledgeEvidence(ResponseModel):
    id: str
    document_id: UUID
    document_title: str
    source_id: str
    version_id: str
    locator: dict[str, JsonValue]
    excerpt: str
    citation_label: str
    score: float


class KnowledgeChunk(ResponseModel):
    id: str
    ordinal: int
    excerpt: str
    token_count: int
    section_path: list[str]
    revision: int
    citation_ids: list[str]


class KnowledgeChunkPage(ResponseModel):
    chunks: list[KnowledgeChunk]
    next_cursor: str | None = None
    available: bool


class KnowledgeCitation(ResponseModel):
    id: str
    chunk_id: str
    label: str
    excerpt: str
    evidence_type: str
    source_start: int
    source_end: int


class KnowledgeCitationPage(ResponseModel):
    citations: list[KnowledgeCitation]
    next_cursor: str | None = None
    available: bool


class KnowledgePreview(ResponseModel):
    status: str
    text: str | None = None
    truncated: bool | None = None
    notice: str | None = None


class KnowledgeCoverage(ResponseModel):
    complete: bool
    warnings: list[str] = Field(default_factory=list)


class KnowledgeSearchResult(ResponseModel):
    results: list[KnowledgeEvidence]
    coverage: KnowledgeCoverage
    semantic_search_available: bool = False


def _base(base_id: ID) -> str:
    return f"/knowledge-bases/{_id(base_id)}"


class Knowledge:
    def __init__(self, transport: SyncTransport, requests: _Requests):
        self._transport = transport
        self._requests = requests

    def list(
        self, *, search: str = "", cursor: ID | None = None, limit: int = 50
    ) -> Page[KnowledgeBase]:
        return self._transport.request(
            self._requests.get(
                "/knowledge-bases",
                search=search,
                cursor=_id(cursor) if cursor else None,
                limit=limit,
            ),
            Page[KnowledgeBase],
        )

    def create(
        self, config: KnowledgeConfig, *, idempotency_key: ID | None = None
    ) -> KnowledgeBase:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                "/knowledge-bases",
                config.model_dump(mode="json"),
                idempotency_key,
            ),
            KnowledgeBase,
        )

    def get(self, base_id: ID) -> KnowledgeBase:
        return self._transport.request(
            self._requests.get(_base(base_id)), KnowledgeBase
        )

    def update(
        self,
        base_id: ID,
        config: KnowledgeConfig,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        return self._transport.request(
            self._requests.mutate(
                "PUT",
                _base(base_id),
                {
                    **config.model_dump(mode="json"),
                    "expected_revision": expected_revision,
                },
                idempotency_key,
            ),
            KnowledgeBase,
        )

    def status(
        self,
        base_id: ID,
        status: Literal["DRAFT", "ACTIVE", "PAUSED", "ARCHIVED"],
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + "/status",
                {"status": status, "expected_revision": expected_revision},
                idempotency_key,
            ),
            KnowledgeBase,
        )

    def sources(self, base_id: ID) -> KnowledgeSources:
        return self._transport.request(
            self._requests.get(_base(base_id) + "/sources"), KnowledgeSources
        )

    def create_source(
        self,
        base_id: ID,
        display_name: str,
        *,
        expected_revision: int,
        connector: Literal["UPLOAD", "MANUAL", "WEB"] = "UPLOAD",
        root_url: str | None = None,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + "/sources",
                {
                    "display_name": display_name,
                    "connector_type": connector,
                    "expected_revision": expected_revision,
                    "config": {"root_url": root_url} if root_url else {},
                },
                idempotency_key,
            ),
            KnowledgeBase,
        )

    def configure_website(
        self,
        base_id: ID,
        source_id: ID,
        root_url: str,
        *,
        expected_revision: int,
        include_patterns: list[str] | None = None,
        exclude_patterns: list[str] | None = None,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        return self._transport.request(
            self._requests.mutate(
                "PATCH",
                _base(base_id) + f"/sources/{_id(source_id)}/crawl",
                {
                    "expected_revision": expected_revision,
                    "root_url": root_url,
                    "sync_mode": "MANUAL",
                    "include_patterns": include_patterns or [],
                    "exclude_patterns": exclude_patterns or [],
                },
                idempotency_key,
            ),
            KnowledgeBase,
        )

    def create_github_source(
        self,
        base_id: ID,
        display_name: str,
        config: GithubRepositoryConfig,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        """Create a repository source for a subsequent human-approved Vault binding."""
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + "/sources",
                {
                    "display_name": display_name,
                    "connector_type": "REPOSITORY",
                    "auth_mode": "VAULT",
                    "expected_revision": expected_revision,
                    "config": config.model_dump(mode="json"),
                },
                idempotency_key,
            ),
            KnowledgeBase,
        )

    def configure_github_source(
        self,
        base_id: ID,
        source_id: ID,
        config: GithubRepositoryConfig,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        """Change the source selection, requiring approval of a new Vault binding."""
        return self._transport.request(
            self._requests.mutate(
                "PATCH",
                _base(base_id) + f"/sources/{_id(source_id)}/github",
                {
                    "expected_revision": expected_revision,
                    "config": config.model_dump(mode="json"),
                },
                idempotency_key,
            ),
            KnowledgeBase,
        )

    def sync_source(
        self,
        base_id: ID,
        source_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        """Queue website sync. Observe the exact crawl through crawl_run() and ingestion separately."""
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + f"/sources/{_id(source_id)}/sync",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            KnowledgeBase,
        )

    def crawl_run(self, base_id: ID, source_id: ID, run_id: ID) -> KnowledgeCrawlRun:
        return self._transport.request(
            self._requests.get(
                _base(base_id) + f"/sources/{_id(source_id)}/crawl-runs/{_id(run_id)}"
            ),
            KnowledgeCrawlRun,
        )

    def archive_source(
        self,
        base_id: ID,
        source_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + f"/sources/{_id(source_id)}/archive",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            KnowledgeBase,
        )

    def create_upload(
        self,
        base_id: ID,
        filename: str,
        content: bytes,
        *,
        source_id: ID | None = None,
        content_type: str = "application/octet-stream",
        idempotency_key: ID | None = None,
    ) -> KnowledgeUpload:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + "/uploads",
                {
                    "filename": filename,
                    "size": len(content),
                    "checksum_sha256": sha256(content).hexdigest(),
                    "content_type": content_type,
                    "source_id": _id(source_id) if source_id else None,
                },
                idempotency_key,
            ),
            KnowledgeUpload,
        )

    def put_content(
        self, base_id: ID, upload_id: ID, content: bytes
    ) -> KnowledgeUploadState:
        return self._transport.request(
            Request(
                "PUT",
                "/developer/v1" + _base(base_id) + f"/uploads/{_id(upload_id)}/content",
                params={"workspace_id": self._requests.workspace_id},
                headers={"Content-Type": "application/octet-stream"},
                content=content,
            ),
            KnowledgeUploadState,
        )

    def complete_upload(
        self, base_id: ID, upload_id: ID, content: bytes
    ) -> KnowledgeCompletedUpload:
        return self._transport.request(
            Request(
                "POST",
                "/developer/v1"
                + _base(base_id)
                + f"/uploads/{_id(upload_id)}/complete",
                body={
                    "workspace_id": self._requests.workspace_id,
                    "checksum_sha256": sha256(content).hexdigest(),
                },
            ),
            KnowledgeCompletedUpload,
        )

    def upload(
        self,
        base_id: ID,
        filename: str,
        content: bytes,
        *,
        source_id: ID | None = None,
        content_type: str = "application/octet-stream",
        idempotency_key: ID | None = None,
    ) -> KnowledgeCompletedUpload:
        admission = self.create_upload(
            base_id,
            filename,
            content,
            source_id=source_id,
            content_type=content_type,
            idempotency_key=idempotency_key,
        )
        if admission.state == "ADMITTED":
            self.put_content(base_id, admission.upload_id, content)
        return self.complete_upload(base_id, admission.upload_id, content)

    def documents(self, base_id: ID) -> KnowledgeDocuments:
        return self._transport.request(
            self._requests.get(_base(base_id) + "/documents"), KnowledgeDocuments
        )

    def document(self, base_id: ID, document_id: ID) -> KnowledgeDocument:
        return self._transport.request(
            self._requests.get(_base(base_id) + f"/documents/{_id(document_id)}"),
            KnowledgeDocumentResult,
        ).document

    def document_status(
        self,
        base_id: ID,
        document_id: ID,
        status: Literal["READY", "EXCLUDED", "ARCHIVED"],
        *,
        idempotency_key: ID | None = None,
    ) -> KnowledgeDocument:
        result = self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + f"/documents/{_id(document_id)}/status",
                {"status": status},
                idempotency_key,
            ),
            KnowledgeDocumentResult,
        )
        return result.document

    def chunks(
        self,
        base_id: ID,
        document_id: ID,
        *,
        cursor: str | None = None,
        limit: int = 50,
    ) -> KnowledgeChunkPage:
        return self._transport.request(
            self._requests.get(
                _base(base_id) + f"/documents/{_id(document_id)}/chunks",
                cursor=cursor,
                limit=limit,
            ),
            KnowledgeChunkPage,
        )

    def citations(
        self,
        base_id: ID,
        document_id: ID,
        *,
        cursor: str | None = None,
        limit: int = 50,
    ) -> KnowledgeCitationPage:
        return self._transport.request(
            self._requests.get(
                _base(base_id) + f"/documents/{_id(document_id)}/citations",
                cursor=cursor,
                limit=limit,
            ),
            KnowledgeCitationPage,
        )

    def preview(self, base_id: ID, document_id: ID) -> KnowledgePreview:
        return self._transport.request(
            self._requests.get(
                _base(base_id) + f"/documents/{_id(document_id)}/preview"
            ),
            KnowledgePreview,
        )

    def ingestions(
        self,
        base_id: ID,
        *,
        document_id: ID | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> KnowledgeIngestions:
        return self._transport.request(
            self._requests.get(
                _base(base_id) + "/ingestions",
                document_id=_id(document_id) if document_id else None,
                status=status,
                limit=limit,
            ),
            KnowledgeIngestions,
        )

    def ingestion(self, base_id: ID, run_id: ID) -> KnowledgeIngestion:
        return self._transport.request(
            self._requests.get(_base(base_id) + f"/ingestions/{_id(run_id)}"),
            KnowledgeIngestionResult,
        ).ingestion

    def reingest(
        self, base_id: ID, document_id: ID, *, idempotency_key: ID | None = None
    ) -> KnowledgeIngestion:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + f"/documents/{_id(document_id)}/ingestions",
                {},
                idempotency_key,
            ),
            KnowledgeIngestionResult,
        ).ingestion

    def retry(
        self, base_id: ID, run_id: ID, *, idempotency_key: ID | None = None
    ) -> KnowledgeIngestion:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + f"/ingestions/{_id(run_id)}/retry",
                {},
                idempotency_key,
            ),
            KnowledgeIngestionResult,
        ).ingestion

    def search(
        self,
        base_id: ID,
        query: str,
        *,
        document_ids: list[ID] | None = None,
        limit: int = 8,
    ) -> KnowledgeSearchResult:
        return self._transport.request(
            Request(
                "POST",
                "/developer/v1" + _base(base_id) + "/search",
                body={
                    "workspace_id": self._requests.workspace_id,
                    "query": query,
                    "document_ids": [_id(doc) for doc in document_ids or []],
                    "limit": limit,
                },
            ),
            KnowledgeSearchResult,
        )


class AsyncKnowledge:
    def __init__(self, transport: AsyncTransport, requests: _Requests):
        self._transport = transport
        self._requests = requests

    async def list(
        self, *, search: str = "", cursor: ID | None = None, limit: int = 50
    ) -> Page[KnowledgeBase]:
        return await self._transport.request(
            self._requests.get(
                "/knowledge-bases",
                search=search,
                cursor=_id(cursor) if cursor else None,
                limit=limit,
            ),
            Page[KnowledgeBase],
        )

    async def create(
        self, config: KnowledgeConfig, *, idempotency_key: ID | None = None
    ) -> KnowledgeBase:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                "/knowledge-bases",
                config.model_dump(mode="json"),
                idempotency_key,
            ),
            KnowledgeBase,
        )

    async def get(self, base_id: ID) -> KnowledgeBase:
        return await self._transport.request(
            self._requests.get(_base(base_id)), KnowledgeBase
        )

    async def update(
        self,
        base_id: ID,
        config: KnowledgeConfig,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        return await self._transport.request(
            self._requests.mutate(
                "PUT",
                _base(base_id),
                {
                    **config.model_dump(mode="json"),
                    "expected_revision": expected_revision,
                },
                idempotency_key,
            ),
            KnowledgeBase,
        )

    async def status(
        self,
        base_id: ID,
        status: Literal["DRAFT", "ACTIVE", "PAUSED", "ARCHIVED"],
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + "/status",
                {"status": status, "expected_revision": expected_revision},
                idempotency_key,
            ),
            KnowledgeBase,
        )

    async def sources(self, base_id: ID) -> KnowledgeSources:
        return await self._transport.request(
            self._requests.get(_base(base_id) + "/sources"), KnowledgeSources
        )

    async def create_source(
        self,
        base_id: ID,
        display_name: str,
        *,
        expected_revision: int,
        connector: Literal["UPLOAD", "MANUAL", "WEB"] = "UPLOAD",
        root_url: str | None = None,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + "/sources",
                {
                    "display_name": display_name,
                    "connector_type": connector,
                    "expected_revision": expected_revision,
                    "config": {"root_url": root_url} if root_url else {},
                },
                idempotency_key,
            ),
            KnowledgeBase,
        )

    async def configure_website(
        self,
        base_id: ID,
        source_id: ID,
        root_url: str,
        *,
        expected_revision: int,
        include_patterns: list[str] | None = None,
        exclude_patterns: list[str] | None = None,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        return await self._transport.request(
            self._requests.mutate(
                "PATCH",
                _base(base_id) + f"/sources/{_id(source_id)}/crawl",
                {
                    "expected_revision": expected_revision,
                    "root_url": root_url,
                    "sync_mode": "MANUAL",
                    "include_patterns": include_patterns or [],
                    "exclude_patterns": exclude_patterns or [],
                },
                idempotency_key,
            ),
            KnowledgeBase,
        )

    async def create_github_source(
        self,
        base_id: ID,
        display_name: str,
        config: GithubRepositoryConfig,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        """Create a repository source for a subsequent human-approved Vault binding."""
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + "/sources",
                {
                    "display_name": display_name,
                    "connector_type": "REPOSITORY",
                    "auth_mode": "VAULT",
                    "expected_revision": expected_revision,
                    "config": config.model_dump(mode="json"),
                },
                idempotency_key,
            ),
            KnowledgeBase,
        )

    async def configure_github_source(
        self,
        base_id: ID,
        source_id: ID,
        config: GithubRepositoryConfig,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        """Change the source selection, requiring approval of a new Vault binding."""
        return await self._transport.request(
            self._requests.mutate(
                "PATCH",
                _base(base_id) + f"/sources/{_id(source_id)}/github",
                {
                    "expected_revision": expected_revision,
                    "config": config.model_dump(mode="json"),
                },
                idempotency_key,
            ),
            KnowledgeBase,
        )

    async def sync_source(
        self,
        base_id: ID,
        source_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        """Queue website sync. Observe the exact crawl through crawl_run() and ingestion separately."""
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + f"/sources/{_id(source_id)}/sync",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            KnowledgeBase,
        )

    async def crawl_run(
        self, base_id: ID, source_id: ID, run_id: ID
    ) -> KnowledgeCrawlRun:
        return await self._transport.request(
            self._requests.get(
                _base(base_id) + f"/sources/{_id(source_id)}/crawl-runs/{_id(run_id)}"
            ),
            KnowledgeCrawlRun,
        )

    async def archive_source(
        self,
        base_id: ID,
        source_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> KnowledgeBase:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + f"/sources/{_id(source_id)}/archive",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            KnowledgeBase,
        )

    async def create_upload(
        self,
        base_id: ID,
        filename: str,
        content: bytes,
        *,
        source_id: ID | None = None,
        content_type: str = "application/octet-stream",
        idempotency_key: ID | None = None,
    ) -> KnowledgeUpload:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + "/uploads",
                {
                    "filename": filename,
                    "size": len(content),
                    "checksum_sha256": sha256(content).hexdigest(),
                    "content_type": content_type,
                    "source_id": _id(source_id) if source_id else None,
                },
                idempotency_key,
            ),
            KnowledgeUpload,
        )

    async def put_content(
        self, base_id: ID, upload_id: ID, content: bytes
    ) -> KnowledgeUploadState:
        return await self._transport.request(
            Request(
                "PUT",
                "/developer/v1" + _base(base_id) + f"/uploads/{_id(upload_id)}/content",
                params={"workspace_id": self._requests.workspace_id},
                headers={"Content-Type": "application/octet-stream"},
                content=content,
            ),
            KnowledgeUploadState,
        )

    async def complete_upload(
        self, base_id: ID, upload_id: ID, content: bytes
    ) -> KnowledgeCompletedUpload:
        return await self._transport.request(
            Request(
                "POST",
                "/developer/v1"
                + _base(base_id)
                + f"/uploads/{_id(upload_id)}/complete",
                body={
                    "workspace_id": self._requests.workspace_id,
                    "checksum_sha256": sha256(content).hexdigest(),
                },
            ),
            KnowledgeCompletedUpload,
        )

    async def upload(
        self,
        base_id: ID,
        filename: str,
        content: bytes,
        *,
        source_id: ID | None = None,
        content_type: str = "application/octet-stream",
        idempotency_key: ID | None = None,
    ) -> KnowledgeCompletedUpload:
        admission = await self.create_upload(
            base_id,
            filename,
            content,
            source_id=source_id,
            content_type=content_type,
            idempotency_key=idempotency_key,
        )
        if admission.state == "ADMITTED":
            await self.put_content(base_id, admission.upload_id, content)
        return await self.complete_upload(base_id, admission.upload_id, content)

    async def documents(self, base_id: ID) -> KnowledgeDocuments:
        return await self._transport.request(
            self._requests.get(_base(base_id) + "/documents"), KnowledgeDocuments
        )

    async def document(self, base_id: ID, document_id: ID) -> KnowledgeDocument:
        return (
            await self._transport.request(
                self._requests.get(_base(base_id) + f"/documents/{_id(document_id)}"),
                KnowledgeDocumentResult,
            )
        ).document

    async def document_status(
        self,
        base_id: ID,
        document_id: ID,
        status: Literal["READY", "EXCLUDED", "ARCHIVED"],
        *,
        idempotency_key: ID | None = None,
    ) -> KnowledgeDocument:
        result = await self._transport.request(
            self._requests.mutate(
                "POST",
                _base(base_id) + f"/documents/{_id(document_id)}/status",
                {"status": status},
                idempotency_key,
            ),
            KnowledgeDocumentResult,
        )
        return result.document

    async def chunks(
        self,
        base_id: ID,
        document_id: ID,
        *,
        cursor: str | None = None,
        limit: int = 50,
    ) -> KnowledgeChunkPage:
        return await self._transport.request(
            self._requests.get(
                _base(base_id) + f"/documents/{_id(document_id)}/chunks",
                cursor=cursor,
                limit=limit,
            ),
            KnowledgeChunkPage,
        )

    async def citations(
        self,
        base_id: ID,
        document_id: ID,
        *,
        cursor: str | None = None,
        limit: int = 50,
    ) -> KnowledgeCitationPage:
        return await self._transport.request(
            self._requests.get(
                _base(base_id) + f"/documents/{_id(document_id)}/citations",
                cursor=cursor,
                limit=limit,
            ),
            KnowledgeCitationPage,
        )

    async def preview(self, base_id: ID, document_id: ID) -> KnowledgePreview:
        return await self._transport.request(
            self._requests.get(
                _base(base_id) + f"/documents/{_id(document_id)}/preview"
            ),
            KnowledgePreview,
        )

    async def ingestions(
        self,
        base_id: ID,
        *,
        document_id: ID | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> KnowledgeIngestions:
        return await self._transport.request(
            self._requests.get(
                _base(base_id) + "/ingestions",
                document_id=_id(document_id) if document_id else None,
                status=status,
                limit=limit,
            ),
            KnowledgeIngestions,
        )

    async def ingestion(self, base_id: ID, run_id: ID) -> KnowledgeIngestion:
        return (
            await self._transport.request(
                self._requests.get(_base(base_id) + f"/ingestions/{_id(run_id)}"),
                KnowledgeIngestionResult,
            )
        ).ingestion

    async def reingest(
        self, base_id: ID, document_id: ID, *, idempotency_key: ID | None = None
    ) -> KnowledgeIngestion:
        return (
            await self._transport.request(
                self._requests.mutate(
                    "POST",
                    _base(base_id) + f"/documents/{_id(document_id)}/ingestions",
                    {},
                    idempotency_key,
                ),
                KnowledgeIngestionResult,
            )
        ).ingestion

    async def retry(
        self, base_id: ID, run_id: ID, *, idempotency_key: ID | None = None
    ) -> KnowledgeIngestion:
        return (
            await self._transport.request(
                self._requests.mutate(
                    "POST",
                    _base(base_id) + f"/ingestions/{_id(run_id)}/retry",
                    {},
                    idempotency_key,
                ),
                KnowledgeIngestionResult,
            )
        ).ingestion

    async def search(
        self,
        base_id: ID,
        query: str,
        *,
        document_ids: list[ID] | None = None,
        limit: int = 8,
    ) -> KnowledgeSearchResult:
        return await self._transport.request(
            Request(
                "POST",
                "/developer/v1" + _base(base_id) + "/search",
                body={
                    "workspace_id": self._requests.workspace_id,
                    "query": query,
                    "document_ids": [_id(doc) for doc in document_ids or []],
                    "limit": limit,
                },
            ),
            KnowledgeSearchResult,
        )

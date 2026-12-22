"""Private, machine-authorized skill drafts, bundles and immutable versions."""

from __future__ import annotations

from base64 import b64encode
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, JsonValue

from ._transport import AsyncTransport, Request, SyncTransport
from .models import Page, RequestModel, ResponseModel
from .resources import ID, _id, _Requests

SkillStatus = Literal["DRAFT", "ACTIVE", "PAUSED", "ARCHIVED"]


class SkillConfig(RequestModel):
    name: str
    slug: str
    description: str = ""
    category: str = ""
    tags: list[str] = Field(default_factory=list)
    frontmatter: dict[str, JsonValue] = Field(default_factory=dict)
    metadata: dict[str, JsonValue] = Field(default_factory=dict)
    visibility: Literal["PRIVATE"] = "PRIVATE"


class SkillPermissions(ResponseModel):
    view: bool
    edit: bool
    manage: bool


class Skill(ResponseModel):
    id: UUID
    organization_id: UUID
    workspace_id: UUID
    creator_id: UUID
    name: str
    slug: str
    status: SkillStatus
    visibility: str
    revision: int
    effective_permissions: SkillPermissions
    description: str = ""
    category: str = ""
    tags: list[str] = Field(default_factory=list)
    published_version_id: UUID | None = None
    draft_version_id: UUID | None = None
    bundle_digest: str | None = None


class SkillVersion(ResponseModel):
    id: UUID
    skill_id: UUID
    status: Literal["DRAFT", "PUBLISHED"]
    revision: int
    bundle_digest: str
    root_checksum: str
    created_at: datetime | None = None
    published_at: datetime | None = None
    validation: dict[str, JsonValue] | None = None


class SkillFileInput(RequestModel):
    path: str
    kind: str
    mime_type: str = ""
    content_text: str | None = None
    content_base64: str | None = None

    @classmethod
    def from_bytes(
        cls,
        path: str,
        content: bytes,
        *,
        kind: str = "ASSET",
        mime_type: str = "application/octet-stream",
    ) -> SkillFileInput:
        return cls(
            path=path,
            kind=kind,
            mime_type=mime_type,
            content_base64=b64encode(content).decode("ascii"),
        )


class SkillFile(ResponseModel):
    path: str
    kind: str
    mime_type: str
    encoding: str
    content_text: str | None = None
    content_base64: str | None = None
    size_bytes: int
    checksum: str


class SkillFiles(ResponseModel):
    version_id: UUID
    files: list[SkillFile]


class SkillValidationIssue(ResponseModel):
    severity: Literal["error", "warning"]
    code: str
    path: str
    message: str


class SkillValidation(ResponseModel):
    valid: bool
    required_passed: bool
    validator: str
    bundle_digest: str
    checksum: str
    issues: list[SkillValidationIssue]


def _skill(skill_id: ID) -> str:
    return f"/skills/{_id(skill_id)}"


def _validation(
    requests: _Requests, skill_id: ID, version_id: ID, revision: int
) -> Request:
    return Request(
        "POST",
        "/developer/v1" + _skill(skill_id) + "/validate",
        body={
            "workspace_id": requests.workspace_id,
            "version_id": _id(version_id),
            "expected_revision": revision,
        },
    )


class Skills:
    def __init__(self, transport: SyncTransport, requests: _Requests):
        self._transport = transport
        self._requests = requests

    def list(
        self, *, search: str = "", cursor: ID | None = None, limit: int = 50
    ) -> Page[Skill]:
        return self._transport.request(
            self._requests.get(
                "/skills",
                search=search,
                cursor=_id(cursor) if cursor is not None else None,
                limit=limit,
            ),
            Page[Skill],
        )

    def get(self, skill_id: ID) -> Skill:
        return self._transport.request(self._requests.get(_skill(skill_id)), Skill)

    def create(
        self, config: SkillConfig, *, idempotency_key: ID | None = None
    ) -> Skill:
        return self._transport.request(
            self._requests.mutate(
                "POST", "/skills", config.model_dump(mode="json"), idempotency_key
            ),
            Skill,
        )

    def status(
        self,
        skill_id: ID,
        status: SkillStatus,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _skill(skill_id) + "/status",
                {"status": status, "expected_revision": expected_revision},
                idempotency_key,
            ),
            Skill,
        )

    def draft(
        self,
        skill_id: ID,
        *,
        expected_revision: int,
        source_version_id: ID | None = None,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _skill(skill_id) + "/drafts",
                {
                    "expected_revision": expected_revision,
                    "source_version_id": _id(source_version_id)
                    if source_version_id is not None
                    else None,
                },
                idempotency_key,
            ),
            Skill,
        )

    def files(self, skill_id: ID, *, version_id: ID | None = None) -> SkillFiles:
        return self._transport.request(
            self._requests.get(
                _skill(skill_id) + "/files",
                version_id=_id(version_id) if version_id is not None else None,
            ),
            SkillFiles,
        )

    def save_file(
        self,
        skill_id: ID,
        version_id: ID,
        file: SkillFileInput,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return self._transport.request(
            self._requests.mutate(
                "PUT",
                _skill(skill_id) + "/files",
                {
                    **file.model_dump(mode="json"),
                    "expected_revision": expected_revision,
                    "version_id": _id(version_id),
                },
                idempotency_key,
            ),
            Skill,
        )

    def delete_file(
        self,
        skill_id: ID,
        version_id: ID,
        path: str,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _skill(skill_id) + "/files/delete",
                {
                    "path": path,
                    "expected_revision": expected_revision,
                    "version_id": _id(version_id),
                },
                idempotency_key,
            ),
            Skill,
        )

    def folder(
        self,
        skill_id: ID,
        version_id: ID,
        path: str,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _skill(skill_id) + "/folders",
                {
                    "path": path,
                    "expected_revision": expected_revision,
                    "version_id": _id(version_id),
                },
                idempotency_key,
            ),
            Skill,
        )

    def validate(
        self, skill_id: ID, version_id: ID, *, expected_revision: int
    ) -> SkillValidation:
        return self._transport.request(
            _validation(self._requests, skill_id, version_id, expected_revision),
            SkillValidation,
        )

    def publish(
        self,
        skill_id: ID,
        version_id: ID,
        validation: SkillValidation,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _skill(skill_id) + f"/versions/{_id(version_id)}/publish",
                {
                    "expected_revision": expected_revision,
                    "bundle_digest": validation.bundle_digest,
                    "validation_checksum": validation.checksum,
                    "confirmed": True,
                },
                idempotency_key,
            ),
            Skill,
        )

    def versions(
        self, skill_id: ID, *, cursor: ID | None = None, limit: int = 50
    ) -> Page[SkillVersion]:
        return self._transport.request(
            self._requests.get(
                _skill(skill_id) + "/versions",
                cursor=_id(cursor) if cursor is not None else None,
                limit=limit,
            ),
            Page[SkillVersion],
        )

    def version(self, skill_id: ID, version_id: ID) -> SkillVersion:
        return self._transport.request(
            self._requests.get(_skill(skill_id) + f"/versions/{_id(version_id)}"),
            SkillVersion,
        )


class AsyncSkills:
    def __init__(self, transport: AsyncTransport, requests: _Requests):
        self._transport = transport
        self._requests = requests

    async def list(
        self, *, search: str = "", cursor: ID | None = None, limit: int = 50
    ) -> Page[Skill]:
        return await self._transport.request(
            self._requests.get(
                "/skills",
                search=search,
                cursor=_id(cursor) if cursor is not None else None,
                limit=limit,
            ),
            Page[Skill],
        )

    async def get(self, skill_id: ID) -> Skill:
        return await self._transport.request(
            self._requests.get(_skill(skill_id)), Skill
        )

    async def create(
        self, config: SkillConfig, *, idempotency_key: ID | None = None
    ) -> Skill:
        return await self._transport.request(
            self._requests.mutate(
                "POST", "/skills", config.model_dump(mode="json"), idempotency_key
            ),
            Skill,
        )

    async def status(
        self,
        skill_id: ID,
        status: SkillStatus,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _skill(skill_id) + "/status",
                {"status": status, "expected_revision": expected_revision},
                idempotency_key,
            ),
            Skill,
        )

    async def draft(
        self,
        skill_id: ID,
        *,
        expected_revision: int,
        source_version_id: ID | None = None,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _skill(skill_id) + "/drafts",
                {
                    "expected_revision": expected_revision,
                    "source_version_id": _id(source_version_id)
                    if source_version_id is not None
                    else None,
                },
                idempotency_key,
            ),
            Skill,
        )

    async def files(self, skill_id: ID, *, version_id: ID | None = None) -> SkillFiles:
        return await self._transport.request(
            self._requests.get(
                _skill(skill_id) + "/files",
                version_id=_id(version_id) if version_id is not None else None,
            ),
            SkillFiles,
        )

    async def save_file(
        self,
        skill_id: ID,
        version_id: ID,
        file: SkillFileInput,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return await self._transport.request(
            self._requests.mutate(
                "PUT",
                _skill(skill_id) + "/files",
                {
                    **file.model_dump(mode="json"),
                    "expected_revision": expected_revision,
                    "version_id": _id(version_id),
                },
                idempotency_key,
            ),
            Skill,
        )

    async def delete_file(
        self,
        skill_id: ID,
        version_id: ID,
        path: str,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _skill(skill_id) + "/files/delete",
                {
                    "path": path,
                    "expected_revision": expected_revision,
                    "version_id": _id(version_id),
                },
                idempotency_key,
            ),
            Skill,
        )

    async def folder(
        self,
        skill_id: ID,
        version_id: ID,
        path: str,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _skill(skill_id) + "/folders",
                {
                    "path": path,
                    "expected_revision": expected_revision,
                    "version_id": _id(version_id),
                },
                idempotency_key,
            ),
            Skill,
        )

    async def validate(
        self, skill_id: ID, version_id: ID, *, expected_revision: int
    ) -> SkillValidation:
        return await self._transport.request(
            _validation(self._requests, skill_id, version_id, expected_revision),
            SkillValidation,
        )

    async def publish(
        self,
        skill_id: ID,
        version_id: ID,
        validation: SkillValidation,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Skill:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _skill(skill_id) + f"/versions/{_id(version_id)}/publish",
                {
                    "expected_revision": expected_revision,
                    "bundle_digest": validation.bundle_digest,
                    "validation_checksum": validation.checksum,
                    "confirmed": True,
                },
                idempotency_key,
            ),
            Skill,
        )

    async def versions(
        self, skill_id: ID, *, cursor: ID | None = None, limit: int = 50
    ) -> Page[SkillVersion]:
        return await self._transport.request(
            self._requests.get(
                _skill(skill_id) + "/versions",
                cursor=_id(cursor) if cursor is not None else None,
                limit=limit,
            ),
            Page[SkillVersion],
        )

    async def version(self, skill_id: ID, version_id: ID) -> SkillVersion:
        return await self._transport.request(
            self._requests.get(_skill(skill_id) + f"/versions/{_id(version_id)}"),
            SkillVersion,
        )

"""Typed public developer API models."""

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .exceptions import AgentValidationError, RunStateError, ZabyError
from .generated_images import GeneratedImage

Environment = Literal["development", "staging", "production"]
Visibility = Literal["PRIVATE", "TENANT_SHARED"]
ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]
T = TypeVar("T")


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResponseModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class Page(ResponseModel, Generic[T]):
    items: list[T]
    next_cursor: str | int | None = None


class ExecutionConfig(RequestModel):
    model_profile: str = "gpa-text"
    reasoning_effort: ReasoningEffort | None = None
    max_output_tokens: int = Field(default=4096, ge=1, le=65536)
    max_turn_seconds: int = Field(default=120, ge=1, le=300)
    max_task_units: int = Field(default=100, ge=1, le=1_000_000)


class Attachment(RequestModel):
    id: UUID
    name: str = Field(min_length=1, max_length=180)


class BaseAttachment(Attachment):
    """Named Base with read or record-edit authority and exact table/field selections."""

    access: Literal["READ", "EDIT"] = "READ"
    table_ids: list[UUID] | None = None
    field_ids: list[UUID] | None = None


class Attachments(RequestModel):
    """Machine-qualified selections. An explicit empty list removes a family."""

    skills: list[Attachment] | None = None
    knowledge: list[Attachment] | None = None
    mcp: list[Attachment] | None = None
    bases: list[BaseAttachment] | None = None


class AgentConfig(RequestModel):
    name: str = Field(min_length=1)
    slug: str | None = None
    description: str = ""
    avatar_url: str | None = None
    visibility: Visibility = "PRIVATE"
    instructions: str = ""
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig)
    attachments: Attachments | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    def draft_payload(self, *, creating: bool) -> dict[str, Any]:
        payload = self.model_dump(mode="json", exclude={"attachments"})
        if not creating or self.slug is None:
            payload.pop("slug", None)
        payload["execution"] = self.execution.model_dump(mode="json", exclude_none=True)
        if self.attachments is not None:
            existing = payload["metadata"].get("desktop_attachments", {})
            if not isinstance(existing, dict):
                raise ZabyError("Existing attachment metadata must be an object")
            payload["metadata"]["desktop_attachments"] = {
                **existing,
                **self.attachments.model_dump(mode="json", exclude_none=True),
            }
        return payload


class AgentPermissions(ResponseModel):
    view: bool
    edit: bool
    manage: bool


class Agent(ResponseModel):
    id: UUID
    organization_id: UUID
    workspace_id: UUID
    creator_id: UUID
    slug: str
    name: str
    status: str
    visibility: Visibility
    revision: int
    version_count: int
    effective_permissions: AgentPermissions
    collaborators: list[dict[str, Any]]
    description: str = ""
    avatar_url: str | None = None
    instructions: str | None = None
    execution: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None
    published_version: str | None = None
    published_configuration: dict[str, Any] | None = None
    deployment_id: UUID | None = None
    deployment: dict[str, Any] | None = None
    has_unpublished_changes: bool | None = None

    def draft_config(self) -> AgentConfig:
        if self.instructions is None or self.execution is None or self.metadata is None:
            raise ZabyError("Draft fields require the current agents.write grant")
        return AgentConfig(
            name=self.name,
            description=self.description,
            avatar_url=self.avatar_url,
            visibility=self.visibility,
            instructions=self.instructions,
            execution=ExecutionConfig.model_validate(self.execution),
            metadata=self.metadata,
        )


class Readiness(ResponseModel):
    can_publish: bool
    can_deploy: bool
    has_unpublished_changes: bool
    published_version: str | None = None
    deployed_version: str | None = None


class ValidationResult(ResponseModel):
    checked_revision: int
    errors: list[str]
    warnings: list[str]
    readiness: Readiness

    def raise_for_errors(self) -> None:
        if self.errors:
            raise AgentValidationError(self.errors)


class AgentVersion(ResponseModel):
    agent_id: UUID
    version: str
    configuration: dict[str, Any]
    created_at: datetime
    enabled: bool
    agent_revision: int


class Deployment(ResponseModel):
    id: UUID
    agent_id: UUID
    version: str
    enabled: bool
    current_target: bool
    environment: Environment
    allowed_origins: list[str]
    rate_limit_per_minute: int
    created_at: datetime
    agent_status: str
    version_enabled: bool
    key_worker_readiness: str
    worker_verified_at: datetime | None
    agent_revision: int | None = None


class ModelProfile(ResponseModel):
    id: str
    max_output_tokens: int
    function_tools: bool
    image_input: bool
    reasoning_efforts: list[str]
    qualified_until: datetime


class ModelProfilePage(ResponseModel):
    items: list[ModelProfile]


class Usage(ResponseModel):
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    reasoning_output_tokens: int

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class Run(ResponseModel):
    generated_images: tuple[GeneratedImage, ...] = ()
    id: UUID
    agent_id: UUID
    version: str
    status: str
    deployment_id: UUID | None = None
    draft_revision: int | None = None
    revision: int | None = None
    active_turn: str | None = None
    sequence: int | None = None
    final_sequence: int | None = None
    pending_approval: bool = False
    output: str | None = None
    usage: Usage | None = None

    @property
    def text(self) -> str | None:
        return self.output

    @property
    def terminal(self) -> bool:
        return self.status in {"completed", "failed", "cancelled"}

    def raise_for_failure(self) -> None:
        if self.status != "completed":
            raise RunStateError(self.status)


class RunEvent(ResponseModel):
    sequence: int
    kind: str


class RunEventPage(ResponseModel):
    items: list[RunEvent]
    next_cursor: int


class CommandReceipt(ResponseModel):
    run_id: UUID
    command_id: UUID
    outcome: str


class Pause(RequestModel):
    kind: Literal["pause"] = "pause"
    expected_revision: int = Field(ge=0)


class Resume(RequestModel):
    kind: Literal["resume"] = "resume"
    expected_revision: int = Field(ge=0)


class Steer(RequestModel):
    kind: Literal["steer"] = "steer"
    expected_revision: int = Field(ge=0)
    expected_turn: str = Field(min_length=1)
    text: str = Field(min_length=1, max_length=32768)


RunControl = Pause | Resume | Steer


class LegacyModel(ResponseModel):
    id: str
    object: str
    created: int
    owned_by: str


class LegacyModelPage(ResponseModel):
    object: str
    data: list[LegacyModel]


class ChatCompletion(ResponseModel):
    id: str
    model: str
    choices: list[dict[str, Any]]
    usage: dict[str, Any] | None = None

    @property
    def text(self) -> str | None:
        if not self.choices:
            return None
        content = self.choices[0].get("message", {}).get("content")
        return content if isinstance(content, str) else None


class ChatChunk(ResponseModel):
    id: str
    model: str
    choices: list[dict[str, Any]]
    usage: dict[str, Any] | None = None

    @property
    def text(self) -> str:
        if not self.choices:
            return ""
        content = self.choices[0].get("delta", {}).get("content")
        return content if isinstance(content, str) else ""

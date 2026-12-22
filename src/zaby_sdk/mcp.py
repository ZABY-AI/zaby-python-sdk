"""Named MCP installation management and live, no-auth catalog discovery."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, JsonValue

from ._transport import AsyncTransport, SyncTransport
from .models import RequestModel, ResponseModel
from .resources import ID, _id, _Requests


class McpConfig(RequestModel):
    endpoint: str
    profile: str = "streamable-http-2025-11-25-v1"


class McpInstallation(ResponseModel):
    id: UUID
    organization_id: UUID
    revision: int
    status: Literal["active", "suspended", "revoked", "archived", "deleted"]
    profile: str
    endpoint: str
    authentication_mode: str
    catalog_id: UUID | None
    discovery_valid: bool
    created_at: datetime
    updated_at: datetime


class McpCursor(ResponseModel):
    created_at: datetime
    id: UUID


class McpInstallationPage(ResponseModel):
    items: list[McpInstallation]
    next_cursor: McpCursor | None


class McpTool(ResponseModel):
    id: UUID
    name: str
    input_schema: dict[str, JsonValue]
    output_schema: dict[str, JsonValue] | None = None
    schema_digest: str
    annotations: dict[str, JsonValue] | None = None


class McpRejectedTool(ResponseModel):
    name: str
    reason: str


class McpCatalog(ResponseModel):
    id: UUID
    installation_id: UUID
    installation_revision: int
    profile: str
    protocol: str
    digest: str
    tools: list[McpTool]
    rejected_tools: list[McpRejectedTool] = Field(default_factory=list)


class McpPolicy(RequestModel):
    tool_id: UUID
    catalog_id: UUID
    revision: int
    enabled: bool = False
    approval_required: bool = True
    playground_read_only: bool = False
    max_request_bytes: int = 16384
    max_result_bytes: int = 60000
    timeout_ms: int = 60000


class McpPolicies(ResponseModel):
    installation_id: UUID
    installation_revision: int
    catalog_id: UUID
    policies: list[McpPolicy]


class McpHealth(ResponseModel):
    observation_id: UUID
    observed_at: datetime
    latency_ms: int
    protocol: str
    profile: str
    outcome: Literal["observed", "unavailable", "unknown"]


def _installation(installation_id: ID) -> str:
    return f"/mcp/installations/{_id(installation_id)}"


class Mcp:
    def __init__(self, transport: SyncTransport, requests: _Requests):
        self._transport = transport
        self._requests = requests

    def list(
        self, *, cursor: McpCursor | None = None, limit: int = 50
    ) -> McpInstallationPage:
        return self._transport.request(
            self._requests.get(
                "/mcp/installations",
                after_created_at=cursor.created_at.isoformat() if cursor else None,
                after_id=str(cursor.id) if cursor else None,
                limit=limit,
            ),
            McpInstallationPage,
        )

    def register(
        self, config: McpConfig, *, idempotency_key: ID | None = None
    ) -> McpInstallation:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                "/mcp/installations",
                config.model_dump(mode="json"),
                idempotency_key,
            ),
            McpInstallation,
        )

    def get(self, installation_id: ID) -> McpInstallation:
        return self._transport.request(
            self._requests.get(_installation(installation_id)), McpInstallation
        )

    def update(
        self,
        installation_id: ID,
        config: McpConfig,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpInstallation:
        return self._transport.request(
            self._requests.mutate(
                "PATCH",
                _installation(installation_id),
                {
                    **config.model_dump(mode="json"),
                    "expected_revision": expected_revision,
                },
                idempotency_key,
            ),
            McpInstallation,
        )

    def archive(
        self,
        installation_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpInstallation:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _installation(installation_id) + "/archive",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            McpInstallation,
        )

    def resume(
        self,
        installation_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpInstallation:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _installation(installation_id) + "/resume",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            McpInstallation,
        )

    def delete(
        self,
        installation_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpInstallation:
        return self._transport.request(
            self._requests.mutate(
                "DELETE",
                _installation(installation_id),
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            McpInstallation,
        )

    def discover(
        self,
        installation_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpCatalog:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _installation(installation_id) + "/discover-tools",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            McpCatalog,
        )

    def catalog(self, installation_id: ID) -> McpCatalog:
        return self._transport.request(
            self._requests.get(_installation(installation_id) + "/tools"), McpCatalog
        )

    def health(
        self,
        installation_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpHealth:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                _installation(installation_id) + "/health-check",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            McpHealth,
        )

    def policies(self, installation_id: ID) -> McpPolicies:
        return self._transport.request(
            self._requests.get(_installation(installation_id) + "/tool-policies"),
            McpPolicies,
        )

    def policy(
        self,
        installation_id: ID,
        policy: McpPolicy,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpPolicy:
        return self._transport.request(
            self._requests.mutate(
                "PATCH",
                _installation(installation_id) + f"/tools/{policy.tool_id}/policy",
                {
                    "expected_revision": expected_revision,
                    "policy": policy.model_dump(mode="json"),
                },
                idempotency_key,
            ),
            McpPolicy,
        )

    def enable(
        self,
        installation_id: ID,
        policy: McpPolicy,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpPolicy:
        return self.policy(
            installation_id,
            policy.model_copy(update={"enabled": True}),
            expected_revision=expected_revision,
            idempotency_key=idempotency_key,
        )

    def disable(
        self,
        installation_id: ID,
        policy: McpPolicy,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpPolicy:
        return self.policy(
            installation_id,
            policy.model_copy(update={"enabled": False}),
            expected_revision=expected_revision,
            idempotency_key=idempotency_key,
        )


class AsyncMcp:
    def __init__(self, transport: AsyncTransport, requests: _Requests):
        self._transport = transport
        self._requests = requests

    async def list(
        self, *, cursor: McpCursor | None = None, limit: int = 50
    ) -> McpInstallationPage:
        return await self._transport.request(
            self._requests.get(
                "/mcp/installations",
                after_created_at=cursor.created_at.isoformat() if cursor else None,
                after_id=str(cursor.id) if cursor else None,
                limit=limit,
            ),
            McpInstallationPage,
        )

    async def register(
        self, config: McpConfig, *, idempotency_key: ID | None = None
    ) -> McpInstallation:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                "/mcp/installations",
                config.model_dump(mode="json"),
                idempotency_key,
            ),
            McpInstallation,
        )

    async def get(self, installation_id: ID) -> McpInstallation:
        return await self._transport.request(
            self._requests.get(_installation(installation_id)), McpInstallation
        )

    async def update(
        self,
        installation_id: ID,
        config: McpConfig,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpInstallation:
        return await self._transport.request(
            self._requests.mutate(
                "PATCH",
                _installation(installation_id),
                {
                    **config.model_dump(mode="json"),
                    "expected_revision": expected_revision,
                },
                idempotency_key,
            ),
            McpInstallation,
        )

    async def archive(
        self,
        installation_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpInstallation:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _installation(installation_id) + "/archive",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            McpInstallation,
        )

    async def resume(
        self,
        installation_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpInstallation:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _installation(installation_id) + "/resume",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            McpInstallation,
        )

    async def delete(
        self,
        installation_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpInstallation:
        return await self._transport.request(
            self._requests.mutate(
                "DELETE",
                _installation(installation_id),
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            McpInstallation,
        )

    async def discover(
        self,
        installation_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpCatalog:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _installation(installation_id) + "/discover-tools",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            McpCatalog,
        )

    async def catalog(self, installation_id: ID) -> McpCatalog:
        return await self._transport.request(
            self._requests.get(_installation(installation_id) + "/tools"), McpCatalog
        )

    async def health(
        self,
        installation_id: ID,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpHealth:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                _installation(installation_id) + "/health-check",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            McpHealth,
        )

    async def policies(self, installation_id: ID) -> McpPolicies:
        return await self._transport.request(
            self._requests.get(_installation(installation_id) + "/tool-policies"),
            McpPolicies,
        )

    async def policy(
        self,
        installation_id: ID,
        policy: McpPolicy,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpPolicy:
        return await self._transport.request(
            self._requests.mutate(
                "PATCH",
                _installation(installation_id) + f"/tools/{policy.tool_id}/policy",
                {
                    "expected_revision": expected_revision,
                    "policy": policy.model_dump(mode="json"),
                },
                idempotency_key,
            ),
            McpPolicy,
        )

    async def enable(
        self,
        installation_id: ID,
        policy: McpPolicy,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpPolicy:
        return await self.policy(
            installation_id,
            policy.model_copy(update={"enabled": True}),
            expected_revision=expected_revision,
            idempotency_key=idempotency_key,
        )

    async def disable(
        self,
        installation_id: ID,
        policy: McpPolicy,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> McpPolicy:
        return await self.policy(
            installation_id,
            policy.model_copy(update={"enabled": False}),
            expected_revision=expected_revision,
            idempotency_key=idempotency_key,
        )

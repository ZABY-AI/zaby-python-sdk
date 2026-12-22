"""The public synchronous and asynchronous SDK clients."""

import ipaddress
import math
import os
from typing import Self
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from ._transport import AsyncTransport, SyncTransport
from .chat import AsyncChat, AsyncModels, Chat, Models
from .exceptions import ConfigurationError
from .knowledge import AsyncKnowledge, Knowledge
from .mcp import AsyncMcp, Mcp
from .resources import (
    Agents,
    AsyncAgents,
    AsyncDeployments,
    AsyncModelProfiles,
    AsyncRuns,
    Deployments,
    ModelProfiles,
    Runs,
    _Requests,
)
from .skills import AsyncSkills, Skills
from .tables import AsyncTables, Tables
from .tables.requests import _TableRequests


def _settings(
    api_key: str | None,
    base_url: str | None,
    workspace_id: UUID | str | None,
    allow_insecure: bool,
) -> tuple[str, str, UUID | None]:
    key = api_key if api_key is not None else os.getenv("ZABY_API_KEY")
    origin = base_url if base_url is not None else os.getenv("ZABY_API_URL")
    workspace = (
        workspace_id if workspace_id is not None else os.getenv("ZABY_WORKSPACE_ID")
    )
    if not key or not key.strip():
        raise ConfigurationError("Set api_key or ZABY_API_KEY")
    if not origin:
        raise ConfigurationError("Set base_url or ZABY_API_URL")
    try:
        parsed = urlsplit(origin)
        hostname = parsed.hostname
        _ = parsed.port
    except ValueError:
        raise ConfigurationError("base_url must be a valid API origin") from None
    if (
        parsed.scheme not in {"http", "https"}
        or not hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ConfigurationError("base_url must be an HTTP or HTTPS API origin")
    if parsed.scheme == "http" and not allow_insecure:
        loopback = hostname == "localhost"
        if not loopback:
            try:
                loopback = ipaddress.ip_address(hostname).is_loopback
            except ValueError:
                pass
        if not loopback:
            raise ConfigurationError(
                "Remote API origins require HTTPS; use allow_insecure=True only for trusted development origins"
            )
    try:
        workspace_uuid = UUID(str(workspace)) if workspace is not None else None
    except ValueError:
        raise ConfigurationError("workspace_id must be a UUID") from None
    return key, origin.rstrip("/"), workspace_uuid


def _organization(value: UUID | str | None) -> UUID | None:
    selected = value if value is not None else os.getenv("ZABY_ORGANIZATION_ID")
    try:
        return UUID(str(selected)) if selected is not None else None
    except ValueError:
        raise ConfigurationError("organization_id must be a UUID") from None


class Zaby:
    """Workspace-key client. Native lifecycle methods require a workspace UUID."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        workspace_id: UUID | str | None = None,
        organization_id: UUID | str | None = None,
        base_url: str | None = None,
        timeout: float = 300,
        max_retries: int = 2,
        http_client: httpx.Client | None = None,
        allow_insecure: bool = False,
    ) -> None:
        if (
            not math.isfinite(timeout)
            or timeout <= 0
            or not isinstance(max_retries, int)
            or max_retries < 0
        ):
            raise ConfigurationError(
                "timeout must be positive and max_retries nonnegative"
            )
        key, origin, self.workspace_id = _settings(
            api_key, base_url, workspace_id, allow_insecure
        )
        self.organization_id = _organization(organization_id)
        self.base_url = origin
        self._transport = SyncTransport(
            origin, key, max_retries, timeout, client=http_client
        )
        requests = _Requests(self.workspace_id)
        self.mcp = Mcp(self._transport, requests)
        self.knowledge = Knowledge(self._transport, requests)
        self.skills = Skills(self._transport, requests)
        self.tables = Tables(
            self._transport, _TableRequests(requests, self.organization_id)
        )
        self.deployments = Deployments(self._transport, requests)
        self.runs = Runs(self._transport, requests)
        self.agents = Agents(self._transport, requests, self.deployments, self.runs)
        self.model_profiles = ModelProfiles(self._transport, requests)
        self.models = Models(self._transport)
        self.chat = Chat(self._transport)

    def close(self) -> None:
        self._transport.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class AsyncZaby:
    """Asynchronous workspace-key client with the same resource surface."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        workspace_id: UUID | str | None = None,
        organization_id: UUID | str | None = None,
        base_url: str | None = None,
        timeout: float = 300,
        max_retries: int = 2,
        http_client: httpx.AsyncClient | None = None,
        allow_insecure: bool = False,
    ) -> None:
        if (
            not math.isfinite(timeout)
            or timeout <= 0
            or not isinstance(max_retries, int)
            or max_retries < 0
        ):
            raise ConfigurationError(
                "timeout must be positive and max_retries nonnegative"
            )
        key, origin, self.workspace_id = _settings(
            api_key, base_url, workspace_id, allow_insecure
        )
        self.organization_id = _organization(organization_id)
        self.base_url = origin
        self._transport = AsyncTransport(
            origin, key, max_retries, timeout, client=http_client
        )
        requests = _Requests(self.workspace_id)
        self.mcp = AsyncMcp(self._transport, requests)
        self.knowledge = AsyncKnowledge(self._transport, requests)
        self.skills = AsyncSkills(self._transport, requests)
        self.tables = AsyncTables(
            self._transport, _TableRequests(requests, self.organization_id)
        )
        self.deployments = AsyncDeployments(self._transport, requests)
        self.runs = AsyncRuns(self._transport, requests)
        self.agents = AsyncAgents(
            self._transport, requests, self.deployments, self.runs
        )
        self.model_profiles = AsyncModelProfiles(self._transport, requests)
        self.models = AsyncModels(self._transport)
        self.chat = AsyncChat(self._transport)

    async def aclose(self) -> None:
        await self._transport.close()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

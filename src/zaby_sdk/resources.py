"""The developer lifecycle resource namespaces."""

from __future__ import annotations

import asyncio
import math
import time
from typing import Any
from urllib.parse import quote
from uuid import UUID, uuid4

from ._transport import AsyncTransport, Request, SyncTransport
from .exceptions import (
    APIError,
    ConfigurationError,
    ConflictError,
    InvalidResponseError,
    NotFoundError,
    RunTimeoutError,
    TransportError,
)
from .models import (
    Agent,
    AgentConfig,
    AgentVersion,
    Attachments,
    CommandReceipt,
    Deployment,
    Environment,
    ModelProfilePage,
    Page,
    Pause,
    Resume,
    Run,
    RunControl,
    RunEventPage,
    Steer,
    ValidationResult,
)

_API = "/developer/v1"
_STOP_STATES = {
    "completed",
    "failed",
    "cancelled",
    "paused",
    "waiting_for_approval",
    "waiting_for_input",
}
ID = UUID | str


def _id(value: ID) -> str:
    return str(UUID(str(value)))


def _agent(agent_id: ID) -> str:
    return f"/agents/{_id(agent_id)}"


def _run(run_id: ID) -> str:
    return f"/runs/{_id(run_id)}"


def _test(agent_id: ID, run_id: ID | None = None) -> str:
    path = f"{_agent(agent_id)}/test-runs"
    return path if run_id is None else f"{path}/{_id(run_id)}"


def _deployment(deployment_id: ID) -> str:
    return f"/deployments/{_id(deployment_id)}"


def _next_cursor(page: Page, cursor: str | None) -> str:
    new = str(page.next_cursor)
    if new == cursor:
        raise InvalidResponseError("Pagination cursor did not advance")
    return new


class _Requests:
    def __init__(self, workspace_id: UUID | None):
        self._workspace_id = workspace_id

    @property
    def workspace_id(self) -> str:
        if self._workspace_id is None:
            raise ConfigurationError(
                "Native developer operations require workspace_id or ZABY_WORKSPACE_ID"
            )
        return str(self._workspace_id)

    def get(
        self, path: str, *, deadline: float | None = None, **params: Any
    ) -> Request:
        return Request(
            "GET",
            _API + path,
            {"workspace_id": self.workspace_id, **params},
            deadline=deadline,
        )

    def mutate(
        self, method: str, path: str, body: dict[str, Any], key: ID | None
    ) -> Request:
        request_key = _id(key) if key is not None else str(uuid4())
        return Request(
            method,
            _API + path,
            body={
                "workspace_id": self.workspace_id,
                "request_key": request_key,
                **body,
            },
            request_key=request_key,
        )

    def validate(self, agent_id: ID, revision: int) -> Request:
        return Request(
            "POST",
            _API + f"{_agent(agent_id)}/validate",
            body={"workspace_id": self.workspace_id, "expected_revision": revision},
        )


class _Sync:
    def __init__(self, transport: SyncTransport, requests: _Requests):
        self._transport = transport
        self._requests = requests


class _Async:
    def __init__(self, transport: AsyncTransport, requests: _Requests):
        self._transport = transport
        self._requests = requests


def _deploy_body(
    version: str,
    environment: Environment,
    revision: int,
    rate: int,
    origins: list[str] | None,
) -> dict[str, Any]:
    return {
        "version": version,
        "environment": environment,
        "expected_revision": revision,
        "rate_limit_per_minute": rate,
        "allowed_origins": origins or [],
    }


def _changed_attachments(
    agent: Agent, attachments: Attachments, revision: int
) -> AgentConfig:
    if agent.revision != revision:
        raise ConflictError("Agent revision changed", status_code=409)
    return agent.draft_config().model_copy(update={"attachments": attachments})


class Versions(_Sync):
    def list(
        self, agent_id: ID, *, cursor: int | None = None, limit: int | None = None
    ) -> Page[AgentVersion]:
        return self._transport.request(
            self._requests.get(
                f"{_agent(agent_id)}/versions", cursor=cursor, limit=limit
            ),
            Page[AgentVersion],
        )

    def get(self, agent_id: ID, version: str) -> AgentVersion:
        return self._transport.request(
            self._requests.get(
                f"{_agent(agent_id)}/versions/{quote(version, safe='')}"
            ),
            AgentVersion,
        )


class AsyncVersions(_Async):
    async def list(
        self, agent_id: ID, *, cursor: int | None = None, limit: int | None = None
    ) -> Page[AgentVersion]:
        return await self._transport.request(
            self._requests.get(
                f"{_agent(agent_id)}/versions", cursor=cursor, limit=limit
            ),
            Page[AgentVersion],
        )

    async def get(self, agent_id: ID, version: str) -> AgentVersion:
        return await self._transport.request(
            self._requests.get(
                f"{_agent(agent_id)}/versions/{quote(version, safe='')}"
            ),
            AgentVersion,
        )


class Deployments(_Sync):
    def list(
        self,
        agent_id: ID,
        *,
        environment: Environment | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> Page[Deployment]:
        return self._transport.request(
            self._requests.get(
                f"{_agent(agent_id)}/deployments",
                environment=environment,
                cursor=cursor,
                limit=limit,
            ),
            Page[Deployment],
        )

    def get(self, deployment_id: ID) -> Deployment:
        return self._transport.request(
            self._requests.get(_deployment(deployment_id)), Deployment
        )

    def create(
        self,
        agent_id: ID,
        *,
        version: str,
        environment: Environment,
        expected_revision: int,
        rate_limit_per_minute: int = 60,
        allowed_origins: list[str] | None = None,
        idempotency_key: ID | None = None,
    ) -> Deployment:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_agent(agent_id)}/deployments",
                _deploy_body(
                    version,
                    environment,
                    expected_revision,
                    rate_limit_per_minute,
                    allowed_origins,
                ),
                idempotency_key,
            ),
            Deployment,
        )

    def current(
        self, agent_id: ID, environment: Environment = "production"
    ) -> Deployment:
        cursor = None
        while True:
            page = self.list(agent_id, environment=environment, cursor=cursor)
            for deployment in page.items:
                if (
                    deployment.current_target
                    and deployment.enabled
                    and deployment.version_enabled
                ):
                    return deployment
            if page.next_cursor is None:
                raise NotFoundError(
                    "No active deployment for the selected environment", status_code=404
                )
            cursor = _next_cursor(page, cursor)


class AsyncDeployments(_Async):
    async def list(
        self,
        agent_id: ID,
        *,
        environment: Environment | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> Page[Deployment]:
        return await self._transport.request(
            self._requests.get(
                f"{_agent(agent_id)}/deployments",
                environment=environment,
                cursor=cursor,
                limit=limit,
            ),
            Page[Deployment],
        )

    async def get(self, deployment_id: ID) -> Deployment:
        return await self._transport.request(
            self._requests.get(_deployment(deployment_id)), Deployment
        )

    async def create(
        self,
        agent_id: ID,
        *,
        version: str,
        environment: Environment,
        expected_revision: int,
        rate_limit_per_minute: int = 60,
        allowed_origins: list[str] | None = None,
        idempotency_key: ID | None = None,
    ) -> Deployment:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_agent(agent_id)}/deployments",
                _deploy_body(
                    version,
                    environment,
                    expected_revision,
                    rate_limit_per_minute,
                    allowed_origins,
                ),
                idempotency_key,
            ),
            Deployment,
        )

    async def current(
        self, agent_id: ID, environment: Environment = "production"
    ) -> Deployment:
        cursor = None
        while True:
            page = await self.list(agent_id, environment=environment, cursor=cursor)
            for deployment in page.items:
                if (
                    deployment.current_target
                    and deployment.enabled
                    and deployment.version_enabled
                ):
                    return deployment
            if page.next_cursor is None:
                raise NotFoundError(
                    "No active deployment for the selected environment", status_code=404
                )
            cursor = _next_cursor(page, cursor)


def _poll_remaining(run_id: UUID, deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise RunTimeoutError(
            f"Run {run_id} did not settle before the observation deadline"
        )
    return remaining


def _wait_deadline(timeout: float, poll_interval: float) -> float:
    if (
        not math.isfinite(timeout)
        or not math.isfinite(poll_interval)
        or timeout < 0
        or poll_interval <= 0
    ):
        raise ValueError(
            "Timeout must be finite and nonnegative and poll_interval finite and positive"
        )
    return time.monotonic() + timeout


class RunHandle:
    def __init__(self, resource: Runs, run: Run):
        self._resource = resource
        self.record = run

    @property
    def id(self) -> UUID:
        return self.record.id

    @property
    def status(self) -> str:
        return self.record.status

    def get(self) -> Run:
        self.record = self._resource.get(
            self.id,
            agent_id=self.record.agent_id
            if self.record.draft_revision is not None
            else None,
        )
        return self.record

    def wait(self, *, timeout: float = 300, poll_interval: float = 1.0) -> Run:
        deadline = _wait_deadline(timeout, poll_interval)
        while (
            self.record.status not in _STOP_STATES and not self.record.pending_approval
        ):
            _poll_remaining(self.id, deadline)
            try:
                self.record = self._resource._get(
                    self.id,
                    self.record.agent_id
                    if self.record.draft_revision is not None
                    else None,
                    deadline,
                )
            except (TransportError, APIError):
                _poll_remaining(self.id, deadline)
                raise
            _poll_remaining(self.id, deadline)
            if self.record.status in _STOP_STATES or self.record.pending_approval:
                break
            time.sleep(min(poll_interval, _poll_remaining(self.id, deadline)))
        return self.record


class AsyncRunHandle:
    def __init__(self, resource: AsyncRuns, run: Run):
        self._resource = resource
        self.record = run

    @property
    def id(self) -> UUID:
        return self.record.id

    @property
    def status(self) -> str:
        return self.record.status

    async def get(self) -> Run:
        self.record = await self._resource.get(
            self.id,
            agent_id=self.record.agent_id
            if self.record.draft_revision is not None
            else None,
        )
        return self.record

    async def wait(self, *, timeout: float = 300, poll_interval: float = 1.0) -> Run:
        deadline = _wait_deadline(timeout, poll_interval)
        while (
            self.record.status not in _STOP_STATES and not self.record.pending_approval
        ):
            _poll_remaining(self.id, deadline)
            try:
                self.record = await self._resource._get(
                    self.id,
                    self.record.agent_id
                    if self.record.draft_revision is not None
                    else None,
                    deadline,
                )
            except (TransportError, APIError):
                _poll_remaining(self.id, deadline)
                raise
            _poll_remaining(self.id, deadline)
            if self.record.status in _STOP_STATES or self.record.pending_approval:
                break
            await asyncio.sleep(min(poll_interval, _poll_remaining(self.id, deadline)))
        return self.record


def _run_input(
    input: str, budget_units: int, unique_id: str | None, hot_profile: str | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {"objective": input, "budget_units": budget_units}
    if unique_id is not None:
        if (
            not isinstance(unique_id, str)
            or not unique_id
            or len(unique_id.encode("utf-8")) > 128
            or unique_id.strip() != unique_id
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in unique_id)
        ):
            raise ValueError("Invalid unique_id")
        body["uniqueId"] = unique_id
    if hot_profile is not None:
        if unique_id is None or hot_profile not in (
            "enable",
            "enable_persistent",
            "learn",
            "read",
            "forget",
        ):
            raise ValueError(
                "hot_profile requires unique_id and enable, enable_persistent, learn, read or forget"
            )
        body["hotProfile"] = hot_profile
    return body


class Runs(_Sync):
    def create(
        self,
        deployment_id: ID,
        *,
        input: str,
        unique_id: str | None = None,
        hot_profile: str | None = None,
        budget_units: int = 100,
        idempotency_key: ID | None = None,
    ) -> RunHandle:
        run = self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_deployment(deployment_id)}/runs",
                _run_input(input, budget_units, unique_id, hot_profile),
                idempotency_key,
            ),
            Run,
        )
        return RunHandle(self, run)

    def test(
        self,
        agent_id: ID,
        *,
        input: str,
        expected_revision: int,
        budget_units: int = 100,
        idempotency_key: ID | None = None,
    ) -> RunHandle:
        run = self._transport.request(
            self._requests.mutate(
                "POST",
                _test(agent_id),
                {
                    "objective": input,
                    "expected_revision": expected_revision,
                    "budget_units": budget_units,
                },
                idempotency_key,
            ),
            Run,
        )
        return RunHandle(self, run)

    def get(self, run_id: ID, *, agent_id: ID | None = None) -> Run:
        return self._get(run_id, agent_id, None)

    def _get(self, run_id: ID, agent_id: ID | None, deadline: float | None) -> Run:
        return self._transport.request(
            self._requests.get(
                _run(run_id) if agent_id is None else _test(agent_id, run_id),
                deadline=deadline,
            ),
            Run,
        )

    def events(self, run_id: ID, *, after: int = 0, limit: int = 100) -> RunEventPage:
        return self._transport.request(
            self._requests.get(f"{_run(run_id)}/events", after=after, limit=limit),
            RunEventPage,
        )

    def cancel(
        self, run_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> CommandReceipt:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_run(run_id)}/cancel",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            CommandReceipt,
        )

    def control(
        self, run_id: ID, control: RunControl, *, idempotency_key: ID | None = None
    ) -> CommandReceipt:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_run(run_id)}/controls",
                {"control": control.model_dump(mode="json")},
                idempotency_key,
            ),
            CommandReceipt,
        )

    def pause(
        self, run_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> CommandReceipt:
        return self.control(
            run_id,
            Pause(expected_revision=expected_revision),
            idempotency_key=idempotency_key,
        )

    def resume(
        self, run_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> CommandReceipt:
        return self.control(
            run_id,
            Resume(expected_revision=expected_revision),
            idempotency_key=idempotency_key,
        )

    def steer(
        self,
        run_id: ID,
        *,
        expected_revision: int,
        expected_turn: str,
        text: str,
        idempotency_key: ID | None = None,
    ) -> CommandReceipt:
        return self.control(
            run_id,
            Steer(
                expected_revision=expected_revision,
                expected_turn=expected_turn,
                text=text,
            ),
            idempotency_key=idempotency_key,
        )


class AsyncRuns(_Async):
    async def create(
        self,
        deployment_id: ID,
        *,
        input: str,
        unique_id: str | None = None,
        hot_profile: str | None = None,
        budget_units: int = 100,
        idempotency_key: ID | None = None,
    ) -> AsyncRunHandle:
        run = await self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_deployment(deployment_id)}/runs",
                _run_input(input, budget_units, unique_id, hot_profile),
                idempotency_key,
            ),
            Run,
        )
        return AsyncRunHandle(self, run)

    async def test(
        self,
        agent_id: ID,
        *,
        input: str,
        expected_revision: int,
        budget_units: int = 100,
        idempotency_key: ID | None = None,
    ) -> AsyncRunHandle:
        run = await self._transport.request(
            self._requests.mutate(
                "POST",
                _test(agent_id),
                {
                    "objective": input,
                    "expected_revision": expected_revision,
                    "budget_units": budget_units,
                },
                idempotency_key,
            ),
            Run,
        )
        return AsyncRunHandle(self, run)

    async def get(self, run_id: ID, *, agent_id: ID | None = None) -> Run:
        return await self._get(run_id, agent_id, None)

    async def _get(
        self, run_id: ID, agent_id: ID | None, deadline: float | None
    ) -> Run:
        return await self._transport.request(
            self._requests.get(
                _run(run_id) if agent_id is None else _test(agent_id, run_id),
                deadline=deadline,
            ),
            Run,
        )

    async def events(
        self, run_id: ID, *, after: int = 0, limit: int = 100
    ) -> RunEventPage:
        return await self._transport.request(
            self._requests.get(f"{_run(run_id)}/events", after=after, limit=limit),
            RunEventPage,
        )

    async def cancel(
        self, run_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> CommandReceipt:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_run(run_id)}/cancel",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            CommandReceipt,
        )

    async def control(
        self, run_id: ID, control: RunControl, *, idempotency_key: ID | None = None
    ) -> CommandReceipt:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_run(run_id)}/controls",
                {"control": control.model_dump(mode="json")},
                idempotency_key,
            ),
            CommandReceipt,
        )

    async def pause(
        self, run_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> CommandReceipt:
        return await self.control(
            run_id,
            Pause(expected_revision=expected_revision),
            idempotency_key=idempotency_key,
        )

    async def resume(
        self, run_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> CommandReceipt:
        return await self.control(
            run_id,
            Resume(expected_revision=expected_revision),
            idempotency_key=idempotency_key,
        )

    async def steer(
        self,
        run_id: ID,
        *,
        expected_revision: int,
        expected_turn: str,
        text: str,
        idempotency_key: ID | None = None,
    ) -> CommandReceipt:
        return await self.control(
            run_id,
            Steer(
                expected_revision=expected_revision,
                expected_turn=expected_turn,
                text=text,
            ),
            idempotency_key=idempotency_key,
        )


class ModelProfiles(_Sync):
    def list(self) -> ModelProfilePage:
        return self._transport.request(
            self._requests.get("/model-profiles"), ModelProfilePage
        )


class AsyncModelProfiles(_Async):
    async def list(self) -> ModelProfilePage:
        return await self._transport.request(
            self._requests.get("/model-profiles"), ModelProfilePage
        )


class Agents(_Sync):
    def __init__(
        self,
        transport: SyncTransport,
        requests: _Requests,
        deployments: Deployments,
        runs: Runs,
    ):
        super().__init__(transport, requests)
        self.versions = Versions(transport, requests)
        self._deployments = deployments
        self._runs = runs

    def create(
        self, config: AgentConfig, *, idempotency_key: ID | None = None
    ) -> Agent:
        return self._transport.request(
            self._requests.mutate(
                "POST", "/agents", config.draft_payload(creating=True), idempotency_key
            ),
            Agent,
        )

    def list(
        self,
        *,
        cursor: str | None = None,
        limit: int | None = None,
        search: str | None = None,
    ) -> Page[Agent]:
        return self._transport.request(
            self._requests.get("/agents", cursor=cursor, limit=limit, search=search),
            Page[Agent],
        )

    def get(self, agent_id: ID) -> Agent:
        return self._transport.request(self._requests.get(_agent(agent_id)), Agent)

    def get_by_slug(self, slug: str) -> Agent:
        cursor = None
        while True:
            page = self.list(search=slug, cursor=cursor)
            for agent in page.items:
                if agent.slug == slug:
                    return agent
            if page.next_cursor is None:
                raise NotFoundError("Agent unavailable", status_code=404)
            cursor = _next_cursor(page, cursor)

    def update(
        self,
        agent_id: ID,
        config: AgentConfig,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Agent:
        return self._transport.request(
            self._requests.mutate(
                "PUT",
                _agent(agent_id),
                {
                    **config.draft_payload(creating=False),
                    "expected_revision": expected_revision,
                },
                idempotency_key,
            ),
            Agent,
        )

    def attach(
        self,
        agent_id: ID,
        attachments: Attachments,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Agent:
        config = _changed_attachments(
            self.get(agent_id), attachments, expected_revision
        )
        return self.update(
            agent_id,
            config,
            expected_revision=expected_revision,
            idempotency_key=idempotency_key,
        )

    def validate(self, agent_id: ID, *, expected_revision: int) -> ValidationResult:
        return self._transport.request(
            self._requests.validate(agent_id, expected_revision), ValidationResult
        )

    def test(
        self,
        agent_id: ID,
        *,
        input: str,
        expected_revision: int,
        budget_units: int = 100,
        idempotency_key: ID | None = None,
    ) -> RunHandle:
        return self._runs.test(
            agent_id,
            input=input,
            expected_revision=expected_revision,
            budget_units=budget_units,
            idempotency_key=idempotency_key,
        )

    def publish(
        self, agent_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> AgentVersion:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_agent(agent_id)}/versions",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            AgentVersion,
        )

    def _status(
        self, agent_id: ID, status: str, revision: int, key: ID | None
    ) -> Agent:
        return self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_agent(agent_id)}/status",
                {"status": status, "expected_revision": revision},
                key,
            ),
            Agent,
        )

    def pause(
        self, agent_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> Agent:
        return self._status(agent_id, "PAUSED", expected_revision, idempotency_key)

    def resume(
        self, agent_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> Agent:
        return self._status(agent_id, "ACTIVE", expected_revision, idempotency_key)

    def invoke(
        self,
        agent: Agent | ID,
        *,
        input: str,
        environment: Environment = "production",
        unique_id: str | None = None,
        hot_profile: str | None = None,
        budget_units: int = 100,
        idempotency_key: ID | None = None,
        timeout: float = 300,
    ) -> Run:
        if isinstance(agent, Agent):
            agent_id = agent.id
        else:
            try:
                agent_id = UUID(str(agent))
            except ValueError:
                agent_id = self.get_by_slug(str(agent)).id
        deployment = self._deployments.current(agent_id, environment)
        return self._runs.create(
            deployment.id,
            input=input,
            unique_id=unique_id,
            hot_profile=hot_profile,
            budget_units=budget_units,
            idempotency_key=idempotency_key,
        ).wait(timeout=timeout)


class AsyncAgents(_Async):
    def __init__(
        self,
        transport: AsyncTransport,
        requests: _Requests,
        deployments: AsyncDeployments,
        runs: AsyncRuns,
    ):
        super().__init__(transport, requests)
        self.versions = AsyncVersions(transport, requests)
        self._deployments = deployments
        self._runs = runs

    async def create(
        self, config: AgentConfig, *, idempotency_key: ID | None = None
    ) -> Agent:
        return await self._transport.request(
            self._requests.mutate(
                "POST", "/agents", config.draft_payload(creating=True), idempotency_key
            ),
            Agent,
        )

    async def list(
        self,
        *,
        cursor: str | None = None,
        limit: int | None = None,
        search: str | None = None,
    ) -> Page[Agent]:
        return await self._transport.request(
            self._requests.get("/agents", cursor=cursor, limit=limit, search=search),
            Page[Agent],
        )

    async def get(self, agent_id: ID) -> Agent:
        return await self._transport.request(
            self._requests.get(_agent(agent_id)), Agent
        )

    async def get_by_slug(self, slug: str) -> Agent:
        cursor = None
        while True:
            page = await self.list(search=slug, cursor=cursor)
            for agent in page.items:
                if agent.slug == slug:
                    return agent
            if page.next_cursor is None:
                raise NotFoundError("Agent unavailable", status_code=404)
            cursor = _next_cursor(page, cursor)

    async def update(
        self,
        agent_id: ID,
        config: AgentConfig,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Agent:
        return await self._transport.request(
            self._requests.mutate(
                "PUT",
                _agent(agent_id),
                {
                    **config.draft_payload(creating=False),
                    "expected_revision": expected_revision,
                },
                idempotency_key,
            ),
            Agent,
        )

    async def attach(
        self,
        agent_id: ID,
        attachments: Attachments,
        *,
        expected_revision: int,
        idempotency_key: ID | None = None,
    ) -> Agent:
        config = _changed_attachments(
            await self.get(agent_id), attachments, expected_revision
        )
        return await self.update(
            agent_id,
            config,
            expected_revision=expected_revision,
            idempotency_key=idempotency_key,
        )

    async def validate(
        self, agent_id: ID, *, expected_revision: int
    ) -> ValidationResult:
        return await self._transport.request(
            self._requests.validate(agent_id, expected_revision), ValidationResult
        )

    async def test(
        self,
        agent_id: ID,
        *,
        input: str,
        expected_revision: int,
        budget_units: int = 100,
        idempotency_key: ID | None = None,
    ) -> AsyncRunHandle:
        return await self._runs.test(
            agent_id,
            input=input,
            expected_revision=expected_revision,
            budget_units=budget_units,
            idempotency_key=idempotency_key,
        )

    async def publish(
        self, agent_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> AgentVersion:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_agent(agent_id)}/versions",
                {"expected_revision": expected_revision},
                idempotency_key,
            ),
            AgentVersion,
        )

    async def _status(
        self, agent_id: ID, status: str, revision: int, key: ID | None
    ) -> Agent:
        return await self._transport.request(
            self._requests.mutate(
                "POST",
                f"{_agent(agent_id)}/status",
                {"status": status, "expected_revision": revision},
                key,
            ),
            Agent,
        )

    async def pause(
        self, agent_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> Agent:
        return await self._status(
            agent_id, "PAUSED", expected_revision, idempotency_key
        )

    async def resume(
        self, agent_id: ID, *, expected_revision: int, idempotency_key: ID | None = None
    ) -> Agent:
        return await self._status(
            agent_id, "ACTIVE", expected_revision, idempotency_key
        )

    async def invoke(
        self,
        agent: Agent | ID,
        *,
        input: str,
        environment: Environment = "production",
        unique_id: str | None = None,
        hot_profile: str | None = None,
        budget_units: int = 100,
        idempotency_key: ID | None = None,
        timeout: float = 300,
    ) -> Run:
        if isinstance(agent, Agent):
            agent_id = agent.id
        else:
            try:
                agent_id = UUID(str(agent))
            except ValueError:
                agent_id = (await self.get_by_slug(str(agent))).id
        deployment = await self._deployments.current(agent_id, environment)
        run = await self._runs.create(
            deployment.id,
            input=input,
            unique_id=unique_id,
            hot_profile=hot_profile,
            budget_units=budget_units,
            idempotency_key=idempotency_key,
        )
        return await run.wait(timeout=timeout)

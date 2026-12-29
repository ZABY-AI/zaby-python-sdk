import asyncio
import json
from importlib.resources import files
from uuid import UUID, uuid4

import httpx

from zaby_sdk import AgentConfig, AsyncZaby, Attachment, Attachments, Pause, Zaby

WORKSPACE = uuid4()
AGENT = uuid4()
DEPLOYMENT = uuid4()
RUN = uuid4()
TEST = uuid4()
SKILL = uuid4()
KNOWLEDGE = uuid4()
NOW = "2026-12-22T03:00:00Z"


class Wire:
    def __init__(self):
        self.calls = set()
        self.revision = 1
        self.metadata = {"custom": {"preserve": True}}
        self.instructions = "Help customers"

    def agent(self):
        return {
            "id": str(AGENT),
            "organization_id": str(uuid4()),
            "workspace_id": str(WORKSPACE),
            "creator_id": str(uuid4()),
            "name": "Support",
            "slug": "support",
            "status": "ACTIVE",
            "visibility": "PRIVATE",
            "revision": self.revision,
            "version_count": 1,
            "effective_permissions": {"view": True, "edit": True, "manage": False},
            "collaborators": [],
            "instructions": self.instructions,
            "description": "",
            "metadata": self.metadata,
            "execution": {
                "model_profile": "gpa-text",
                "max_output_tokens": 4096,
                "max_turn_seconds": 120,
                "max_task_units": 100,
            },
        }

    def version(self):
        return {
            "agent_id": str(AGENT),
            "version": "v1",
            "configuration": {},
            "created_at": NOW,
            "enabled": True,
            "agent_revision": self.revision,
        }

    def deployment(self):
        return {
            "id": str(DEPLOYMENT),
            "agent_id": str(AGENT),
            "version": "v1",
            "enabled": True,
            "current_target": True,
            "environment": "production",
            "allowed_origins": [],
            "rate_limit_per_minute": 60,
            "created_at": NOW,
            "agent_status": "ACTIVE",
            "version_enabled": True,
            "key_worker_readiness": "ready",
            "worker_verified_at": NOW,
            "agent_revision": self.revision,
        }

    def run(self, draft=False, completed=False):
        return {
            "id": str(TEST if draft else RUN),
            "agent_id": str(AGENT),
            "version": "sdk-test-123" if draft else "v1",
            "status": "completed" if completed else "queued",
            "revision": 3,
            **(
                {"draft_revision": self.revision}
                if draft
                else {"deployment_id": str(DEPLOYMENT)}
            ),
            **(
                {
                    "output": "Hello",
                    "usage": {
                        "input_tokens": 20,
                        "cached_input_tokens": 0,
                        "output_tokens": 2,
                        "reasoning_output_tokens": 0,
                    },
                }
                if completed
                else {}
            ),
        }

    def __call__(self, request: httpx.Request):
        assert request.headers["Authorization"] == "Bearer zk_test"
        path = request.url.path
        method = request.method
        canonical = path.replace(str(AGENT), "{agent_id}").replace(
            str(DEPLOYMENT), "{deployment_id}"
        )
        canonical = (
            canonical.replace(str(RUN), "{run_id}")
            .replace(str(TEST), "{run_id}")
            .replace("/versions/v1", "/versions/{version}")
        )
        self.calls.add((method.lower(), canonical))
        if method == "GET":
            assert request.url.params["workspace_id"] == str(WORKSPACE)
        else:
            body = json.loads(request.content)
            assert body["workspace_id"] == str(WORKSPACE)
            if not path.endswith("/validate"):
                UUID(body["request_key"])
        response = None
        status = 200
        base = f"/developer/v1/agents/{AGENT}"
        if path == "/developer/v1/agents":
            if method == "POST":
                self.metadata = body["metadata"]
                self.instructions = body["instructions"]
                response = self.agent()
                status = 201
            else:
                response = {"items": [self.agent()], "next_cursor": None}
        elif path == base:
            if method == "PUT":
                assert body["expected_revision"] == self.revision
                assert "slug" not in body
                self.revision += 1
                self.metadata = body["metadata"]
                self.instructions = body["instructions"]
            response = self.agent()
        elif path == f"{base}/validate":
            assert body["expected_revision"] == self.revision
            response = {
                "checked_revision": self.revision,
                "errors": [],
                "warnings": [],
                "readiness": {
                    "can_publish": True,
                    "can_deploy": False,
                    "has_unpublished_changes": True,
                },
            }
        elif path == f"{base}/versions":
            if method == "POST":
                assert body["expected_revision"] == self.revision
                self.revision += 1
                response = self.version()
                status = 201
            else:
                response = {"items": [self.version()], "next_cursor": None}
        elif path == f"{base}/versions/v1":
            response = self.version()
        elif path == f"{base}/deployments":
            if method == "POST":
                assert body["expected_revision"] == self.revision
                assert body["environment"] == "production"
                self.revision += 1
                response = self.deployment()
                status = 201
            else:
                response = {"items": [self.deployment()], "next_cursor": None}
        elif path == f"/developer/v1/deployments/{DEPLOYMENT}":
            response = self.deployment()
        elif path == f"{base}/status":
            assert body["status"] in {"ACTIVE", "PAUSED"}
            self.revision += 1
            response = self.agent() | {"status": body["status"]}
        elif path == f"{base}/test-runs":
            assert body["expected_revision"] == self.revision
            assert body["objective"] == "Test it"
            response = self.run(draft=True)
            status = 202
        elif path == f"{base}/test-runs/{TEST}":
            response = self.run(draft=True, completed=True)
        elif path == f"/developer/v1/deployments/{DEPLOYMENT}/runs":
            assert body["objective"] == "Hello"
            assert body.get("uniqueId") == getattr(self, "expected_user", None)
            response = self.run()
            status = 202
        elif path == f"/developer/v1/runs/{RUN}":
            response = self.run(completed=True)
        elif path == f"/developer/v1/runs/{RUN}/events":
            assert request.url.params["after"] == "0"
            response = {"items": [{"sequence": 1, "kind": "started"}], "next_cursor": 1}
        elif path in {
            f"/developer/v1/runs/{RUN}/controls",
            f"/developer/v1/runs/{RUN}/cancel",
        }:
            if path.endswith("controls"):
                assert body["control"]["expected_revision"] == 3
            else:
                assert body["expected_revision"] == 3
            response = {
                "run_id": str(RUN),
                "command_id": str(uuid4()),
                "outcome": "pending",
            }
            status = 202
        elif path == "/developer/v1/model-profiles":
            response = {
                "items": [
                    {
                        "id": "gpa-text",
                        "max_output_tokens": 8192,
                        "function_tools": False,
                        "image_input": False,
                        "reasoning_efforts": [],
                        "qualified_until": NOW,
                    }
                ]
            }
        assert response is not None, (method, path)
        return httpx.Response(status, json=response)


def assert_contract_exercised(wire):
    contract = json.loads(files("zaby_sdk").joinpath("developer-sdk.json").read_text())
    expected = {
        (method, path)
        for path, operations in contract["paths"].items()
        if path.split("/")[3] in {"agents", "deployments", "runs", "model-profiles"}
        for method in operations
    }
    assert len(expected) == 20
    assert wire.calls == expected


def config():
    return AgentConfig(
        name="Support",
        instructions="Help customers",
        metadata={"custom": {"preserve": True}},
        attachments=Attachments(skills=[Attachment(id=SKILL, name="Procedure")]),
    )


def test_sync_lifecycle_all_20_operations():
    wire = Wire()
    with httpx.Client(transport=httpx.MockTransport(wire)) as http:
        with Zaby(
            api_key="zk_test",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
        ) as client:
            agent = client.agents.create(config())
            assert agent.id == AGENT
            assert client.agents.list().items[0].id == AGENT
            assert client.agents.get_by_slug("support").id == AGENT
            updated = client.agents.update(
                agent.id, config(), expected_revision=agent.revision
            )
            attached = client.agents.attach(
                agent.id,
                Attachments(knowledge=[Attachment(id=KNOWLEDGE, name="Policy")]),
                expected_revision=updated.revision,
            )
            assert attached.metadata["custom"] == {"preserve": True}
            selected = attached.metadata["desktop_attachments"]
            assert selected["skills"][0]["id"] == str(SKILL)
            assert selected["knowledge"][0]["id"] == str(KNOWLEDGE)
            validation = client.agents.validate(
                agent.id, expected_revision=attached.revision
            )
            validation.raise_for_errors()
            assert validation.readiness.can_publish
            test = client.agents.test(
                agent.id, input="Test it", expected_revision=attached.revision
            )
            assert test.wait().usage.total_tokens == 22
            version = client.agents.publish(
                agent.id, expected_revision=attached.revision
            )
            assert client.agents.versions.get(agent.id, version.version).version == "v1"
            assert client.agents.versions.list(agent.id).items[0].version == "v1"
            deployment = client.deployments.create(
                agent.id,
                version=version.version,
                environment="production",
                expected_revision=version.agent_revision,
            )
            assert client.deployments.get(deployment.id).id == DEPLOYMENT
            assert client.deployments.list(agent.id).items[0].current_target
            assert client.model_profiles.list().items[0].id == "gpa-text"
            result = client.agents.invoke(agent, input="Hello")
            assert result.text == "Hello"
            assert client.runs.events(result.id).next_cursor == 1
            assert (
                client.runs.control(result.id, Pause(expected_revision=3)).outcome
                == "pending"
            )
            assert (
                client.runs.cancel(result.id, expected_revision=3).outcome == "pending"
            )
            paused = client.agents.pause(
                agent.id, expected_revision=deployment.agent_revision
            )
            assert (
                client.agents.resume(agent.id, expected_revision=paused.revision).status
                == "ACTIVE"
            )
        assert not http.is_closed
    assert_contract_exercised(wire)


def test_async_lifecycle_all_20_operations():
    async def scenario():
        wire = Wire()
        async with httpx.AsyncClient(transport=httpx.MockTransport(wire)) as http:
            async with AsyncZaby(
                api_key="zk_test",
                workspace_id=WORKSPACE,
                base_url="https://zaby.test",
                http_client=http,
            ) as client:
                agent = await client.agents.create(config())
                assert (await client.agents.list()).items[0].id == AGENT
                assert (await client.agents.get_by_slug("support")).id == AGENT
                updated = await client.agents.update(
                    agent.id, config(), expected_revision=agent.revision
                )
                attached = await client.agents.attach(
                    agent.id,
                    Attachments(knowledge=[]),
                    expected_revision=updated.revision,
                )
                assert attached.metadata["desktop_attachments"]["skills"]
                assert (
                    await client.agents.validate(
                        agent.id, expected_revision=attached.revision
                    )
                ).readiness.can_publish
                test = await client.agents.test(
                    agent.id, input="Test it", expected_revision=attached.revision
                )
                assert (await test.wait()).text == "Hello"
                version = await client.agents.publish(
                    agent.id, expected_revision=attached.revision
                )
                assert (await client.agents.versions.list(agent.id)).items[
                    0
                ].version == version.version
                assert (
                    await client.agents.versions.get(agent.id, version.version)
                ).version == "v1"
                deployment = await client.deployments.create(
                    agent.id,
                    version=version.version,
                    environment="production",
                    expected_revision=version.agent_revision,
                )
                assert (await client.deployments.get(deployment.id)).id == DEPLOYMENT
                assert (await client.deployments.list(agent.id)).items[0].current_target
                assert (await client.model_profiles.list()).items[0].id == "gpa-text"
                result = await client.agents.invoke(agent, input="Hello")
                assert result.text == "Hello"
                assert (await client.runs.events(result.id)).items[0].kind == "started"
                assert (
                    await client.runs.pause(result.id, expected_revision=3)
                ).outcome == "pending"
                assert (
                    await client.runs.cancel(result.id, expected_revision=3)
                ).outcome == "pending"
                paused = await client.agents.pause(
                    agent.id, expected_revision=deployment.agent_revision
                )
                assert (
                    await client.agents.resume(
                        agent.id, expected_revision=paused.revision
                    )
                ).status == "ACTIVE"
            assert not http.is_closed
        assert_contract_exercised(wire)

    asyncio.run(scenario())


def test_native_base_attachment_serialization():
    from zaby_sdk import BaseAttachment

    base, table, field = uuid4(), uuid4(), uuid4()
    config = AgentConfig(
        name="Records",
        attachments=Attachments(
            bases=[
                BaseAttachment(
                    id=base,
                    name="Records",
                    access="EDIT",
                    table_ids=[table],
                    field_ids=[field],
                )
            ]
        ),
    )
    assert config.draft_payload(creating=True)["metadata"]["desktop_attachments"] == {
        "bases": [
            {
                "id": str(base),
                "name": "Records",
                "access": "EDIT",
                "table_ids": [str(table)],
                "field_ids": [str(field)],
            }
        ]
    }


def test_pending_approval_is_observable_without_being_terminal():
    from zaby_sdk.models import Run

    payload = Wire().run()
    assert not Run.model_validate(payload).pending_approval
    payload.update(status="running", pending_approval=True)
    record = Run.model_validate(payload)
    assert record.pending_approval
    assert not record.terminal
    assert record.id == RUN


def test_sync_and_async_wait_return_pending_approval():
    class ApprovalWire(Wire):
        expected_user = "test-user"

        def run(self, draft=False, completed=False):
            payload = super().run(draft, completed=False)
            if completed:
                payload.update(status="running", pending_approval=True)
            return payload

    with (
        httpx.Client(transport=httpx.MockTransport(ApprovalWire())) as http,
        Zaby(
            api_key="zk_test",
            workspace_id=WORKSPACE,
            base_url="https://zaby.test",
            http_client=http,
        ) as client,
    ):
        handle = client.runs.create(DEPLOYMENT, input="Hello", unique_id="test-user")
        assert handle.wait(timeout=1).pending_approval

    async def exercise_async():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(ApprovalWire())) as http,
            AsyncZaby(
                api_key="zk_test",
                workspace_id=WORKSPACE,
                base_url="https://zaby.test",
                http_client=http,
            ) as client,
        ):
            handle = await client.runs.create(
                DEPLOYMENT, input="Hello", unique_id="test-user"
            )
            assert (await handle.wait(timeout=1)).pending_approval

    asyncio.run(exercise_async())


def test_memory_user_validation():
    import pytest

    from zaby_sdk.resources import _run_input

    assert _run_input("hello", 100, None) == {"objective": "hello", "budget_units": 100}
    for bad in ("", " x", "x ", "a\nb", "猫" * 43):
        with pytest.raises(ValueError):
            _run_input("hello", 100, bad)


def test_hot_profile_opt_in_is_scoped_to_named_users():
    import pytest

    from zaby_sdk.resources import _run_input

    assert "hotProfile" not in _run_input("Hello", 100, "user")
    for mode in ("enable", "enable_persistent", "learn", "read", "forget"):
        assert _run_input("Hello", 100, "user", mode)["hotProfile"] == mode
        with pytest.raises(ValueError):
            _run_input("Hello", 100, None, mode)
    with pytest.raises(ValueError):
        _run_input("Hello", 100, "user", "all")

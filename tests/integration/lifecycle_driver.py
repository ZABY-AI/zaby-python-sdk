"""Opt-in bridge used by the framework's real native lifecycle runner."""

import asyncio
import inspect
import json
import os
from urllib.parse import urlsplit

from zaby_sdk import AgentConfig, AsyncZaby, Attachments, Zaby
from zaby_sdk.exceptions import APIError


async def resolved(value):
    if inspect.isawaitable(value):
        return await value
    return value


async def dispatch(client, request):
    method = request["method"]
    parts = urlsplit(request["path"]).path.removeprefix("/developer/v1/").split("/")
    body = dict(request.get("body") or {})
    body.pop("workspace_id", None)
    key = body.pop("request_key", None)
    revision = body.pop("expected_revision", None)
    if "metadata" in body:
        selections = body["metadata"].get("desktop_attachments")
        if selections and "bases" in selections:
            body["attachments"] = Attachments.model_validate(selections)
            body["metadata"].pop("desktop_attachments")
    if parts == ["agents"] and method == "POST":
        return 201, await resolved(
            client.agents.create(AgentConfig.model_validate(body), idempotency_key=key)
        )
    if len(parts) >= 2 and parts[0] == "agents":
        agent_id = parts[1]
        if len(parts) == 2:
            if method == "GET":
                return 200, await resolved(client.agents.get(agent_id))
            if method == "PUT":
                return 200, await resolved(
                    client.agents.update(
                        agent_id,
                        AgentConfig.model_validate(body),
                        expected_revision=revision,
                        idempotency_key=key,
                    )
                )
        if parts[2:] == ["validate"]:
            return 200, await resolved(
                client.agents.validate(agent_id, expected_revision=revision)
            )
        if parts[2:] == ["versions"]:
            return 201, await resolved(
                client.agents.publish(
                    agent_id, expected_revision=revision, idempotency_key=key
                )
            )
        if parts[2:] == ["deployments"]:
            return 201, await resolved(
                client.deployments.create(
                    agent_id, expected_revision=revision, idempotency_key=key, **body
                )
            )
        if parts[2:] == ["test-runs"]:
            handle = await resolved(
                client.agents.test(
                    agent_id,
                    input=body["objective"],
                    expected_revision=revision,
                    budget_units=body["budget_units"],
                    idempotency_key=key,
                )
            )
            return 202, handle.record
        if len(parts) == 4 and parts[2] == "test-runs":
            return 200, await resolved(client.runs.get(parts[3], agent_id=agent_id))
    if len(parts) == 3 and parts[0] == "deployments" and parts[2] == "runs":
        handle = await resolved(
            client.runs.create(
                parts[1],
                input=body["objective"],
                budget_units=body["budget_units"],
                idempotency_key=key,
            )
        )
        return 202, handle.record
    if len(parts) == 2 and parts[0] == "runs":
        return 200, await resolved(client.runs.get(parts[1]))
    raise ValueError("Unexpected qualification operation")


async def main():
    request = json.loads(os.environ["SDK_LIFECYCLE_REQUEST"])
    try:
        if os.environ.get("SDK_LIFECYCLE_MODE") == "async":
            async with AsyncZaby(max_retries=0) as client:
                status, result = await dispatch(client, request)
        else:
            with Zaby(max_retries=0) as client:
                status, result = await dispatch(client, request)
        print(
            json.dumps(
                {
                    "status": status,
                    "body": result.model_dump(mode="json", exclude_unset=True),
                }
            )
        )
    except APIError as error:
        print(
            json.dumps(
                {
                    "status": error.status_code,
                    "body": {"title": str(error), "request_key": error.request_key},
                }
            )
        )


if __name__ == "__main__":
    asyncio.run(main())

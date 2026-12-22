"""Register and manage a real test MCP endpoint with an installed SDK wheel."""

import json
import os
from uuid import uuid4

from zaby_sdk import McpConfig, Zaby

with Zaby() as client:
    request_key = uuid4()
    config = McpConfig(endpoint=os.environ["SDK_MCP_ENDPOINT"])
    installation = client.mcp.register(config, idempotency_key=request_key)
    assert (
        client.mcp.register(config, idempotency_key=request_key).id == installation.id
    )
    assert installation.status == "suspended"
    catalog = client.mcp.discover(
        installation.id, expected_revision=installation.revision
    )
    assert catalog.tools
    assert client.mcp.catalog(installation.id).id == catalog.id
    snapshot = client.mcp.policies(installation.id)
    policy = snapshot.policies[0]
    assert (
        not policy.enabled and policy.approval_required and policy.playground_read_only
    )
    enabled = client.mcp.enable(
        installation.id, policy, expected_revision=policy.revision
    )
    assert enabled.enabled and enabled.approval_required
    disabled = client.mcp.disable(
        installation.id, enabled, expected_revision=enabled.revision
    )
    assert not disabled.enabled
    installation = client.mcp.get(installation.id)
    assert any(item.id == installation.id for item in client.mcp.list().items)
    assert (
        client.mcp.health(
            installation.id, expected_revision=installation.revision
        ).outcome
        == "observed"
    )
    archived = client.mcp.archive(
        installation.id, expected_revision=installation.revision
    )
    assert archived.status == "archived"
    client.mcp.discover(installation.id, expected_revision=archived.revision)
    rediscovered = client.mcp.get(installation.id)
    resumed = client.mcp.resume(
        installation.id, expected_revision=rediscovered.revision
    )
    assert resumed.status == "active"
    deleted = client.mcp.delete(installation.id, expected_revision=resumed.revision)
    assert deleted.status == "deleted"
    print(
        json.dumps(
            {"installation_id": str(installation.id), "tool_id": str(policy.tool_id)}
        )
    )

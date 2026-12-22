"""Manage a human-configured MCP credential via an installed SDK wheel."""

import os
from uuid import uuid4

from zaby_sdk import Zaby

with Zaby(max_retries=0) as client:
    installation = client.mcp.get(os.environ["SDK_MCP_INSTALLATION_ID"])
    assert installation.authentication_mode == "runtime_provided"
    token = uuid4()
    catalog = client.mcp.discover(
        installation.id, expected_revision=installation.revision, idempotency_key=token
    )
    assert (
        client.mcp.discover(
            installation.id,
            expected_revision=installation.revision,
            idempotency_key=token,
        ).id
        == catalog.id
    )
    installation = client.mcp.get(installation.id)
    assert (
        client.mcp.health(
            installation.id, expected_revision=installation.revision
        ).outcome
        == "observed"
    )
    assert (
        client.mcp.resume(
            installation.id, expected_revision=installation.revision
        ).status
        == "active"
    )

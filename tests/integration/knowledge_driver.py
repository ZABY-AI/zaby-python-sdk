"""Exercise the installed SDK against the mounted knowledge runtime."""

import json
import time
from uuid import uuid4

from zaby_sdk import Zaby
from zaby_sdk.knowledge import KnowledgeConfig

with Zaby() as client:
    configuration = KnowledgeConfig(name="Developer knowledge " + uuid4().hex)
    request_key = uuid4()
    base = client.knowledge.create(configuration, idempotency_key=request_key)
    assert (
        client.knowledge.create(configuration, idempotency_key=request_key).id
        == base.id
    )
    base = client.knowledge.status(base.id, "ACTIVE", expected_revision=base.revision)
    assert any(item.id == base.id for item in client.knowledge.list().items)
    marker = "ZABY_KNOWLEDGE_" + uuid4().hex[:12]
    content = f"# Expense policy\n\nQuokka expenses are reimbursed within ten days. The Quokka reimbursement code is {marker}.\n".encode()
    upload_key = uuid4()
    completed = client.knowledge.upload(
        base.id, "policy.md", content, idempotency_key=upload_key
    )
    replay = client.knowledge.upload(
        base.id, "policy.md", content, idempotency_key=upload_key
    )
    assert replay.document.id == completed.document.id
    assert replay.ingestion.id == completed.ingestion.id
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        run = client.knowledge.ingestion(base.id, completed.ingestion.id)
        if run.status in {"SUCCEEDED", "FAILED", "DEAD_LETTERED"}:
            break
        time.sleep(0.2)
    assert run.status == "SUCCEEDED", run
    assert client.knowledge.document(base.id, completed.document.id).status == "READY"
    result = client.knowledge.search(base.id, "Quokka expenses")
    evidence = next(
        item for item in result.results if item.document_id == completed.document.id
    )
    assert "Quokka" in evidence.excerpt and evidence.citation_label
    assert client.knowledge.chunks(base.id, completed.document.id).chunks
    assert client.knowledge.citations(base.id, completed.document.id).citations
    assert marker in (
        client.knowledge.preview(base.id, completed.document.id).text or ""
    )
    print(
        json.dumps(
            {
                "knowledge_base_id": str(base.id),
                "document_id": str(completed.document.id),
                "marker": marker,
            }
        )
    )

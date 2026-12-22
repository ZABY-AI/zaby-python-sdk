"""Exercise website synchronization through the installed SDK."""

import json
import os
import time
from uuid import uuid4

from zaby_sdk import KnowledgeConfig, Zaby

with Zaby() as client:
    base = client.knowledge.create(KnowledgeConfig(name="SDK website " + uuid4().hex))
    base = client.knowledge.status(base.id, "ACTIVE", expected_revision=base.revision)
    created = client.knowledge.create_source(
        base.id,
        "Website",
        connector="WEB",
        root_url=os.environ["SDK_SITE_URL"],
        expected_revision=base.revision,
    )
    assert created.source
    source = created.source.id
    configured = client.knowledge.configure_website(
        base.id,
        source,
        os.environ["SDK_SITE_URL"],
        expected_revision=created.revision,
    )
    request = uuid4()
    queued = client.knowledge.sync_source(
        base.id,
        source,
        expected_revision=configured.revision,
        idempotency_key=request,
    )
    assert queued.crawl_run
    replay = client.knowledge.sync_source(
        base.id,
        source,
        expected_revision=configured.revision,
        idempotency_key=request,
    )
    assert replay.crawl_run and replay.crawl_run.id == queued.crawl_run.id
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        crawl = client.knowledge.crawl_run(base.id, source, queued.crawl_run.id)
        assert crawl and crawl.status != "FAILED", crawl
        evidence = client.knowledge.search(base.id, "astrolabe").results
        if crawl.status == "SUCCEEDED" and evidence:
            assert evidence[0].document_title == "Guide" and evidence[0].citation_label
            break
        time.sleep(0.2)
    else:
        raise RuntimeError("No indexed website evidence")
    print(
        json.dumps(
            {
                "knowledge_base_id": str(base.id),
                "document_id": str(evidence[0].document_id),
                "crawl_id": str(crawl.id),
            }
        )
    )

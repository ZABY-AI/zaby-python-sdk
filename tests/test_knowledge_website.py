import asyncio
import json
from uuid import uuid4

import httpx

from zaby_sdk import AsyncZaby, Zaby

WORKSPACE, BASE, SOURCE, RUN = [uuid4() for _ in range(4)]
URL = "https://docs.example.com/guide"


def handler(request):
    params = json.loads(request.content) if request.content else {}
    prefix = f"/developer/v1/knowledge-bases/{BASE}/sources"
    assert request.url.path.startswith(prefix)
    crawl_run = {"id": str(RUN), "source_id": str(SOURCE), "status": "PENDING"}
    source = {
        "id": str(SOURCE),
        "connector_type": "WEB",
        "display_name": "Docs",
        "status": "ACTIVE",
    }
    if request.method == "GET" and "crawl-runs" in request.url.path:
        return httpx.Response(200, json=crawl_run)
    if request.method == "GET":
        return httpx.Response(
            200, json={"items": [{**source, "last_crawl_run": crawl_run}]}
        )
    assert params["workspace_id"] == str(WORKSPACE)
    assert params["request_key"]
    if request.url.path == prefix:
        assert params["connector_type"] == "WEB" and params["config"]["root_url"] == URL
    elif request.url.path.endswith("/crawl"):
        assert request.method == "PATCH" and params["sync_mode"] == "MANUAL"
        assert params["root_url"] == URL and params["include_patterns"] == ["/guide"]
    else:
        assert request.url.path.endswith("/sync") and request.method == "POST"
    return httpx.Response(
        201 if request.url.path == prefix else 200,
        json={
            "id": str(BASE),
            "workspace_id": str(WORKSPACE),
            "name": "Docs",
            "status": "ACTIVE",
            "revision": 2,
            "effective_permissions": {"view": True, "edit": True, "manage": True},
            "source": source,
            "crawl_run": crawl_run if request.url.path.endswith("/sync") else None,
        },
    )


def test_sync_website_methods():
    with Zaby(
        api_key="secret",
        workspace_id=WORKSPACE,
        base_url="https://example.com",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as client:
        base = client.knowledge.create_source(
            BASE, "Docs", connector="WEB", root_url=URL, expected_revision=1
        )
        assert base.source and base.source.id == SOURCE
        client.knowledge.configure_website(
            BASE, SOURCE, URL, expected_revision=2, include_patterns=["/guide"]
        )
        result = client.knowledge.sync_source(BASE, SOURCE, expected_revision=3)
        assert result.crawl_run and result.crawl_run.id == RUN
        assert (
            client.knowledge.sources(BASE).items[0].last_crawl_run == result.crawl_run
        )


def test_async_website_methods():
    async def check():
        async with AsyncZaby(
            api_key="secret",
            workspace_id=WORKSPACE,
            base_url="https://example.com",
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        ) as client:
            await client.knowledge.create_source(
                BASE, "Docs", connector="WEB", root_url=URL, expected_revision=1
            )
            await client.knowledge.configure_website(
                BASE, SOURCE, URL, expected_revision=2, include_patterns=["/guide"]
            )
            result = await client.knowledge.sync_source(
                BASE, SOURCE, expected_revision=3
            )
            assert result.crawl_run and result.crawl_run.id == RUN
            assert (
                await client.knowledge.crawl_run(BASE, SOURCE, RUN) == result.crawl_run
            )
            assert (await client.knowledge.sources(BASE)).items[
                0
            ].last_crawl_run == result.crawl_run

    asyncio.run(check())


def test_github_repository_selection_and_reconfiguration():
    from zaby_sdk import GithubRepositoryConfig

    config = GithubRepositoryConfig(owner="example", repo="private", root_path="docs")
    requests = []

    def github_handler(request):
        body = json.loads(request.content)
        requests.append((request.method, request.url.path, body))
        return httpx.Response(
            201 if request.method == "POST" else 200,
            json={
                "id": str(BASE),
                "workspace_id": str(WORKSPACE),
                "name": "Docs",
                "status": "ACTIVE",
                "revision": 2,
                "effective_permissions": {"view": True, "edit": True, "manage": True},
                "source": {
                    "id": str(SOURCE),
                    "connector_type": "REPOSITORY",
                    "display_name": "Docs",
                    "status": "ACTIVE",
                    "auth_mode": "VAULT",
                    "config_revision": 1,
                },
            },
        )

    with Zaby(
        api_key="secret",
        workspace_id=WORKSPACE,
        base_url="https://example.com",
        http_client=httpx.Client(transport=httpx.MockTransport(github_handler)),
    ) as client:
        result = client.knowledge.create_github_source(
            BASE, "Docs", config, expected_revision=1
        )
        assert result.source and result.source.auth_mode == "VAULT"
        client.knowledge.configure_github_source(
            BASE, SOURCE, config, expected_revision=2
        )
    assert requests[0][0] == "POST"
    assert requests[0][2]["connector_type"] == "REPOSITORY"
    assert requests[0][2]["auth_mode"] == "VAULT"
    assert requests[0][2]["config"] == config.model_dump()
    assert requests[1][0] == "PATCH"
    assert requests[1][1].endswith(f"/sources/{SOURCE}/github")
    assert requests[1][2]["config"] == config.model_dump()

    async def check_async():
        async with AsyncZaby(
            api_key="secret",
            workspace_id=WORKSPACE,
            base_url="https://example.com",
            http_client=httpx.AsyncClient(
                transport=httpx.MockTransport(github_handler)
            ),
        ) as client:
            result = await client.knowledge.create_github_source(
                BASE, "Docs", config, expected_revision=1
            )
            assert result.source and result.source.auth_mode == "VAULT"
            await client.knowledge.configure_github_source(
                BASE, SOURCE, config, expected_revision=2
            )

    asyncio.run(check_async())
    assert [request[0] for request in requests[2:]] == ["POST", "PATCH"]
    assert all(request[2]["config"] == config.model_dump() for request in requests[2:])

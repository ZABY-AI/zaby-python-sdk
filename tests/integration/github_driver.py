"""Installed SDK bridge for mounted GitHub repository source qualification."""

import json
import os
from urllib.parse import urlsplit

from zaby_sdk import GithubRepositoryConfig, Zaby
from zaby_sdk.exceptions import APIError

request = json.loads(os.environ["SDK_GITHUB_REQUEST"])
parts = urlsplit(request["path"]).path.removeprefix("/developer/v1/").split("/")
body = request.get("body") or {}
method = request["method"]
try:
    with Zaby(max_retries=0) as client:
        if method == "POST" and parts[2:] == ["sources"]:
            result = client.knowledge.create_github_source(
                parts[1],
                body["display_name"],
                GithubRepositoryConfig.model_validate(body["config"]),
                expected_revision=body["expected_revision"],
                idempotency_key=body["request_key"],
            )
            status = 201
        elif method == "PATCH" and parts[-1] == "github":
            result = client.knowledge.configure_github_source(
                parts[1],
                parts[3],
                GithubRepositoryConfig.model_validate(body["config"]),
                expected_revision=body["expected_revision"],
                idempotency_key=body["request_key"],
            )
            status = 200
        elif method == "POST" and parts[-1] == "sync":
            result = client.knowledge.sync_source(
                parts[1],
                parts[3],
                expected_revision=body["expected_revision"],
                idempotency_key=body["request_key"],
            )
            status = 200
        elif method == "GET" and parts[-2] == "crawl-runs":
            result = client.knowledge.crawl_run(parts[1], parts[3], parts[-1])
            status = 200
        else:
            raise ValueError("Unexpected GitHub source qualification route")
        print(
            json.dumps(
                {
                    "status": status,
                    "body": result.model_dump(mode="json", exclude_unset=True),
                }
            )
        )
except APIError as error:
    print(json.dumps({"status": error.status_code, "body": {"title": str(error)}}))

import json
from uuid import uuid4

import httpx

from zaby_sdk import create_user_token


def test_browser_grant(monkeypatch):
    keys = []
    family = uuid4()
    customer = uuid4()

    def send(client, request, **kwargs):
        assert str(request.url) == "https://api.test/api/v1/runtime/apps/app42/tokens"
        assert request.headers["X-Zaby-Provisioning-Credential"] == "zep_test"
        assert "authorization" not in request.headers
        assert "origin" not in request.headers
        assert json.loads(request.content) == {
            "external_user_id": "42",
            "channel": "BROWSER",
            "origin": "https://app.test",
            "display_name": "",
            "scopes": ["runtime:run"],
        }
        keys.append(request.headers["Idempotency-Key"])
        if len(keys) == 1:
            return httpx.Response(503)
        return httpx.Response(
            201,
            json={
                "token": "zrg_test",
                "expires_at": "2026-12-28T10:30:00Z",
                "family_id": str(family),
                "customer_id": str(customer),
            },
        )

    monkeypatch.setattr(httpx.Client, "send", send)
    monkeypatch.setenv("ZABY_API_URL", "https://api.test")
    monkeypatch.setenv("ZABY_APP_PUBLIC_KEY", "app42")
    monkeypatch.setenv("ZABY_PROVISIONING_CREDENTIAL", "zep_test")
    grant = create_user_token("42", origin="https://app.test")
    assert keys[0] == keys[1] != ""
    assert grant.token == "zrg_test"
    assert grant.family_id == family
    assert grant.customer_id == customer
    assert grant.expires_at.hour == 10
    assert grant.token not in repr(grant)

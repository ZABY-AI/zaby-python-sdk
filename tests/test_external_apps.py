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


def test_server_grant(monkeypatch):
    import pytest

    def send(client, request, **kwargs):
        body = json.loads(request.content)
        assert body["channel"] == "SERVER"
        assert body["origin"] == ""
        assert body["external_user_id"] == "qa"
        assert "origin" not in request.headers
        return httpx.Response(
            201,
            json={
                "token": "zrg_test",
                "expires_at": "2027-01-01T00:00:00Z",
                "family_id": str(uuid4()),
                "customer_id": str(uuid4()),
            },
        )

    monkeypatch.setattr(httpx.Client, "send", send)
    monkeypatch.setenv("ZABY_API_URL", "https://api.test")
    monkeypatch.setenv("ZABY_APP_PUBLIC_KEY", "app42")
    monkeypatch.setenv("ZABY_PROVISIONING_CREDENTIAL", "zep_test")
    with pytest.raises(ValueError):
        create_user_token("qa")
    with pytest.raises(ValueError):
        create_user_token("qa", channel="SERVER", origin="https://app.test")
    assert create_user_token("qa", channel="SERVER").token == "zrg_test"


def test_server_rotation(monkeypatch):
    from zaby_sdk import ExternalApp, UserToken

    sessions = []
    run = uuid4()

    def send(client, request, **kwargs):
        assert request.headers["authorization"] == "Bearer zrg_test"
        assert "x-zaby-provisioning-credential" not in request.headers
        path = "/api/v1/runtime/apps/app42/runs"
        if request.method == "POST":
            assert request.url.path == path
            body = json.loads(request.content)
            assert body["input"] == {"text": "hello"}
            assert body["use_case_key"] == ("docs", "tools", "writer")[len(sessions)]
            if sessions:
                assert "customer_report" not in body
                assert body["hot_profile"] == (
                    "read" if len(sessions) == 1 else "enable_persistent"
                )
            else:
                assert body["customer_report"] == report
                assert "hot_profile" not in body
            sessions.append(body["external_session_id"])
            assert request.headers["idempotency-key"] == sessions[-1]
            return httpx.Response(
                202, json={"run_id": str(run), "session_id": sessions[-1]}
            )
        assert request.url.path == f"{path}/{run}"
        return httpx.Response(
            200,
            json={
                "run_id": str(run),
                "session_id": sessions[-1],
                "status": "completed",
                "output": "ok",
            },
        )

    monkeypatch.setattr(httpx.Client, "send", send)
    grant = UserToken.model_validate(
        {
            "token": "zrg_test",
            "expires_at": "2027-01-01T00:00:00Z",
            "family_id": uuid4(),
            "customer_id": uuid4(),
        }
    )
    app = ExternalApp(grant, public_key="app42", base_url="https://api.test")
    report = {"field": "label", "value": {"value": "violet", "unit": None}}
    for route in ("docs", "tools", "writer"):
        result = app.start_run(
            route,
            "hello",
            hot_profile={"tools": "read", "writer": "enable_persistent"}.get(route),
            customer_report=report if route == "docs" else None,
        )
        assert app.get_run(result.run_id).output == "ok"
    assert len(set(sessions)) == 3

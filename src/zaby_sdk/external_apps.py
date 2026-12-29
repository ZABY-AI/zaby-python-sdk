"""Server-side issuance of External App runtime grants."""

import os
from collections.abc import Sequence
from typing import Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, Field

from ._transport import Request, SyncTransport
from .client import _settings
from .exceptions import ConfigurationError
from .generated_images import GeneratedImage


class UserToken(BaseModel):
    token: str = Field(repr=False, min_length=1)
    expires_at: AwareDatetime
    family_id: UUID
    customer_id: UUID


def _app_key(public_key: str | None) -> str:
    public_key = public_key or os.getenv("ZABY_APP_PUBLIC_KEY")
    if (
        not public_key
        or public_key in (".", "..")
        or any(c in public_key for c in "/?#%\\")
    ):
        raise ConfigurationError("Set a valid public_key or ZABY_APP_PUBLIC_KEY")
    return public_key


def create_user_token(
    external_user_id: str,
    *,
    origin: str = "",
    channel: Literal["BROWSER", "SERVER"] = "BROWSER",
    public_key: str | None = None,
    provisioning_credential: str | None = None,
    base_url: str | None = None,
    scopes: Sequence[str] = ("runtime:run",),
    display_name: str = "",
    idempotency_key: str | None = None,
) -> UserToken:
    """Issue a runtime grant for a user authenticated by your backend."""
    public_key = _app_key(public_key)
    credential = provisioning_credential or os.getenv("ZABY_PROVISIONING_CREDENTIAL")
    if not credential or not credential.strip():
        raise ConfigurationError(
            "Set provisioning_credential or ZABY_PROVISIONING_CREDENTIAL"
        )
    if channel not in ("SERVER", "BROWSER"):
        raise ValueError("Unsupported channel")
    if channel == "SERVER" and origin:
        raise ValueError("SERVER grants cannot have an origin")
    if not external_user_id.strip() or (channel == "BROWSER" and not origin.strip()):
        raise ValueError("origin and external_user_id are required")
    if isinstance(scopes, str):
        raise TypeError("Pass scopes as a sequence of scope names")
    credential, url, _ = _settings(credential, base_url, None, False)
    key = str(uuid4()) if idempotency_key is None else idempotency_key
    request = Request(
        "POST",
        f"/api/v1/runtime/apps/{public_key}/tokens",
        headers={"Idempotency-Key": key},
        credential_header="X-Zaby-Provisioning-Credential",
        request_key=key,
        body={
            "external_user_id": external_user_id,
            "display_name": display_name,
            "channel": channel,
            "origin": origin,
            "scopes": list(scopes),
        },
    )
    transport = SyncTransport(url, credential, 2, 30)
    try:
        return transport.request(request, UserToken)
    finally:
        transport.close()


class ExternalRun(BaseModel):
    generated_images: tuple[GeneratedImage, ...] = ()
    run_id: UUID
    session_id: UUID
    status: str | None = None
    output: str | None = None


class ExternalApp:
    """Run text conversations using a SERVER grant for one app customer."""

    def __init__(
        self,
        grant: UserToken,
        *,
        public_key: str | None = None,
        base_url: str | None = None,
    ):
        self._path = f"/api/v1/runtime/apps/{_app_key(public_key)}/runs"
        self._token, self._url, _ = _settings(grant.token, base_url, None, False)

    def _request(self, request: Request) -> ExternalRun:
        transport = SyncTransport(self._url, self._token, 2, 30)
        try:
            return transport.request(request, ExternalRun)
        finally:
            transport.close()

    def start_run(
        self,
        use_case_key: str,
        text: str,
        *,
        external_session_id: str | None = None,
        hot_profile: str | None = None,
        customer_report: dict[str, object] | None = None,
        memory_scope: dict[str, str] | None = None,
        idempotency_key: str | None = None,
    ) -> ExternalRun:
        """Start a fresh session by default. Reuse both IDs when retrying a submission."""
        if hot_profile is not None and (
            hot_profile
            not in ("enable", "enable_persistent", "learn", "read", "forget")
            or customer_report is not None
            or memory_scope is not None
        ):
            raise ValueError("Invalid hot_profile mode or conflicting memory input")
        if not use_case_key.strip() or not text.strip():
            raise ValueError("use_case_key and text are required")
        key = idempotency_key if idempotency_key is not None else str(uuid4())
        session = external_session_id if external_session_id is not None else key
        if not key.strip() or not session.strip():
            raise ValueError("Empty request or session ID")
        return self._request(
            Request(
                "POST",
                self._path,
                headers={"Idempotency-Key": key},
                request_key=key,
                body={
                    "use_case_key": use_case_key,
                    "external_session_id": session,
                    "input": {"text": text},
                    **({"hot_profile": hot_profile} if hot_profile is not None else {}),
                    **(
                        {"customer_report": customer_report}
                        if customer_report is not None
                        else {}
                    ),
                    **(
                        {"memory_scope": memory_scope}
                        if memory_scope is not None
                        else {}
                    ),
                },
            )
        )

    def get_run(self, run_id: UUID | str) -> ExternalRun:
        """Read the current status and output of this customer's run."""
        return self._request(Request("GET", f"{self._path}/{UUID(str(run_id))}"))

"""Server-side issuance of External App browser grants."""

import os
from collections.abc import Sequence
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, Field

from ._transport import Request, SyncTransport
from .client import _settings
from .exceptions import ConfigurationError


class UserToken(BaseModel):
    token: str = Field(repr=False, min_length=1)
    expires_at: AwareDatetime
    family_id: UUID
    customer_id: UUID


def create_user_token(
    external_user_id: str,
    *,
    origin: str,
    public_key: str | None = None,
    provisioning_credential: str | None = None,
    base_url: str | None = None,
    scopes: Sequence[str] = ("runtime:run",),
    display_name: str = "",
    idempotency_key: str | None = None,
) -> UserToken:
    """Issue a browser grant for a user authenticated by your backend."""
    public_key = public_key or os.getenv("ZABY_APP_PUBLIC_KEY")
    if (
        not public_key
        or public_key in (".", "..")
        or any(c in public_key for c in "/?#%\\")
    ):
        raise ConfigurationError("Set a valid public_key or ZABY_APP_PUBLIC_KEY")
    credential = provisioning_credential or os.getenv("ZABY_PROVISIONING_CREDENTIAL")
    if not credential or not credential.strip():
        raise ConfigurationError(
            "Set provisioning_credential or ZABY_PROVISIONING_CREDENTIAL"
        )
    if not origin.strip() or not external_user_id.strip():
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
            "channel": "BROWSER",
            "origin": origin,
            "scopes": list(scopes),
        },
    )
    transport = SyncTransport(url, credential, 2, 30)
    try:
        return transport.request(request, UserToken)
    finally:
        transport.close()

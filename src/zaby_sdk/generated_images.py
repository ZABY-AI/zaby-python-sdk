"""Private, inline generated images returned with authenticated run results."""

from base64 import b64decode
from binascii import Error
from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class GeneratedImage(BaseModel):
    """A verified image. Call read() to get bytes without a separate public URL."""

    model_config = ConfigDict(frozen=True)
    mime_type: Literal["image/jpeg", "image/png", "image/webp"]
    width: int = Field(gt=0, le=8192)
    height: int = Field(gt=0, le=8192)
    sha256: str = Field(pattern="^[a-f0-9]{64}$")
    data_base64: SecretStr = Field(repr=False)

    def read(self) -> bytes:
        encoded = self.data_base64.get_secret_value()
        if len(encoded) > 11_184_812:
            raise ValueError("Generated image exceeds the permitted size")
        try:
            data = b64decode(encoded, validate=True)
        except (Error, ValueError):
            raise ValueError("Malformed generated image") from None
        if (
            not data
            or len(data) > 8 * 1024 * 1024
            or sha256(data).hexdigest() != self.sha256
        ):
            raise ValueError("Generated image digest mismatch")
        return data

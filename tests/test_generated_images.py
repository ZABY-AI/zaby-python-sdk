from base64 import b64encode
from hashlib import sha256

import pytest

from zaby_sdk import GeneratedImage
from zaby_sdk.external_apps import ExternalRun
from zaby_sdk.models import Run


def test_private_image_bytes():
    data = b"private fixture"
    encoded = b64encode(data).decode()
    fields = {
        "mime_type": "image/png",
        "width": 1,
        "height": 1,
        "sha256": sha256(data).hexdigest(),
    }
    image = GeneratedImage(**fields, data_base64=encoded)
    assert image.read() == data
    assert encoded not in repr(image)
    assert encoded not in image.model_dump_json()
    for invalid in ["!", b64encode(b"tampered").decode()]:
        with pytest.raises(ValueError):
            GeneratedImage(**fields, data_base64=invalid).read()


@pytest.mark.parametrize("model", [Run, ExternalRun])
def test_text_only_default(model):
    assert model.model_fields["generated_images"].default == ()

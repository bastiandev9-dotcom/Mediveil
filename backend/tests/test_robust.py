"""Tests for the robust DCT-QIM codec."""

import io
import json

import pytest
from PIL import Image

from app.core import robust
from helpers import RECORD, color_phantom, phantom

PAYLOAD = json.dumps(RECORD).encode()


def test_roundtrip_grayscale():
    img = phantom()
    stego, capacity, used, copies = robust.embed(img, PAYLOAD, "pw", parity=128)
    assert used <= capacity
    assert copies >= 1
    assert stego.mode == "L"
    assert robust.extract(stego, "pw") == PAYLOAD


def test_roundtrip_color():
    img = color_phantom()
    stego, _, _, _ = robust.embed(img, PAYLOAD, "pw", parity=128)
    assert stego.mode == "RGB"
    assert robust.extract(stego, "pw") == PAYLOAD


def test_survives_jpeg50():
    img = phantom()
    stego, _, _, _ = robust.embed(img, PAYLOAD, "pw", parity=128)
    buf = io.BytesIO()
    stego.save(buf, format="JPEG", quality=50)
    buf.seek(0)
    attacked = Image.open(buf).convert("L")
    result = robust.extract_lenient(attacked, "pw")
    assert result.hash_valid, result.error


def test_capacity_error_on_small_image():
    with pytest.raises(robust.CapacityError):
        robust.embed(Image.new("L", (64, 64), 128), PAYLOAD, None)

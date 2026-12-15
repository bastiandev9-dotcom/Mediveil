"""End-to-end tests for the medical case."""

import io

import numpy as np
import pytest
from PIL import Image

from app.core import medical, robust
from helpers import MESSAGE, color_phantom, phantom


def jpeg_roundtrip(image: Image.Image, quality: int = 70) -> Image.Image:
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert(image.mode)


def test_embed_extract_roundtrip():
    out = medical.embed_message(phantom(), MESSAGE, "pw")
    assert out.encrypted
    ext = medical.extract_message(out.stego, "pw")
    assert ext.ok, ext.error
    assert ext.hash_valid
    assert ext.message == MESSAGE


def test_color_embed_extract_roundtrip():
    out = medical.embed_message(color_phantom(), MESSAGE, "pw")
    assert out.stego.mode == "RGB"
    ext = medical.extract_message(out.stego, "pw")
    assert ext.ok, ext.error
    assert ext.message == MESSAGE


def test_wrong_password_fails():
    out = medical.embed_message(phantom(), MESSAGE, "benar")
    ext = medical.extract_message(out.stego, "salah")
    assert not ext.ok
    assert not ext.hash_valid


def test_no_payload_on_clean_image():
    ext = medical.extract_message(phantom(), None)
    assert not ext.ok
    assert ext.message is None


def test_capacity_error_when_too_small():
    with pytest.raises(robust.CapacityError):
        medical.embed_message(Image.new("L", (8, 8), 128), MESSAGE, None)


def test_compare_stego_survives_jpeg():
    out = medical.embed_message(phantom(), MESSAGE, None)
    compressed = jpeg_roundtrip(out.stego)
    result = medical.compare_stego(out.stego, compressed, None)
    assert result.original.ok
    assert result.image["same_size"]
    assert result.image["mse"] > 0
    assert result.modified.hash_valid
    assert result.verdict == "utuh"


def test_compare_stego_detects_heavy_modification():
    out = medical.embed_message(phantom(), MESSAGE, None)
    arr = np.asarray(out.stego).astype(np.int16)
    rng = np.random.default_rng(9)
    noisy = np.clip(arr + rng.integers(-80, 81, arr.shape), 0, 255).astype(np.uint8)
    modified = Image.fromarray(noisy, out.stego.mode)
    result = medical.compare_stego(out.stego, modified, None)
    assert result.original.ok
    assert not result.modified.hash_valid
    assert result.verdict in {
        "berbeda",
        "gagal_ekstraksi",
        "tidak_terverifikasi",
    }


def test_compare_stego_identical():
    out = medical.embed_message(phantom(), MESSAGE, None)
    result = medical.compare_stego(out.stego, out.stego, None)
    assert result.verdict == "utuh"
    assert result.image["mse"] == 0.0
    assert result.ber == 0.0

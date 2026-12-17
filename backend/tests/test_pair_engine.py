"""Tests for the LSB / PVD / hybrid pair engine."""

import numpy as np
import pytest
from PIL import Image

from app.core import packet, pair_engine, roi


def noise_image(size: int = 128, seed: int = 1) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, (size, size), dtype=np.uint8), "L")


def color_noise_image(size: int = 128, seed: int = 1) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(
        rng.integers(0, 256, (size, size, 3), dtype=np.uint8), "RGB"
    )


@pytest.mark.parametrize("method", ["lsb", "pvd", "hybrid"])
@pytest.mark.parametrize("factory", [noise_image, color_noise_image])
def test_roundtrip(method: str, factory):
    img = factory()
    payload = packet.encode(b"data pasien fiktif", "pw", )
    out = pair_engine.embed(img, payload, method, None, "pw")
    raw = pair_engine.extract_packet(out, method, None, "pw")
    assert packet.open_packet(packet.decode(raw), "pw") == b"data pasien fiktif"


@pytest.mark.parametrize("method", ["lsb", "pvd", "hybrid"])
def test_roi_untouched(method: str):
    img = noise_image()
    mask = roi.auto_mask(np.asarray(img))
    payload = packet.encode(b"roi test", "pw")
    out = pair_engine.embed(img, payload, method, mask, "pw")
    assert np.array_equal(np.asarray(img)[mask], np.asarray(out)[mask])


def test_capacity_and_error():
    img = noise_image(16)
    capacity = pair_engine.capacity_bits(img, "lsb")
    assert capacity == 16 * 16
    with pytest.raises(pair_engine.CapacityError):
        pair_engine.embed(img, b"\x00" * (capacity // 8 + 10), "lsb")

"""Tests for the LSB embedding engine."""

import numpy as np
import pytest
from PIL import Image

from app.core import packet, stego


def noise_image(size: int = 128, seed: int = 1) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, (size, size), dtype=np.uint8), "L")


def color_noise_image(size: int = 128, seed: int = 1) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(
        rng.integers(0, 256, (size, size, 3), dtype=np.uint8), "RGB"
    )


def test_roundtrip_grayscale():
    img = noise_image()
    payload = packet.encode(b"pesan medis", "pw")
    out = stego.embed(img, payload, "pw")
    assert out.mode == "L"
    raw = stego.extract_packet(out, "pw")
    assert packet.open_packet(packet.decode(raw), "pw") == b"pesan medis"


def test_roundtrip_color():
    img = color_noise_image()
    payload = packet.encode(b"pesan warna", "pw")
    out = stego.embed(img, payload, "pw")
    assert out.mode == "RGB"
    raw = stego.extract_packet(out, "pw")
    assert packet.open_packet(packet.decode(raw), "pw") == b"pesan warna"


def test_color_capacity_triples():
    gray = noise_image()
    color = color_noise_image()
    assert stego.capacity_bits(color) == 3 * stego.capacity_bits(gray)


def test_capacity_enforced():
    img = noise_image(16)
    cap = stego.capacity_bits(img)
    with pytest.raises(stego.CapacityError):
        stego.embed(img, b"\x00" * (cap // 8 + 10))


def test_password_changes_order():
    img = noise_image()
    payload = packet.encode(b"abc", "satu")
    stego1 = stego.embed(img, payload, "satu")
    stego2 = stego.embed(img, payload, "dua")
    assert not np.array_equal(np.asarray(stego1), np.asarray(stego2))
    with pytest.raises((ValueError, stego.CapacityError)):
        stego.extract_packet(stego1, "dua")

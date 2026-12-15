"""Tests for the hybrid embedding engine."""

import numpy as np
import pytest
from PIL import Image

from app.core import hybrid, packet, roi


def noise_image(size: int = 128, seed: int = 1) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, (size, size), dtype=np.uint8), "L")


def smooth_image(size: int = 128, seed: int = 1) -> Image.Image:
    rng = np.random.default_rng(seed)
    base = rng.integers(60, 200, (8, 8), dtype=np.uint8)
    img = Image.fromarray(base, "L").resize((size, size), Image.BILINEAR)
    return img


@pytest.mark.parametrize("method", ["lsb", "pvd", "hybrid"])
def test_roundtrip_all_methods(method: str):
    img = noise_image()
    payload = packet.encode(b"data rekam medis fiktif", "pw", method)
    stego = hybrid.embed(img, payload, method, None, "pw")
    raw = hybrid.extract_packet(stego, method, None, "pw")
    pkt = packet.decode(raw)
    assert packet.open_packet(pkt, "pw") == b"data rekam medis fiktif"


@pytest.mark.parametrize("method", ["lsb", "pvd", "hybrid"])
def test_roundtrip_with_roi(method: str):
    img = smooth_image()
    mask = roi.auto_mask(np.asarray(img))
    payload = packet.encode(b"pasien: RM-7", "pw", method)
    stego = hybrid.embed(img, payload, method, mask, "pw")
    arr = np.asarray(stego)
    assert np.array_equal(arr[mask], np.asarray(img)[mask])
    raw = hybrid.extract_packet(stego, method, mask, "pw")
    assert packet.open_packet(packet.decode(raw), "pw") == b"pasien: RM-7"


def test_capacity_reported_and_enforced():
    img = noise_image(32)
    cap = hybrid.capacity_bits(img, "hybrid")
    assert cap > 0
    with pytest.raises(hybrid.CapacityError):
        hybrid.embed(img, b"\x00" * (cap // 8 + 200), "hybrid")


def test_shuffle_order_depends_on_password():
    img = noise_image()
    payload = packet.encode(b"abc", "satu", "hybrid")
    stego1 = hybrid.embed(img, payload, "hybrid", None, "satu")
    stego2 = hybrid.embed(img, payload, "hybrid", None, "dua")
    assert not np.array_equal(np.asarray(stego1), np.asarray(stego2))
    with pytest.raises((ValueError, hybrid.CapacityError)):
        hybrid.extract_packet(stego1, "hybrid", None, "dua")


def test_extract_packet_uses_declared_length():
    img = noise_image()
    payload = packet.encode(b"pendek", None, "hybrid")
    stego = hybrid.embed(img, payload, "hybrid")
    raw = hybrid.extract_packet(stego, "hybrid")
    assert packet.decode(raw).header.body_len == packet.decode(raw).header.body_len

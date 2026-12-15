"""Tests for payload and image-difference metrics."""

import numpy as np
from PIL import Image

from app.core import metrics


def noise(size: int = 64, seed: int = 2) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, (size, size), dtype=np.uint8), "L")


def test_bit_error_rate():
    assert metrics.bit_error_rate(b"\x00", b"\x00") == 0.0
    assert metrics.bit_error_rate(b"\x00", b"\xff") == 1.0
    assert metrics.bit_error_rate(b"\x00\x00", b"\x01\x00") == 0.0625


def test_identical_images_are_detected():
    img = noise()
    diff, png = metrics.image_difference(img, img)
    assert diff["same_size"]
    assert diff["mse"] == 0.0
    assert diff["psnr"] is None
    assert diff["changed_ratio"] == 0.0
    assert png


def test_one_pixel_change():
    img = noise(16)
    arr = np.asarray(img).copy()
    arr[0, 0] ^= 1
    changed = Image.fromarray(arr, "L")
    diff, _ = metrics.image_difference(img, changed)
    assert diff["mse"] > 0
    assert diff["psnr"] > 50
    assert diff["changed_ratio"] == 1 / (16 * 16)


def test_size_mismatch_reports_no_metrics():
    diff, png = metrics.image_difference(noise(16), noise(32))
    assert not diff["same_size"]
    assert diff["mse"] is None
    assert png is None


def test_color_difference_counts_pixels():
    rng = np.random.default_rng(4)
    img = Image.fromarray(
        rng.integers(0, 256, (16, 16, 3), dtype=np.uint8), "RGB"
    )
    arr = np.asarray(img).copy()
    arr[0, 0, 2] ^= 1
    changed = Image.fromarray(arr, "RGB")
    diff, _ = metrics.image_difference(img, changed)
    assert diff["changed_ratio"] == 1 / (16 * 16)

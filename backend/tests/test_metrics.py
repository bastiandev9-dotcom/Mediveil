"""Tests for metrics and attack simulations."""

import numpy as np
from PIL import Image

from app.core import attacks, metrics


def noise(size: int = 64, seed: int = 2) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, (size, size), dtype=np.uint8), "L")


def test_identical_images_are_perfect():
    img = noise()
    m = metrics.image_metrics(img, img)
    assert m["mse"] == 0
    assert m["psnr"] == float("inf")
    assert m["ssim"] == 1.0


def test_small_change_has_high_psnr():
    img = noise()
    arr = np.asarray(img).copy()
    arr[0, 0] ^= 1
    changed = Image.fromarray(arr, "L")
    m = metrics.image_metrics(img, changed)
    assert m["psnr"] > 50
    assert 0 < m["ssim"] <= 1


def test_color_metrics():
    rng = np.random.default_rng(3)
    img = Image.fromarray(
        rng.integers(0, 256, (64, 64, 3), dtype=np.uint8), "RGB"
    )
    arr = np.asarray(img).copy()
    arr[0, 0, 0] ^= 1
    changed = Image.fromarray(arr, "RGB")
    m = metrics.image_metrics(img, changed)
    assert m["psnr"] > 50
    assert 0 < m["ssim"] <= 1
    assert metrics.diff_image(img, changed).mode == "RGB"


def test_bit_error_rate():
    assert metrics.bit_error_rate(b"\x00", b"\x00") == 0.0
    assert metrics.bit_error_rate(b"\x00", b"\xff") == 1.0
    assert metrics.bit_error_rate(b"\x00\x00", b"\x01\x00") == 0.0625


def test_bpp():
    img = noise(10)
    assert metrics.bpp(100, img) == 1.0


def test_all_attacks_preserve_shape():
    img = noise()
    for name in attacks.ATTACKS:
        out = attacks.apply(name, img)
        assert out.size == img.size
        assert out.mode == "L"


def test_unknown_attack_rejected():
    try:
        attacks.apply("nope", noise())
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("unknown attack should fail")

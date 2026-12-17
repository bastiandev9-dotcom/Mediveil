"""Tests for ROI masking."""

import io

import numpy as np
from PIL import Image

from app.core import roi


def gradient(size: int = 128) -> np.ndarray:
    ramp = np.linspace(0, 255, size, dtype=np.uint8)
    return np.tile(ramp, (size, 1))


def test_otsu_splits_dark_and_bright():
    arr = np.concatenate([np.full(100, 20, np.uint8), np.full(100, 220, np.uint8)])
    assert 20 <= roi.otsu_threshold(arr.reshape(1, -1)) <= 220


def test_auto_mask_is_stable_under_lsb_noise():
    arr = gradient()
    mask = roi.auto_mask(arr)
    rng = np.random.default_rng(3)
    noisy = arr.copy()
    noisy[~mask] = (noisy[~mask] & 0xFE) | rng.integers(0, 2, noisy[~mask].shape, dtype=np.uint8)
    assert np.array_equal(mask, roi.auto_mask(noisy))


def test_auto_mask_candidates_include_base():
    arr = gradient()
    candidates = roi.auto_mask_candidates(arr)
    assert any(np.array_equal(c, roi.auto_mask(arr)) for c in candidates)


def test_load_mask_validates_size():
    buf = io.BytesIO()
    Image.fromarray(np.zeros((10, 10), np.uint8), "L").save(buf, format="PNG")
    try:
        roi.load_mask(buf.getvalue(), (20, 20))
    except ValueError as exc:
        assert "ukuran mask" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("size mismatch should fail")


def test_manual_mask_roundtrip():
    arr = gradient(16)
    mask = np.zeros_like(arr, dtype=bool)
    mask[:, :8] = True
    buf = io.BytesIO()
    Image.fromarray((mask * 255).astype(np.uint8), "L").save(buf, format="PNG")
    loaded = roi.load_mask(buf.getvalue(), arr.shape)
    assert np.array_equal(loaded, mask)


def test_overlay_tints_roi():
    arr = gradient(16)
    mask = np.zeros_like(arr, dtype=bool)
    mask[:4, :4] = True
    rgb = roi.overlay(arr, mask)
    assert rgb.shape == (16, 16, 3)
    assert rgb[0, 0, 0] > arr[0, 0]


def test_overlay_tints_color_roi():
    arr = np.zeros((16, 16, 3), dtype=np.uint8)
    arr[..., 0] = 100
    mask = np.zeros((16, 16), dtype=bool)
    mask[:4, :4] = True
    rgb = roi.overlay(arr, mask)
    assert rgb.shape == (16, 16, 3)
    assert rgb[0, 0, 0] > arr[0, 0, 0]
    assert np.array_equal(rgb[8, 8], arr[8, 8])

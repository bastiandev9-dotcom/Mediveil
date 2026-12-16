"""Shared image helpers for the test suite."""

from __future__ import annotations

import io

import numpy as np
from PIL import Image

MESSAGE = "Data pasien fiktif: RM-2026-001, diagnosis pneumonia"

RECORD = {
    "name": "Budi Fiktif",
    "medical_record_id": "RM-2026-001",
    "age": 55,
    "sex": "L",
    "diagnosis": "Pneumonia lobus kanan",
    "lab_results": "Leukosit 12.000",
    "notes": "Data fiktif untuk pengujian",
}


def phantom(size: int = 1024, seed: int = 5) -> Image.Image:
    """Synthetic chest-like phantom: bright border, dark lung fields."""
    rng = np.random.default_rng(seed)
    arr = np.full((size, size), 180, dtype=np.uint8)
    yy, xx = np.mgrid[0:size, 0:size]
    left = ((xx - size * 0.35) ** 2 / (size * 0.18) ** 2 + (yy - size * 0.5) ** 2 / (size * 0.28) ** 2) < 1
    right = ((xx - size * 0.65) ** 2 / (size * 0.18) ** 2 + (yy - size * 0.5) ** 2 / (size * 0.28) ** 2) < 1
    arr[left | right] = 40
    arr += rng.integers(0, 8, arr.shape, dtype=np.uint8)
    return Image.fromarray(arr, "L")


def color_phantom(size: int = 1024, seed: int = 5) -> Image.Image:
    """Synthetic skin-like RGB image: brown base with a darker lesion."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size]
    arr = np.zeros((size, size, 3), dtype=np.int16)
    arr[..., 0] = 205
    arr[..., 1] = 160
    arr[..., 2] = 140
    lesion = ((xx - size * 0.5) ** 2 + (yy - size * 0.5) ** 2) < (size * 0.18) ** 2
    arr[lesion] = [95, 45, 40]
    arr += rng.integers(-8, 9, arr.shape, dtype=np.int16)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def png_bytes(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()

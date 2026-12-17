"""Payload and image-quality metrics."""

from __future__ import annotations

import io

import numpy as np
from PIL import Image
from skimage.metrics import structural_similarity as ssim


def bit_error_rate(expected: bytes, got: bytes) -> float:
    """Fraction of differing bits between two byte strings (0.0 - 1.0)."""
    a = np.frombuffer(expected, dtype=np.uint8)
    b = np.frombuffer(got, dtype=np.uint8)
    n = min(len(a), len(b))
    if n == 0:
        return 0.0
    diff = a[:n] ^ b[:n]
    return float(np.unpackbits(diff).mean())


def _aligned(
    original: Image.Image, stego: Image.Image
) -> tuple[np.ndarray, np.ndarray]:
    if original.mode == "RGB" or stego.mode == "RGB":
        original, stego = original.convert("RGB"), stego.convert("RGB")
    else:
        original, stego = original.convert("L"), stego.convert("L")
    return (
        np.asarray(original, dtype=np.float64),
        np.asarray(stego, dtype=np.float64),
    )


def mse(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.mean((a - b) ** 2))


def psnr(a: np.ndarray, b: np.ndarray) -> float | None:
    err = mse(a, b)
    if err == 0:
        return None
    return float(10.0 * np.log10((255.0**2) / err))


def ssim_index(a: np.ndarray, b: np.ndarray) -> float:
    if a.ndim == 3:
        return float(ssim(a, b, data_range=255.0, channel_axis=2))
    return float(ssim(a, b, data_range=255.0))


def image_metrics(original: Image.Image, stego: Image.Image) -> dict:
    a, b = _aligned(original, stego)
    return {
        "psnr": psnr(a, b),
        "mse": mse(a, b),
        "ssim": ssim_index(a, b),
    }


def image_difference(
    original: Image.Image, modified: Image.Image
) -> tuple[dict, bytes | None]:
    """Return (metrics, diff_png_bytes) for the robustness comparison."""
    if original.size != modified.size:
        return (
            {
                "same_size": False,
                "psnr": None,
                "mse": None,
                "changed_ratio": None,
            },
            None,
        )

    a, b = _aligned(original, modified)
    err = mse(a, b)
    delta = np.abs(a - b)
    if delta.ndim == 3:
        delta = delta.max(axis=2)
    changed_ratio = float(np.count_nonzero(delta) / delta.size)

    heat = np.clip(delta * 255.0 / 8.0, 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(heat, "L").convert("RGB").save(buf, format="PNG")

    return (
        {
            "same_size": True,
            "psnr": psnr(a, b),
            "mse": err,
            "changed_ratio": changed_ratio,
        },
        buf.getvalue(),
    )

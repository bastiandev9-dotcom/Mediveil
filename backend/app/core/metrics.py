"""Quality and payload metrics for stego images (grayscale or color)."""

from __future__ import annotations

import io

import numpy as np
from PIL import Image
from skimage.metrics import structural_similarity as ssim


def _aligned(original: Image.Image, stego: Image.Image) -> tuple[Image.Image, Image.Image]:
    """Bring both images to the same mode so arrays can be compared."""
    if original.mode == "RGB" or stego.mode == "RGB":
        return original.convert("RGB"), stego.convert("RGB")
    return original.convert("L"), stego.convert("L")


def _as_float(image: Image.Image) -> np.ndarray:
    return np.asarray(image, dtype=np.float64)


def mse(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    err = mse(a, b)
    if err == 0:
        return float("inf")
    return float(10.0 * np.log10((255.0**2) / err))


def ssim_index(a: np.ndarray, b: np.ndarray) -> float:
    if a.ndim == 3:
        return float(ssim(a, b, data_range=255.0, channel_axis=2))
    return float(ssim(a, b, data_range=255.0))


def bit_error_rate(expected: bytes, got: bytes) -> float:
    a = np.frombuffer(expected, dtype=np.uint8)
    b = np.frombuffer(got, dtype=np.uint8)
    n = min(len(a), len(b))
    if n == 0:
        return 0.0
    diff = a[:n] ^ b[:n]
    return float(np.unpackbits(diff).mean())


def bpp(used_bits: int, image: Image.Image) -> float:
    pixels = image.width * image.height
    return used_bits / pixels if pixels else 0.0


def image_metrics(
    original: Image.Image, stego: Image.Image, used_bits: int = 0
) -> dict:
    aligned_original, aligned_stego = _aligned(original, stego)
    a = _as_float(aligned_original)
    b = _as_float(aligned_stego)
    return {
        "psnr": psnr(a, b),
        "mse": mse(a, b),
        "ssim": ssim_index(a, b),
        "used_bits": used_bits,
        "bpp": bpp(used_bits, stego),
    }


def diff_image(original: Image.Image, stego: Image.Image) -> Image.Image:
    aligned_original, aligned_stego = _aligned(original, stego)
    a = np.asarray(aligned_original, dtype=np.int16)
    b = np.asarray(aligned_stego, dtype=np.int16)
    delta = np.abs(a - b)
    if delta.ndim == 3:
        delta = delta.max(axis=2)
    heat = np.clip(delta * 255.0 / 8.0, 0, 255).astype(np.uint8)
    return Image.fromarray(heat, "L").convert("RGB")


def diff_png(original: Image.Image, stego: Image.Image) -> bytes:
    buf = io.BytesIO()
    diff_image(original, stego).save(buf, format="PNG")
    return buf.getvalue()

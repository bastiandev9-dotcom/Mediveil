"""Region-of-interest masking for medical images.

White pixels in a mask mean "protect this area" (ROI): those pixels are never
modified. Auto mode uses Otsu thresholding on 8x8 block means, which is stable
against the tiny LSB changes made by embedding. Extraction tries a few nearby
thresholds because the stego histogram can shift the Otsu value slightly.
"""

from __future__ import annotations

import io
from collections.abc import Sequence

import numpy as np
from PIL import Image

BLOCK = 8


def otsu_threshold(values: np.ndarray) -> int:
    hist = np.bincount(values.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if total == 0:
        return 128
    sum_total = float(np.dot(np.arange(256), hist))
    sum_b = 0.0
    w_b = 0.0
    best_t, best_var = 0, -1.0
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b = sum_b / w_b
        m_f = (sum_total - sum_b) / w_f
        var = w_b * w_f * (m_b - m_f) ** 2
        if var > best_var:
            best_var, best_t = var, t
    return best_t


def block_means(arr: np.ndarray, block: int = BLOCK) -> np.ndarray:
    height, width = arr.shape
    pad_h, pad_w = (-height) % block, (-width) % block
    padded = np.pad(arr, ((0, pad_h), (0, pad_w)), mode="edge")
    return padded.reshape(
        padded.shape[0] // block, block, padded.shape[1] // block, block
    ).mean(axis=(1, 3))


def mask_from_threshold(
    arr: np.ndarray, threshold: int, block: int = BLOCK
) -> np.ndarray:
    height, width = arr.shape
    means = block_means(arr, block)
    blocks = means <= threshold
    full = np.kron(blocks, np.ones((block, block), dtype=bool))
    return full[:height, :width]


def auto_mask(arr: np.ndarray, block: int = BLOCK) -> np.ndarray:
    """ROI = darker blocks (lung fields, lesions, background)."""
    threshold = otsu_threshold(block_means(arr, block).astype(np.uint8))
    return mask_from_threshold(arr, threshold, block)


def auto_mask_candidates(
    arr: np.ndarray, block: int = BLOCK, deltas: Sequence[int] = (-2, -1, 0, 1, 2)
) -> list[np.ndarray]:
    threshold = otsu_threshold(block_means(arr, block).astype(np.uint8))
    masks: list[np.ndarray] = []
    seen: set[bytes] = set()
    for delta in sorted(deltas, key=abs):
        t = min(255, max(0, threshold + delta))
        mask = mask_from_threshold(arr, t, block)
        key = mask.tobytes()
        if key not in seen:
            seen.add(key)
            masks.append(mask)
    return masks


def load_mask(raw: bytes, shape: tuple[int, int]) -> np.ndarray:
    try:
        img = Image.open(io.BytesIO(raw)).convert("L")
    except Exception as exc:
        raise ValueError(f"mask tidak bisa dibaca: {exc}") from exc
    if img.size != (shape[1], shape[0]):
        raise ValueError(
            f"ukuran mask {img.size} harus sama dengan citra {(shape[1], shape[0])}"
        )
    return np.asarray(img) > 127


def overlay(arr: np.ndarray, mask: np.ndarray | None) -> np.ndarray:
    """Return an RGB copy with protected pixels tinted red."""
    if arr.ndim == 2:
        rgb = np.stack([arr, arr, arr], axis=-1).astype(np.float64)
    else:
        rgb = arr.astype(np.float64)
    if mask is not None and mask.any():
        red = np.array([255.0, 40.0, 40.0])
        rgb[mask] = 0.55 * rgb[mask] + 0.45 * red
    return np.clip(rgb, 0, 255).astype(np.uint8)


def to_png_bytes(rgb: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgb, "RGB").save(buf, format="PNG")
    return buf.getvalue()

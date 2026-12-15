"""Plain LSB steganography for 8-bit grayscale images."""

from __future__ import annotations

import numpy as np

BITS_PER_PAIR = 2


def embed_pair(a: int, b: int, bits: np.ndarray) -> tuple[int, int]:
    return (int(a) & 0xFE) | int(bits[0]), (int(b) & 0xFE) | int(bits[1])


def extract_pair(a: int, b: int) -> np.ndarray:
    return np.array([int(a) & 1, int(b) & 1], dtype=np.uint8)

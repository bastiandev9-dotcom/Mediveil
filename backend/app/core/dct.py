"""8x8 block DCT/IDCT using an orthonormal matrix."""

from __future__ import annotations

import numpy as np

BLOCK = 8


def _matrix(n: int = BLOCK) -> np.ndarray:
    k = np.arange(n)
    m = np.cos(np.pi * (2 * k[None, :] + 1) * k[:, None] / (2 * n))
    m *= np.sqrt(2.0 / n)
    m[0, :] *= np.sqrt(0.5)
    return m


D = _matrix()


def block_dct(block: np.ndarray) -> np.ndarray:
    return D @ block.astype(np.float64) @ D.T


def block_idct(coef: np.ndarray) -> np.ndarray:
    return D.T @ coef @ D


def block_positions(
    height: int, width: int, block: int = BLOCK
) -> list[tuple[int, int]]:
    return [
        (r, c)
        for r in range(0, height - block + 1, block)
        for c in range(0, width - block + 1, block)
    ]

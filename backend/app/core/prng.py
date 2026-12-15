"""Deterministic pixel-pair ordering shared by embed and extract."""

from __future__ import annotations

import numpy as np

from app.core.crypto import prng_seed


def pair_order(width: int, height: int, seed: int) -> np.ndarray:
    """Return a shuffled array of horizontal pair indices for a WxH image.

    Each pair ``i`` covers pixels ``(row, 2*(i % pairs_per_row))`` and
    ``(row, 2*(i % pairs_per_row) + 1)``. The last column is unused when the
    width is odd.
    """
    pairs_per_row = width // 2
    total = pairs_per_row * height
    order = np.arange(total, dtype=np.int64)
    np.random.default_rng(seed).shuffle(order)
    return order


def pair_coords(order: np.ndarray, pairs_per_row: int) -> tuple[np.ndarray, np.ndarray]:
    """Map flat pair indices to (row, col) of the first pixel of each pair."""
    rows = order // pairs_per_row
    cols = (order % pairs_per_row) * 2
    return rows, cols


def seed_for(password: str | None) -> int:
    return prng_seed(password)

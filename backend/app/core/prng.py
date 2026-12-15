"""Deterministic pixel-pair ordering shared by embed and extract."""

from __future__ import annotations

import numpy as np

from app.core.crypto import prng_seed


def pair_order(
    width: int, height: int, seed: int, channels: int = 1
) -> np.ndarray:
    """Return a shuffled array of pair indices for a WxH(xC) image.

    Each pair ``i`` covers pixels ``(row, col)`` and ``(row, col + 1)`` in one
    channel. The last column is unused when the width is odd.
    """
    pairs_per_row = width // 2
    total = pairs_per_row * height * channels
    order = np.arange(total, dtype=np.int64)
    np.random.default_rng(seed).shuffle(order)
    return order


def pair_coords(
    order: np.ndarray, pairs_per_row: int, height: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Map flat pair indices to (channel, row, col) of the first pixel."""
    per_channel = pairs_per_row * height
    if per_channel == 0:
        empty = np.array([], dtype=np.int64)
        return empty, empty, empty
    channel = order // per_channel
    rem = order % per_channel
    rows = rem // pairs_per_row
    cols = (rem % pairs_per_row) * 2
    return channel, rows, cols


def seed_for(password: str | None) -> int:
    return prng_seed(password)

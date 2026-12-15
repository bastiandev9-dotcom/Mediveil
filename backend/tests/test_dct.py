"""Tests for the 8x8 DCT helpers."""

import numpy as np

from app.core import dct


def test_block_dct_roundtrip():
    rng = np.random.default_rng(0)
    block = rng.integers(0, 256, (8, 8)).astype(np.float64)
    assert np.allclose(dct.block_idct(dct.block_dct(block)), block)


def test_block_positions():
    assert dct.block_positions(16, 16) == [(0, 0), (0, 8), (8, 0), (8, 8)]
    assert dct.block_positions(7, 7) == []

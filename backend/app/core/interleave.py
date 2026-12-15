"""Deterministic bit interleaving to spread burst errors."""

from __future__ import annotations

import numpy as np

SEED = 0x5EED


def _permutation(n: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).permutation(n)


def permute(bits: np.ndarray, seed: int = SEED) -> np.ndarray:
    bits = np.asarray(bits, dtype=np.uint8)
    return bits[_permutation(len(bits), seed)]


def unpermute(bits: np.ndarray, seed: int = SEED) -> np.ndarray:
    bits = np.asarray(bits, dtype=np.uint8)
    out = np.empty_like(bits)
    out[_permutation(len(bits), seed)] = bits
    return out

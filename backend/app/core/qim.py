"""Quantization Index Modulation (QIM) for one bit per coefficient."""

from __future__ import annotations

import numpy as np


def embed_bit(coef: float, bit: int, step: float) -> float:
    """Move ``coef`` to the nearest quantization level with the wanted parity."""
    level = float(np.round(coef / step))
    if int(level) % 2 != int(bit) % 2:
        level += 1 if coef >= level * step else -1
    return level * step


def extract_bit(coef: float, step: float) -> int:
    return int(np.round(coef / step)) % 2

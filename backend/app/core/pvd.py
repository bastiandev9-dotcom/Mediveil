"""Pixel-value differencing (PVD).

Each horizontal pixel pair carries ``n`` message bits, where ``n`` depends on
the absolute difference ``d = |p1 - p2|`` and the range table. The new
difference ``d'`` is chosen inside the same range, so the decoder recovers
``n`` from the stego pair alone -- no side channel is needed.
"""

from __future__ import annotations

RangeEntry = tuple[int, int, int]
RangeTable = tuple[RangeEntry, ...]

# Wu & Tsai (2003): 3 bits in smooth ranges, growing with the difference.
PVD_CLASSIC: RangeTable = (
    (0, 7, 3),
    (8, 15, 3),
    (16, 31, 4),
    (32, 63, 5),
    (64, 127, 6),
    (128, 255, 7),
)

# Hybrid table: smooth areas get 2 bits per pair (1 bit per pixel, LSB-like
# distortion), textured areas get full PVD capacity.
PVD_ADAPTIVE: RangeTable = (
    (0, 7, 2),
    (8, 15, 2),
    (16, 31, 4),
    (32, 63, 5),
    (64, 127, 6),
    (128, 255, 7),
)


def range_for(d: int, table: RangeTable) -> RangeEntry:
    for lo, hi, n in table:
        if d <= hi:
            return lo, hi, n
    return table[-1]


def bits_for(d: int, table: RangeTable) -> int:
    return range_for(d, table)[2]


def embed_pair(a: int, b: int, value: int, table: RangeTable) -> tuple[int, int]:
    """Embed ``value`` (already sized for the range) into pair ``(a, b)``."""
    a, b = int(a), int(b)
    d = abs(a - b)
    lo, hi, n = range_for(d, table)
    if value >= (1 << n):
        value &= (1 << n) - 1
    target = min(lo + value, hi)

    shift = target - d
    low, high = min(a, b), max(a, b)
    low -= shift // 2
    high += shift - (shift // 2)

    # Keep both pixels inside the 8-bit range without changing the difference.
    if low < 0:
        high -= low
        low = 0
    if high > 255:
        low -= high - 255
        high = 255
    if low < 0 or high > 255:  # pragma: no cover - target <= 255 guarantees this
        return a, b

    return (low, high) if a <= b else (high, low)


def extract_pair(a: int, b: int, table: RangeTable) -> tuple[int, int]:
    """Return ``(value, n)`` from a (possibly attacked) stego pair."""
    d = abs(int(a) - int(b))
    lo, _, n = range_for(d, table)
    value = (d - lo) & ((1 << n) - 1)
    return value, n

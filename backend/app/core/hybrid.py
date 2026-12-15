"""Embedding engine: LSB, PVD, and hybrid PVD-LSB on 8-bit grayscale images.

All methods share the same pair ordering (PRNG seeded from the password) and
the same ROI mask, so extraction only needs the stego image, the password,
and the ROI mode.
"""

from __future__ import annotations

from typing import Iterator

import numpy as np
from PIL import Image

from app.core import bits as bitops
from app.core import lsb, packet, prng, pvd


class CapacityError(ValueError):
    """Raised when the carrier cannot hold the payload."""


TABLES = {"pvd": pvd.PVD_CLASSIC, "hybrid": pvd.PVD_ADAPTIVE}


def _gray(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("L"), dtype=np.uint8)


def _pairs(
    shape: tuple[int, int], mask: np.ndarray | None, password: str | None
) -> tuple[np.ndarray, np.ndarray]:
    height, width = shape
    pairs_per_row = width // 2
    if pairs_per_row == 0:
        return np.array([], dtype=np.int64), np.array([], dtype=np.int64)
    order = prng.pair_order(width, height, prng.seed_for(password))
    rows = order // pairs_per_row
    cols = (order % pairs_per_row) * 2
    if mask is not None:
        keep = (~mask[rows, cols]) & (~mask[rows, cols + 1])
        rows, cols = rows[keep], cols[keep]
    return rows, cols


def capacity_bits(
    image: Image.Image,
    method: str,
    mask: np.ndarray | None = None,
    password: str | None = None,
) -> int:
    arr = _gray(image)
    rows, cols = _pairs(arr.shape, mask, password)
    if method == "lsb":
        return len(rows) * 2
    table = TABLES[method]
    a = arr[rows, cols].astype(np.int32)
    b = arr[rows, cols + 1].astype(np.int32)
    d = np.abs(a - b)
    total = 0
    for lo, hi, n in table:
        total += int(np.count_nonzero((d >= lo) & (d <= hi))) * n
    return total


def embed(
    image: Image.Image,
    payload: bytes,
    method: str,
    mask: np.ndarray | None = None,
    password: str | None = None,
) -> Image.Image:
    arr = _gray(image).copy()
    stream = bitops.bytes_to_bits(payload)
    rows, cols = _pairs(arr.shape, mask, password)
    idx = 0

    if method == "lsb":
        for r, c in zip(rows.tolist(), cols.tolist()):
            if idx >= len(stream):
                break
            take = stream[idx : idx + 2]
            if len(take) < 2:
                take = np.concatenate([take, np.zeros(2 - len(take), dtype=np.uint8)])
            arr[r, c], arr[r, c + 1] = lsb.embed_pair(arr[r, c], arr[r, c + 1], take)
            idx += 2
    else:
        table = TABLES[method]
        for r, c in zip(rows.tolist(), cols.tolist()):
            if idx >= len(stream):
                break
            a, b = int(arr[r, c]), int(arr[r, c + 1])
            n = pvd.bits_for(abs(a - b), table)
            take = stream[idx : idx + n]
            if len(take) < n:
                take = np.concatenate(
                    [take, np.zeros(n - len(take), dtype=np.uint8)]
                )
            arr[r, c], arr[r, c + 1] = pvd.embed_pair(
                a, b, bitops.bits_to_int(take), table
            )
            idx += n

    if idx < len(stream):
        raise CapacityError(
            f"carrier holds {idx} bits but payload needs {len(stream)}"
        )
    return Image.fromarray(arr, "L")


def _iter_bits(
    arr: np.ndarray, method: str, mask: np.ndarray | None, password: str | None
) -> Iterator[int]:
    rows, cols = _pairs(arr.shape, mask, password)
    if method == "lsb":
        for r, c in zip(rows.tolist(), cols.tolist()):
            yield int(arr[r, c]) & 1
            yield int(arr[r, c + 1]) & 1
    else:
        table = TABLES[method]
        for r, c in zip(rows.tolist(), cols.tolist()):
            value, n = pvd.extract_pair(int(arr[r, c]), int(arr[r, c + 1]), table)
            for i in range(n - 1, -1, -1):
                yield (value >> i) & 1


def _take(stream: Iterator[int], n: int) -> np.ndarray:
    out = np.empty(n, dtype=np.uint8)
    for i in range(n):
        try:
            out[i] = next(stream)
        except StopIteration as exc:
            raise CapacityError("carrier does not contain enough bits") from exc
    return out


def extract_packet(
    image: Image.Image,
    method: str,
    mask: np.ndarray | None = None,
    password: str | None = None,
) -> bytes:
    """Read the repeated header, then exactly the declared body."""
    arr = _gray(image)
    stream = _iter_bits(arr, method, mask, password)
    header_bits = _take(stream, packet.HEADER_WIRE_LEN * 8)
    header = packet.parse_header(bitops.bits_to_bytes(header_bits))
    if header.body_len > arr.size:
        raise CapacityError("declared body length exceeds image capacity")
    body_bits = _take(stream, header.body_len * 8)
    return bitops.bits_to_bytes(header_bits) + bitops.bits_to_bytes(body_bits)

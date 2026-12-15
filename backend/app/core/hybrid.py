"""Embedding engine: LSB, PVD, and hybrid PVD-LSB on grayscale or RGB images.

All methods share the same pair ordering (PRNG seeded from the password) and
the same ROI mask, so extraction only needs the stego image, the password,
and the ROI mode. Color images are processed channel by channel: one
continuous bitstream is spread across R, G, and B pairs, which distributes the
distortion and keeps the output in color.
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


def _as_array(image: Image.Image) -> np.ndarray:
    if image.mode == "RGB":
        return np.asarray(image.convert("RGB"), dtype=np.uint8)
    return np.asarray(image.convert("L"), dtype=np.uint8)


def _to_image(arr: np.ndarray) -> Image.Image:
    if arr.ndim == 2:
        return Image.fromarray(arr, "L")
    return Image.fromarray(arr, "RGB")


def _pairs(
    shape: tuple[int, ...], mask: np.ndarray | None, password: str | None
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    height, width = shape[0], shape[1]
    channels = shape[2] if len(shape) == 3 else 1
    pairs_per_row = width // 2
    if pairs_per_row == 0:
        empty = np.array([], dtype=np.int64)
        return empty, empty, empty
    order = prng.pair_order(width, height, prng.seed_for(password), channels)
    ch, rows, cols = prng.pair_coords(order, pairs_per_row, height)
    if mask is not None:
        keep = (~mask[rows, cols]) & (~mask[rows, cols + 1])
        ch, rows, cols = ch[keep], rows[keep], cols[keep]
    return ch, rows, cols


def capacity_bits(
    image: Image.Image,
    method: str,
    mask: np.ndarray | None = None,
    password: str | None = None,
) -> int:
    arr = _as_array(image)
    view = arr if arr.ndim == 3 else arr[..., None]
    ch, rows, cols = _pairs(view.shape, mask, password)
    if method == "lsb":
        return len(rows) * 2
    table = TABLES[method]
    a = view[rows, cols, ch].astype(np.int32)
    b = view[rows, cols + 1, ch].astype(np.int32)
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
    arr = _as_array(image).copy()
    view = arr if arr.ndim == 3 else arr[..., None]
    stream = bitops.bytes_to_bits(payload)
    ch, rows, cols = _pairs(view.shape, mask, password)
    idx = 0

    if method == "lsb":
        for k, r, c in zip(ch.tolist(), rows.tolist(), cols.tolist()):
            if idx >= len(stream):
                break
            take = stream[idx : idx + 2]
            if len(take) < 2:
                take = np.concatenate(
                    [take, np.zeros(2 - len(take), dtype=np.uint8)]
                )
            view[r, c, k], view[r, c + 1, k] = lsb.embed_pair(
                view[r, c, k], view[r, c + 1, k], take
            )
            idx += 2
    else:
        table = TABLES[method]
        for k, r, c in zip(ch.tolist(), rows.tolist(), cols.tolist()):
            if idx >= len(stream):
                break
            a, b = int(view[r, c, k]), int(view[r, c + 1, k])
            n = pvd.bits_for(abs(a - b), table)
            take = stream[idx : idx + n]
            if len(take) < n:
                take = np.concatenate(
                    [take, np.zeros(n - len(take), dtype=np.uint8)]
                )
            view[r, c, k], view[r, c + 1, k] = pvd.embed_pair(
                a, b, bitops.bits_to_int(take), table
            )
            idx += n

    if idx < len(stream):
        raise CapacityError(
            f"carrier holds {idx} bits but payload needs {len(stream)}"
        )
    return _to_image(arr)


def _iter_bits(
    arr: np.ndarray,
    method: str,
    mask: np.ndarray | None,
    password: str | None,
) -> Iterator[int]:
    view = arr if arr.ndim == 3 else arr[..., None]
    ch, rows, cols = _pairs(view.shape, mask, password)
    if method == "lsb":
        for k, r, c in zip(ch.tolist(), rows.tolist(), cols.tolist()):
            yield int(view[r, c, k]) & 1
            yield int(view[r, c + 1, k]) & 1
    else:
        table = TABLES[method]
        for k, r, c in zip(ch.tolist(), rows.tolist(), cols.tolist()):
            value, n = pvd.extract_pair(
                int(view[r, c, k]), int(view[r, c + 1, k]), table
            )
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
    arr = _as_array(image)
    stream = _iter_bits(arr, method, mask, password)
    header_bits = _take(stream, packet.HEADER_WIRE_LEN * 8)
    header = packet.parse_header(bitops.bits_to_bytes(header_bits))
    if header.body_len > arr.size:
        raise CapacityError("declared body length exceeds image capacity")
    body_bits = _take(stream, header.body_len * 8)
    return bitops.bits_to_bytes(header_bits) + bitops.bits_to_bytes(body_bits)

"""Robust differential DCT-QIM codec.

Bits are carried by the *difference* between two neighbouring 8x8 blocks
(DC, (0,1), (1,0)). Differential embedding is invariant to blur, brightness
shifts, and many noise types, so it survives resize and compression far
better than absolute QIM.

The same payload is replicated in concentric rings ordered by distance from
the image centre. A crop removes the outer rings, while the inner rings stay
intact; extraction tries each ring and accepts the first SHA-256 match.
Payload framing (ECC, interleaving, header) lives in :mod:`app.core.pipeline`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

import numpy as np
from PIL import Image, ImageFilter

from app.core import bits as bitops
from app.core import dct, packet, pipeline, qim

BLOCK = 8
FEATURES = ((0, 0), (0, 1), (1, 0))
DEFAULT_COPIES = 3
RS_PARITY = 192
HEADER_STEP = 48.0
BODY_STEP = 40.0
HEADER_BITS = packet.HEADER_WIRE_LEN * 8


class RobustError(ValueError):
    """Raised when robust extraction fails."""


class CapacityError(RobustError):
    """Raised when the carrier cannot hold the payload."""


@dataclass
class RobustExtract:
    plaintext: bytes | None
    hash_valid: bool
    header_ok: bool
    encrypted: bool = False
    error: str | None = None


def _to_plane(image: Image.Image) -> tuple[np.ndarray, np.ndarray | None]:
    """Embedding plane (luma-like) plus the original data needed to rebuild."""
    if image.mode == "RGB":
        rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
        luma = np.asarray(image.convert("L"), dtype=np.uint8)
        return luma.astype(np.float64), rgb
    arr = np.asarray(image.convert("L"), dtype=np.uint8)
    return arr.astype(np.float64), None


def _from_plane(plane: np.ndarray, rgb: np.ndarray | None) -> Image.Image:
    gray = np.clip(np.round(plane), 0, 255).astype(np.uint8)
    if rgb is None:
        return Image.fromarray(gray, "L")
    out = rgb.astype(np.int16)
    out += (
        gray.astype(np.int16)
        - np.asarray(
            Image.fromarray(rgb, "RGB").convert("L"), dtype=np.int16
        )
    )[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def _pairs(
    shape: tuple[int, ...], mask: np.ndarray | None = None
) -> list[tuple[int, int, int]]:
    """Horizontal block pairs, sorted from the image centre outwards."""
    rows = shape[0] // BLOCK
    cols = shape[1] // BLOCK
    pairs_per_row = cols // 2
    if rows == 0 or pairs_per_row == 0:
        return []

    scored: list[tuple[float, int, int, int]] = []
    for r in range(rows):
        dy = ((r + 0.5) - rows / 2) / (rows / 2)
        for p in range(pairs_per_row):
            dx = ((p + 0.5) - pairs_per_row / 2) / (pairs_per_row / 2)
            scored.append((dx * dx + dy * dy, r, p * 2, p * 2 + 1))
    scored.sort(key=lambda item: item[0])

    pairs = [(r, a, b) for _, r, a, b in scored]
    if mask is not None:
        kept: list[tuple[int, int, int]] = []
        for r, a, b in pairs:
            top = r * BLOCK
            if mask[top : top + BLOCK, a * BLOCK : (a + 1) * BLOCK].any():
                continue
            if mask[top : top + BLOCK, b * BLOCK : (b + 1) * BLOCK].any():
                continue
            kept.append((r, a, b))
        pairs = kept
    return pairs


def _rings(total: int, copies: int) -> list[tuple[int, int]]:
    copies = max(1, min(copies, total)) if total else 1
    size = total // copies
    rings: list[tuple[int, int]] = []
    for i in range(copies):
        start = i * size
        end = total if i == copies - 1 else (i + 1) * size
        rings.append((start, end))
    return rings


def capacity_bits(
    image: Image.Image,
    password: str | None = None,
    mask: np.ndarray | None = None,
    copies: int = DEFAULT_COPIES,
) -> int:
    plane, _ = _to_plane(image)
    pairs = _pairs(plane.shape, mask)
    if not pairs:
        return 0
    rings = _rings(len(pairs), copies)
    return min(end - start for start, end in rings) * len(FEATURES)


def _build_stream(
    plaintext: bytes, password: str | None, parity: int
) -> np.ndarray:
    return bitops.bytes_to_bits(pipeline.build(plaintext, password, parity))


def _dc(block: np.ndarray) -> float:
    """DC coefficient of an orthonormal 8x8 DCT."""
    return float(block.sum()) / BLOCK


def _embed_pair(
    plane: np.ndarray,
    top: int,
    left_a: int,
    left_b: int,
    stream: np.ndarray,
    index: int,
) -> int:
    block_a = plane[top : top + BLOCK, left_a : left_a + BLOCK]
    block_b = plane[top : top + BLOCK, left_b : left_b + BLOCK]
    coef_a = dct.block_dct(block_a)
    coef_b = dct.block_dct(block_b)
    dc_target: float | None = None

    for u, v in FEATURES:
        if index >= len(stream):
            break
        step = HEADER_STEP if index < HEADER_BITS else BODY_STEP
        diff = coef_a[u, v] - coef_b[u, v]
        target = qim.embed_bit(diff, int(stream[index]), step)
        if (u, v) == (0, 0):
            dc_target = target
        else:
            delta = target - diff
            coef_a[u, v] += delta / 2.0
            coef_b[u, v] -= delta / 2.0
        index += 1

    block_a = np.clip(
        np.round(dct.block_idct(coef_a)), 0, 255
    ).astype(np.int16)
    block_b = np.clip(
        np.round(dct.block_idct(coef_b)), 0, 255
    ).astype(np.int16)

    if dc_target is not None:
        current = _dc(block_a.astype(np.float64)) - _dc(
            block_b.astype(np.float64)
        )
        c = int(round((dc_target - current) / (2.0 * BLOCK)))
        k_low = int(max(-block_a.min() - c, -block_b.min() + c))
        k_high = int(min(255 - block_a.max() - c, 255 - block_b.max() + c))
        k = min(max(0, k_low), k_high) if k_low <= k_high else 0
        block_a = np.clip(block_a + c + k, 0, 255)
        block_b = np.clip(block_b - c + k, 0, 255)

    plane[top : top + BLOCK, left_a : left_a + BLOCK] = block_a
    plane[top : top + BLOCK, left_b : left_b + BLOCK] = block_b
    return index


def _embed_stream(
    plane: np.ndarray,
    pairs: list[tuple[int, int, int]],
    start: int,
    end: int,
    stream: np.ndarray,
) -> int:
    index = 0
    for pair_index in range(start, end):
        row, col_a, col_b = pairs[pair_index]
        index = _embed_pair(
            plane,
            row * BLOCK,
            col_a * BLOCK,
            col_b * BLOCK,
            stream,
            index,
        )
        if index >= len(stream):
            break
    return index


def embed_bits(
    image: Image.Image,
    stream: np.ndarray,
    password: str | None,
    copies: int = DEFAULT_COPIES,
    mask: np.ndarray | None = None,
) -> tuple[Image.Image, int, int, int]:
    plane, rgb = _to_plane(image)
    pairs = _pairs(plane.shape, mask)
    if not pairs:
        raise CapacityError("citra terlalu kecil untuk blok 8x8")

    rings = _rings(len(pairs), copies)
    capacity = min(end - start for start, end in rings) * len(FEATURES)
    if len(stream) > capacity:
        raise CapacityError(
            f"kapasitas robust tidak cukup: butuh {len(stream)} bit, "
            f"tersedia {capacity} bit per salinan. Gunakan citra lebih besar "
            "atau kurangi area ROI."
        )

    for start, end in rings:
        written = _embed_stream(plane, pairs, start, end, stream)
        if written < len(stream):  # pragma: no cover - capacity already checked
            raise CapacityError("ruang ring tidak cukup")

    return _from_plane(plane, rgb), capacity, len(stream), len(rings)


def embed(
    image: Image.Image,
    plaintext: bytes,
    password: str | None,
    copies: int = DEFAULT_COPIES,
    parity: int = RS_PARITY,
    mask: np.ndarray | None = None,
) -> tuple[Image.Image, int, int, int]:
    payload = pipeline.build(plaintext, password, parity)
    return embed_bits(
        image, bitops.bytes_to_bits(payload), password, copies, mask
    )


def _iter_ring_values(
    plane: np.ndarray,
    pairs: list[tuple[int, int, int]],
    start: int,
    end: int,
) -> Iterator[int]:
    index = 0
    for pair_index in range(start, end):
        row, col_a, col_b = pairs[pair_index]
        top = row * BLOCK
        left_a = col_a * BLOCK
        left_b = col_b * BLOCK
        coef_a = dct.block_dct(plane[top : top + BLOCK, left_a : left_a + BLOCK])
        coef_b = dct.block_dct(plane[top : top + BLOCK, left_b : left_b + BLOCK])
        for u, v in FEATURES:
            step = HEADER_STEP if index < HEADER_BITS else BODY_STEP
            yield qim.extract_bit(coef_a[u, v] - coef_b[u, v], step)
            index += 1


def _take(stream: Iterator[int], n: int) -> np.ndarray:
    out = np.empty(n, dtype=np.uint8)
    for i in range(n):
        try:
            out[i] = next(stream)
        except StopIteration as exc:
            raise CapacityError("ring tidak memuat cukup bit") from exc
    return out


def _filter_candidates(image: Image.Image):
    """Extraction pre-filters: raw first, then a 3x3 median for impulse noise."""
    yield image
    try:
        yield image.filter(ImageFilter.MedianFilter(3))
    except (ValueError, OSError):  # pragma: no cover - unsupported mode
        return


def extract_packet(
    image: Image.Image,
    password: str | None,
    mask: np.ndarray | None = None,
    copies: int = DEFAULT_COPIES,
) -> bytes:
    """Return header+body from the first ring that verifies, if any."""
    fallback: bytes | None = None
    best_error = "tidak ada payload yang valid"

    for candidate in _filter_candidates(image):
        plane, _ = _to_plane(candidate)
        pairs = _pairs(plane.shape, mask)
        if not pairs:
            continue
        rings = _rings(len(pairs), copies)
        for start, end in rings:
            stream = _iter_ring_values(plane, pairs, start, end)
            try:
                header_bits = _take(stream, HEADER_BITS)
            except CapacityError as exc:
                best_error = str(exc)
                continue

            header_bytes = bitops.bits_to_bytes(header_bits)
            try:
                header = packet.parse_header(header_bytes)
            except ValueError as exc:
                best_error = str(exc)
                continue

            try:
                body_bits = _take(stream, header.body_len * 8)
            except CapacityError as exc:
                best_error = str(exc)
                continue

            raw = header_bytes + bitops.bits_to_bytes(body_bits)
            if fallback is None:
                fallback = raw
            if pipeline.decode(raw, password).hash_valid:
                return raw

    if fallback is not None:
        return fallback
    raise RobustError(best_error)


def extract_lenient(
    image: Image.Image,
    password: str | None,
    mask: np.ndarray | None = None,
    copies: int = DEFAULT_COPIES,
) -> RobustExtract:
    try:
        raw = extract_packet(image, password, mask, copies)
    except RobustError as exc:
        return RobustExtract(None, False, False, error=str(exc))

    decoded = pipeline.decode(raw, password)
    return RobustExtract(
        decoded.plaintext,
        decoded.hash_valid,
        decoded.header_ok,
        decoded.encrypted,
        decoded.error,
    )


def extract(
    image: Image.Image,
    password: str | None,
    mask: np.ndarray | None = None,
    copies: int = DEFAULT_COPIES,
) -> bytes:
    result = extract_lenient(image, password, mask, copies)
    if result.plaintext is None or not result.hash_valid:
        raise RobustError(result.error or "ekstraksi gagal atau hash tidak cocok")
    return result.plaintext

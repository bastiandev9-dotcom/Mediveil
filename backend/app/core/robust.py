"""Robust DCT-QIM codec with Reed-Solomon and interleaving.

Pipeline (embed):
    message -> packet body (AES-GCM + SHA-256) -> Reed-Solomon
            -> bit interleaving -> DCT-QIM in mid-frequency coefficients

The packet header (repeated + CRC-8) is embedded first with a stronger QIM
step so it can be decoded before the body length is known. The same bitstream
is replicated in several block groups; extraction tries each group and
accepts the first one whose SHA-256 matches.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

from app.core import bits as bitops
from app.core import crypto, dct, ecc, interleave, packet, qim

BLOCK = 8
COEFF_POSITIONS = ((2, 1), (1, 2), (1, 1))
DEFAULT_COPIES = 2
RS_PARITY = 128
HEADER_STEP = 32.0
BODY_STEP = 24.0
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
    if image.mode == "RGB":
        ycbcr = np.asarray(image.convert("YCbCr"), dtype=np.uint8)
        return ycbcr[..., 0].astype(np.float64), ycbcr
    arr = np.asarray(image.convert("L"), dtype=np.uint8)
    return arr.astype(np.float64), None


def _from_plane(plane: np.ndarray, ycbcr: np.ndarray | None) -> Image.Image:
    y = np.clip(np.round(plane), 0, 255).astype(np.uint8)
    if ycbcr is None:
        return Image.fromarray(y, "L")
    out = ycbcr.copy()
    out[..., 0] = y
    return Image.fromarray(out, "YCbCr").convert("RGB")


def _groups(shape: tuple[int, int], copies: int) -> list[list[tuple[int, int]]]:
    blocks = dct.block_positions(shape[0], shape[1])
    if not blocks:
        return [[]]
    copies = max(1, min(copies, len(blocks)))
    size = len(blocks) // copies
    groups: list[list[tuple[int, int]]] = []
    for i in range(copies):
        start = i * size
        end = len(blocks) if i == copies - 1 else (i + 1) * size
        groups.append(blocks[start:end])
    return groups


def capacity_bits(image: Image.Image, copies: int = DEFAULT_COPIES) -> int:
    plane, _ = _to_plane(image)
    groups = _groups(plane.shape, copies)
    if any(not group for group in groups):
        return 0
    return min(len(group) for group in groups) * len(COEFF_POSITIONS)


def _build_stream(plaintext: bytes, password: str | None, parity: int) -> np.ndarray:
    sealed = crypto.seal(plaintext, password)
    digest = crypto.sha256(plaintext)
    body = sealed.salt + sealed.nonce + digest + sealed.body
    body_rs = ecc.encode(body, parity)
    header = packet.make_header(len(body_rs), sealed.encrypted)
    body_bits = interleave.permute(bitops.bytes_to_bits(body_rs))
    return np.concatenate([bitops.bytes_to_bits(header), body_bits])


def embed(
    image: Image.Image,
    plaintext: bytes,
    password: str | None,
    copies: int = DEFAULT_COPIES,
    parity: int = RS_PARITY,
) -> tuple[Image.Image, int, int]:
    plane, ycbcr = _to_plane(image)
    stream = _build_stream(plaintext, password, parity)
    groups = _groups(plane.shape, copies)
    if any(not group for group in groups):
        raise CapacityError("citra terlalu kecil untuk blok 8x8")

    capacity = min(len(group) for group in groups) * len(COEFF_POSITIONS)
    if len(stream) > capacity:
        raise CapacityError(
            f"kapasitas robust tidak cukup: butuh {len(stream)} bit, "
            f"tersedia {capacity} bit per salinan. Gunakan citra lebih besar "
            "(disarankan 512x512 atau lebih)."
        )

    for group in groups:
        idx = 0
        for r, c in group:
            coef = dct.block_dct(plane[r : r + BLOCK, c : c + BLOCK])
            for u, v in COEFF_POSITIONS:
                if idx >= len(stream):
                    break
                step = HEADER_STEP if idx < HEADER_BITS else BODY_STEP
                coef[u, v] = qim.embed_bit(coef[u, v], int(stream[idx]), step)
                idx += 1
            plane[r : r + BLOCK, c : c + BLOCK] = dct.block_idct(coef)
            if idx >= len(stream):
                break

    return _from_plane(plane, ycbcr), capacity, len(stream)


def _extract_group(
    plane: np.ndarray,
    group: list[tuple[int, int]],
    password: str | None,
    parity: int,
) -> RobustExtract:
    values: list[int] = []
    for r, c in group:
        coef = dct.block_dct(plane[r : r + BLOCK, c : c + BLOCK])
        for u, v in COEFF_POSITIONS:
            idx = len(values)
            step = HEADER_STEP if idx < HEADER_BITS else BODY_STEP
            values.append(qim.extract_bit(coef[u, v], step))

    arr = np.array(values, dtype=np.uint8)
    try:
        header = packet.parse_header(bitops.bits_to_bytes(arr[:HEADER_BITS]))
    except ValueError as exc:
        return RobustExtract(None, False, False, error=str(exc))

    body_n = header.body_len * 8
    if len(arr) < HEADER_BITS + body_n:
        return RobustExtract(
            None, False, True, header.encrypted, "body melebihi kapasitas blok"
        )

    body_bits = interleave.unpermute(arr[HEADER_BITS : HEADER_BITS + body_n])
    body_rs = bitops.bits_to_bytes(body_bits)
    try:
        body = ecc.decode(body_rs, parity)
    except ecc.ECCError as exc:
        return RobustExtract(
            None, False, True, header.encrypted, f"ECC gagal: {exc}"
        )

    try:
        plaintext = packet.open_body(body, header, password)
    except ValueError as exc:
        try:
            data, hash_valid = packet.open_body_lenient(body, header, password)
        except ValueError:
            return RobustExtract(None, False, True, header.encrypted, str(exc))
        return RobustExtract(
            data,
            hash_valid,
            True,
            header.encrypted,
            None if hash_valid else str(exc),
        )
    return RobustExtract(plaintext, True, True, header.encrypted)


def extract_lenient(
    image: Image.Image,
    password: str | None,
    copies: int = DEFAULT_COPIES,
    parity: int = RS_PARITY,
) -> RobustExtract:
    plane, _ = _to_plane(image)
    best = RobustExtract(None, False, False, error="tidak ada blok yang bisa dibaca")
    for group in _groups(plane.shape, copies):
        if not group:
            continue
        result = _extract_group(plane, group, password, parity)
        if result.hash_valid:
            return result
        if result.header_ok and not best.header_ok:
            best = result
        elif best.plaintext is None and result.plaintext is not None:
            best = result
    return best


def extract(
    image: Image.Image,
    password: str | None,
    copies: int = DEFAULT_COPIES,
    parity: int = RS_PARITY,
) -> bytes:
    result = extract_lenient(image, password, copies, parity)
    if result.plaintext is None or not result.hash_valid:
        raise RobustError(result.error or "ekstraksi gagal atau hash tidak cocok")
    return result.plaintext

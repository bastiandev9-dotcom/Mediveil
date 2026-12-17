"""Case orchestration for medical-image steganography."""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
from PIL import Image

from app.core import methods, metrics, pipeline, roi


class CapacityError(ValueError):
    """Raised when the carrier cannot hold the payload."""


@dataclass
class EmbedOutcome:
    stego: Image.Image
    method: str
    encrypted: bool
    capacity_bits: int
    used_bits: int
    copies: int


@dataclass
class ExtractOutcome:
    ok: bool
    method: str
    message: str | None
    plaintext: bytes | None
    encrypted: bool
    hash_ok: bool
    header_ok: bool = False
    error: str | None = None


@dataclass
class LenientOutcome:
    plaintext: bytes | None
    hash_valid: bool
    encrypted: bool
    method: str | None = None
    header_ok: bool = False
    error: str | None = None


@dataclass
class CompareOutcome:
    original: ExtractOutcome
    modified: LenientOutcome
    image: dict
    diff_png: bytes | None
    ber: float | None
    verdict: str


@dataclass
class MethodRow:
    method: str
    capacity_bits: int
    used_bits: int
    bpp: float
    psnr: float | None
    mse: float
    ssim: float
    extract_ok: bool
    hash_valid: bool
    ber: float | None
    embed_ms: float
    extract_ms: float
    error: str | None = None


def _plane(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("L"), dtype=np.uint8)


def resolve_mask(
    image: Image.Image, roi_mode: str, mask_raw: bytes | None
) -> np.ndarray | None:
    if roi_mode == "none":
        return None
    if roi_mode == "auto":
        return roi.auto_mask(_plane(image))
    if roi_mode == "manual":
        if not mask_raw:
            raise ValueError("mode ROI manual membutuhkan file mask")
        return roi.load_mask(mask_raw, (image.height, image.width))
    raise ValueError(f"mode ROI tidak dikenal: {roi_mode}")


def mask_candidates(
    image: Image.Image, roi_mode: str, mask_raw: bytes | None
) -> list[np.ndarray | None]:
    if roi_mode == "auto":
        return list(roi.auto_mask_candidates(_plane(image)))
    return [resolve_mask(image, roi_mode, mask_raw)]


def roi_ratio(mask: np.ndarray | None, shape: tuple[int, int]) -> float:
    if mask is None:
        return 0.0
    return float(mask.sum()) / float(shape[0] * shape[1])


def embed_message(
    image: Image.Image,
    message: str,
    password: str | None,
    method: str = "dct-qim",
    parity: int = 128,
    mask: np.ndarray | None = None,
) -> EmbedOutcome:
    plaintext = message.encode("utf-8")
    payload = pipeline.build(plaintext, password, parity)
    used_bits = len(payload) * 8
    capacity = methods.capacity_bits(image, method, password, mask)
    if used_bits > capacity:
        raise CapacityError(
            f"kapasitas tidak cukup: butuh {used_bits} bit, tersedia "
            f"{capacity} bit. Gunakan citra lebih besar, kurangi area ROI, "
            "atau pilih metode lain."
        )
    stego_image, copies = methods.embed(
        image, payload, method, password, mask
    )
    return EmbedOutcome(
        stego=stego_image,
        method=method,
        encrypted=bool(password),
        capacity_bits=capacity,
        used_bits=used_bits,
        copies=copies,
    )


def extract_lenient(
    image: Image.Image,
    password: str | None,
    method: str = "auto",
    mask: np.ndarray | None = None,
) -> LenientOutcome:
    best: LenientOutcome | None = None
    for name in methods.method_list(method):
        try:
            raw = methods.extract_packet(image, name, password, mask)
        except ValueError as exc:
            if best is None:
                best = LenientOutcome(
                    None, False, False, name, False, str(exc)
                )
            continue

        decoded = pipeline.decode(raw, password)
        outcome = LenientOutcome(
            decoded.plaintext,
            decoded.hash_valid,
            decoded.encrypted,
            name,
            decoded.header_ok,
            decoded.error,
        )
        if outcome.hash_valid:
            return outcome
        if best is None or (outcome.header_ok and not best.header_ok):
            best = outcome

    return best or LenientOutcome(
        None, False, False, None, False, "tidak ada metode yang berhasil"
    )


def extract_message(
    image: Image.Image,
    password: str | None,
    method: str = "auto",
    mask: np.ndarray | None = None,
) -> ExtractOutcome:
    result = extract_lenient(image, password, method, mask)
    message = (
        result.plaintext.decode("utf-8", errors="replace")
        if result.plaintext is not None
        else None
    )
    if result.plaintext is None or not result.hash_valid:
        return ExtractOutcome(
            ok=False,
            method=result.method or method,
            message=message,
            plaintext=result.plaintext,
            encrypted=result.encrypted,
            hash_ok=result.hash_valid,
            header_ok=result.header_ok,
            error=result.error,
        )
    return ExtractOutcome(
        ok=True,
        method=result.method or method,
        message=message,
        plaintext=result.plaintext,
        encrypted=result.encrypted,
        hash_ok=True,
        header_ok=True,
    )


def _alignment_candidates(
    original: Image.Image, modified: Image.Image
) -> list[Image.Image]:
    if original.size == modified.size:
        return [modified]

    width, height = original.size
    candidates = [modified.resize((width, height), Image.BILINEAR)]
    if modified.width <= width and modified.height <= height:
        positions = {
            (0, 0),
            (width - modified.width, 0),
            (0, height - modified.height),
            (width - modified.width, height - modified.height),
            ((width - modified.width) // 2, (height - modified.height) // 2),
        }
        for pos in positions:
            canvas = Image.new(original.mode, original.size, 0)
            canvas.paste(modified, pos)
            candidates.append(canvas)
    return candidates


def compare_stego(
    original_image: Image.Image,
    modified_image: Image.Image,
    password: str | None,
    method: str = "auto",
    mask: np.ndarray | None = None,
) -> CompareOutcome:
    original = extract_message(original_image, password, method, mask)
    effective = original.method if original.ok else method

    best: LenientOutcome | None = None
    best_image: Image.Image | None = None
    aligned = False
    for candidate in _alignment_candidates(original_image, modified_image):
        outcome = extract_lenient(candidate, password, effective, mask)
        if (
            best is None
            or (outcome.hash_valid and not best.hash_valid)
            or (outcome.header_ok and not best.header_ok)
        ):
            best = outcome
            best_image = candidate
            aligned = candidate is not modified_image
        if outcome.hash_valid:
            break

    if best is None:
        best = LenientOutcome(
            None, False, False, None, False, "tidak ada kandidat yang bisa dibaca"
        )
        best_image = modified_image

    ber = None
    if original.plaintext is not None and best.plaintext is not None:
        ber = metrics.bit_error_rate(original.plaintext, best.plaintext)

    image_diff, diff_png = metrics.image_difference(
        original_image, best_image or modified_image
    )
    image_diff["aligned"] = aligned

    if not original.ok:
        verdict = "original_invalid"
    elif not best.header_ok:
        verdict = "gagal_ekstraksi"
    elif best.hash_valid:
        verdict = "utuh"
    elif ber is None:
        verdict = "tidak_terverifikasi"
    elif ber == 0:
        verdict = "pesan_sama"
    else:
        verdict = "berbeda"

    return CompareOutcome(
        original=original,
        modified=best,
        image=image_diff,
        diff_png=diff_png,
        ber=ber,
        verdict=verdict,
    )


def compare_methods(
    image: Image.Image,
    message: str,
    password: str | None,
    method_names: list[str],
    parity: int = 128,
    mask: np.ndarray | None = None,
) -> list[MethodRow]:
    plaintext = message.encode("utf-8")
    rows: list[MethodRow] = []
    for name in method_names:
        try:
            t0 = time.perf_counter()
            emb = embed_message(image, message, password, name, parity, mask)
            t1 = time.perf_counter()
            ext = extract_message(emb.stego, password, name, mask)
            t2 = time.perf_counter()
            quality = metrics.image_metrics(image, emb.stego)
            ber = (
                metrics.bit_error_rate(plaintext, ext.plaintext)
                if ext.plaintext is not None
                else None
            )
            rows.append(
                MethodRow(
                    method=name,
                    capacity_bits=emb.capacity_bits,
                    used_bits=emb.used_bits,
                    bpp=emb.used_bits / (image.width * image.height),
                    psnr=quality["psnr"],
                    mse=quality["mse"],
                    ssim=quality["ssim"],
                    extract_ok=ext.ok,
                    hash_valid=ext.hash_ok,
                    ber=ber,
                    embed_ms=(t1 - t0) * 1000.0,
                    extract_ms=(t2 - t1) * 1000.0,
                )
            )
        except ValueError as exc:
            rows.append(
                MethodRow(
                    method=name,
                    capacity_bits=0,
                    used_bits=0,
                    bpp=0.0,
                    psnr=None,
                    mse=0.0,
                    ssim=0.0,
                    extract_ok=False,
                    hash_valid=False,
                    ber=None,
                    embed_ms=0.0,
                    extract_ms=0.0,
                    error=str(exc),
                )
            )
    return rows

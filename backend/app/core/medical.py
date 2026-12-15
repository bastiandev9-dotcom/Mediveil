"""Case orchestration: medical records embedded into grayscale medical images."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from app.core import attacks, crypto, hybrid, metrics, packet, roi


@dataclass
class EmbedOutcome:
    stego: Image.Image
    method: str
    ecc: str
    parity: int
    encrypted: bool
    capacity_bits: int
    used_bits: int
    payload_bytes: int
    bpp: float
    metrics: dict


@dataclass
class ExtractOutcome:
    ok: bool
    record: dict | None
    plaintext: bytes | None
    method: str
    encrypted: bool
    hash_valid: bool
    error: str | None = None


@dataclass
class LenientOutcome:
    plaintext: bytes | None
    hash_valid: bool
    method: str | None
    encrypted: bool
    error: str | None = None


@dataclass
class AttackOutcome:
    name: str
    description: str
    header_ok: bool
    hash_valid: bool
    ber: float | None
    elapsed_ms: float = 0.0
    error: str | None = None


@dataclass
class CompareRow:
    variant: str
    method: str
    ecc: str
    parity: int
    encrypted: bool
    capacity_bits: int
    used_bits: int
    bpp: float
    psnr: float | None
    mse: float
    ssim: float
    embed_ms: float
    extract_ms: float
    extract_ok: bool
    error: str | None = None
    extras: dict = field(default_factory=dict)


def _array(image: Image.Image) -> np.ndarray:
    """Preserve color: L stays 2-D, RGB stays 3-D."""
    if image.mode == "RGB":
        return np.asarray(image.convert("RGB"), dtype=np.uint8)
    return np.asarray(image.convert("L"), dtype=np.uint8)


def _plane(arr: np.ndarray) -> np.ndarray:
    """Luma view used only for ROI heuristics."""
    if arr.ndim == 2:
        return arr
    return np.asarray(Image.fromarray(arr, "RGB").convert("L"))


def resolve_mask(
    arr: np.ndarray, roi_mode: str, mask_raw: bytes | None
) -> np.ndarray | None:
    if roi_mode == "none":
        return None
    if roi_mode == "auto":
        return roi.auto_mask(_plane(arr))
    if roi_mode == "manual":
        if not mask_raw:
            raise ValueError("mode ROI manual membutuhkan file mask")
        return roi.load_mask(mask_raw, arr.shape[:2])
    raise ValueError(f"mode ROI tidak dikenal: {roi_mode}")


def _mask_candidates(
    arr: np.ndarray, roi_mode: str, mask_raw: bytes | None
) -> list[np.ndarray | None]:
    if roi_mode == "auto":
        return list(roi.auto_mask_candidates(_plane(arr)))
    return [resolve_mask(arr, roi_mode, mask_raw)]


def roi_ratio(mask: np.ndarray | None, shape: tuple[int, int]) -> float:
    if mask is None:
        return 0.0
    return float(mask.sum()) / float(shape[0] * shape[1])


def embed_record(
    image: Image.Image,
    record: dict,
    password: str | None,
    method: str = "hybrid",
    roi_mode: str = "auto",
    mask_raw: bytes | None = None,
    ecc: str = "none",
    parity: int = 0,
) -> EmbedOutcome:
    arr = _array(image)
    mask = resolve_mask(arr, roi_mode, mask_raw)
    plaintext = packet.patient_to_json(record)
    payload = packet.encode(plaintext, password, method, ecc, parity)
    used_bits = len(payload) * 8

    capacity = hybrid.capacity_bits(image, method, mask, password)
    if used_bits > capacity:
        raise hybrid.CapacityError(
            f"kapasitas tidak cukup: butuh {used_bits} bit, tersedia {capacity} bit. "
            "Kurangi ukuran data, pakai metode lain, atau kurangi area ROI."
        )

    stego = hybrid.embed(image, payload, method, mask, password)
    quality = metrics.image_metrics(image, stego, used_bits)
    return EmbedOutcome(
        stego=stego,
        method=method,
        ecc=ecc,
        parity=parity,
        encrypted=bool(password),
        capacity_bits=capacity,
        used_bits=used_bits,
        payload_bytes=len(plaintext),
        bpp=metrics.bpp(used_bits, stego),
        metrics=quality,
    )


def extract_record(
    image: Image.Image,
    password: str | None,
    method: str = "auto",
    roi_mode: str = "auto",
    mask_raw: bytes | None = None,
) -> ExtractOutcome:
    arr = _array(image)
    masks = _mask_candidates(arr, roi_mode, mask_raw)
    methods = ["lsb", "pvd", "hybrid"] if method == "auto" else [method]

    last_error: str | None = None
    integrity_error: str | None = None
    encrypted_seen = False

    for mask in masks:
        for m in methods:
            try:
                raw = hybrid.extract_packet(image, m, mask, password)
                pkt = packet.decode(raw)
            except (ValueError, hybrid.CapacityError) as exc:
                last_error = str(exc)
                continue

            if pkt.header.method != m:
                last_error = "header method tidak cocok (kemungkinan payload palsu)"
                continue

            encrypted_seen = encrypted_seen or pkt.header.encrypted
            if pkt.header.encrypted and not password:
                integrity_error = "payload terenkripsi; masukkan password"
                continue

            try:
                plaintext = packet.open_packet(pkt, password)
            except ValueError as exc:
                integrity_error = str(exc)
                continue

            try:
                record = packet.patient_from_json(plaintext)
                record_error = None
            except ValueError as exc:
                record = {"_raw": plaintext.decode("utf-8", errors="replace")}
                record_error = str(exc)

            return ExtractOutcome(
                ok=True,
                record=record,
                plaintext=plaintext,
                method=m,
                encrypted=pkt.header.encrypted,
                hash_valid=True,
                error=record_error,
            )

    if integrity_error:
        return ExtractOutcome(
            ok=False,
            record=None,
            plaintext=None,
            method=method,
            encrypted=encrypted_seen,
            hash_valid=False,
            error=integrity_error,
        )
    return ExtractOutcome(
        ok=False,
        record=None,
        plaintext=None,
        method=method,
        encrypted=encrypted_seen,
        hash_valid=False,
        error=last_error or "tidak ada payload steganografi yang valid",
    )


def extract_lenient(
    image: Image.Image,
    password: str | None,
    method: str = "auto",
    roi_mode: str = "auto",
    mask_raw: bytes | None = None,
) -> LenientOutcome:
    """Decode as much as possible even when the hash no longer matches."""
    arr = _array(image)
    masks = _mask_candidates(arr, roi_mode, mask_raw)
    methods = ["lsb", "pvd", "hybrid"] if method == "auto" else [method]
    last_error: str | None = None

    for mask in masks:
        for m in methods:
            try:
                raw = hybrid.extract_packet(image, m, mask, password)
                pkt = packet.decode(raw)
            except (ValueError, hybrid.CapacityError) as exc:
                last_error = str(exc)
                continue
            if pkt.header.method != m:
                continue
            try:
                plaintext, hash_valid = packet.open_packet_lenient(pkt, password)
            except ValueError as exc:
                last_error = str(exc)
                continue
            return LenientOutcome(
                plaintext=plaintext,
                hash_valid=hash_valid,
                method=m,
                encrypted=pkt.header.encrypted,
            )

    return LenientOutcome(
        plaintext=None,
        hash_valid=False,
        method=None,
        encrypted=False,
        error=last_error,
    )


def analyze_pair(
    original: Image.Image,
    stego: Image.Image,
    password: str | None,
    method: str = "auto",
    roi_mode: str = "auto",
    mask_raw: bytes | None = None,
) -> dict:
    outcome = extract_record(stego, password, method, roi_mode, mask_raw)
    used_bits = 0
    if outcome.plaintext is not None:
        used_bits = len(outcome.plaintext) * 8
    quality = metrics.image_metrics(original, stego, used_bits)
    quality = {
        key: (value if not isinstance(value, float) or np.isfinite(value) else None)
        for key, value in quality.items()
    }
    warnings: list[str] = []
    if quality["psnr"] < 40:
        warnings.append(f"PSNR {quality['psnr']:.1f} dB < 40 dB")
    if quality["ssim"] < 0.98:
        warnings.append(f"SSIM {quality['ssim']:.4f} < 0.98")
    if not outcome.ok:
        warnings.append(outcome.error or "ekstraksi gagal")
    return {
        "metrics": quality,
        "diff_png_b64": _b64(metrics.diff_png(original, stego)),
        "extract": _extract_dict(outcome),
        "warnings": warnings,
    }


def run_attacks(
    stego: Image.Image,
    original_plaintext: bytes,
    password: str | None,
    method: str,
    roi_mode: str,
    mask_raw: bytes | None,
    attack_names: list[str],
) -> list[AttackOutcome]:
    results: list[AttackOutcome] = []
    for name in attack_names:
        t0 = time.perf_counter()
        attacked = attacks.apply(name, stego)
        outcome = extract_lenient(attacked, password, method, roi_mode, mask_raw)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        ber = (
            metrics.bit_error_rate(original_plaintext, outcome.plaintext)
            if outcome.plaintext is not None
            else None
        )
        results.append(
            AttackOutcome(
                name=name,
                description=attacks.describe(name),
                header_ok=outcome.plaintext is not None,
                hash_valid=outcome.hash_valid,
                ber=ber,
                elapsed_ms=elapsed_ms,
                error=outcome.error,
            )
        )
    return results


def compare_variants(
    image: Image.Image,
    record: dict,
    password: str | None,
    variants: list[tuple[str, str, int]],
    roi_mode: str = "auto",
    mask_raw: bytes | None = None,
) -> list[CompareRow]:
    rows: list[CompareRow] = []
    for method, ecc, parity in variants:
        label = method if ecc == "none" else f"{method}+RS({parity})"
        try:
            t0 = time.perf_counter()
            emb = embed_record(
                image, record, password, method, roi_mode, mask_raw, ecc, parity
            )
            t1 = time.perf_counter()
            ext = extract_record(
                emb.stego, password, method, roi_mode, mask_raw
            )
            t2 = time.perf_counter()
            rows.append(
                CompareRow(
                    variant=label,
                    method=method,
                    ecc=ecc,
                    parity=parity,
                    encrypted=emb.encrypted,
                    capacity_bits=emb.capacity_bits,
                    used_bits=emb.used_bits,
                    bpp=emb.bpp,
                    psnr=(
                        emb.metrics["psnr"]
                        if np.isfinite(emb.metrics["psnr"])
                        else None
                    ),
                    mse=emb.metrics["mse"],
                    ssim=emb.metrics["ssim"],
                    embed_ms=(t1 - t0) * 1000.0,
                    extract_ms=(t2 - t1) * 1000.0,
                    extract_ok=ext.ok,
                    error=ext.error,
                )
            )
        except (hybrid.CapacityError, ValueError) as exc:
            rows.append(
                CompareRow(
                    variant=label,
                    method=method,
                    ecc=ecc,
                    parity=parity,
                    encrypted=bool(password),
                    capacity_bits=0,
                    used_bits=0,
                    bpp=0.0,
                    psnr=0.0,
                    mse=0.0,
                    ssim=0.0,
                    embed_ms=0.0,
                    extract_ms=0.0,
                    extract_ok=False,
                    error=str(exc),
                )
            )
    return rows


def _extract_dict(outcome: ExtractOutcome) -> dict:
    return {
        "ok": outcome.ok,
        "method": outcome.method,
        "encrypted": outcome.encrypted,
        "hash_valid": outcome.hash_valid,
        "record": outcome.record,
        "error": outcome.error,
    }


def _b64(data: bytes) -> str:
    import base64

    return base64.b64encode(data).decode("ascii")

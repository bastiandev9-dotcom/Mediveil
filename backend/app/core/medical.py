"""Case orchestration for medical-image steganography."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from app.core import metrics, packet, stego


@dataclass
class EmbedOutcome:
    stego: Image.Image
    encrypted: bool
    capacity_bits: int
    used_bits: int


@dataclass
class ExtractOutcome:
    ok: bool
    message: str | None
    plaintext: bytes | None
    encrypted: bool
    hash_valid: bool
    error: str | None = None


@dataclass
class LenientOutcome:
    plaintext: bytes | None
    hash_valid: bool
    encrypted: bool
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


def embed_message(
    image: Image.Image,
    message: str,
    password: str | None,
) -> EmbedOutcome:
    plaintext = message.encode("utf-8")
    payload = packet.encode(plaintext, password)
    used_bits = len(payload) * 8
    capacity = stego.capacity_bits(image, password)
    if used_bits > capacity:
        raise stego.CapacityError(
            f"kapasitas tidak cukup: butuh {used_bits} bit, tersedia {capacity} bit. "
            "Gunakan citra lebih besar atau pesan lebih pendek."
        )
    stego_image = stego.embed(image, payload, password)
    return EmbedOutcome(
        stego=stego_image,
        encrypted=bool(password),
        capacity_bits=capacity,
        used_bits=used_bits,
    )


def extract_message(image: Image.Image, password: str | None) -> ExtractOutcome:
    try:
        raw = stego.extract_packet(image, password)
        pkt = packet.decode(raw)
        plaintext = packet.open_packet(pkt, password)
    except (ValueError, stego.CapacityError) as exc:
        return ExtractOutcome(
            ok=False,
            message=None,
            plaintext=None,
            encrypted=False,
            hash_valid=False,
            error=str(exc),
        )
    return ExtractOutcome(
        ok=True,
        message=plaintext.decode("utf-8", errors="replace"),
        plaintext=plaintext,
        encrypted=pkt.header.encrypted,
        hash_valid=True,
    )


def extract_lenient(image: Image.Image, password: str | None) -> LenientOutcome:
    """Decode as much as possible even when the hash no longer matches."""
    try:
        raw = stego.extract_packet(image, password)
        pkt = packet.decode(raw)
    except (ValueError, stego.CapacityError) as exc:
        return LenientOutcome(
            plaintext=None,
            hash_valid=False,
            encrypted=False,
            header_ok=False,
            error=str(exc),
        )
    try:
        plaintext, hash_valid = packet.open_packet_lenient(pkt, password)
    except ValueError as exc:
        return LenientOutcome(
            plaintext=None,
            hash_valid=False,
            encrypted=pkt.header.encrypted,
            header_ok=True,
            error=str(exc),
        )
    return LenientOutcome(
        plaintext=plaintext,
        hash_valid=hash_valid,
        encrypted=pkt.header.encrypted,
        header_ok=True,
    )


def compare_stego(
    original_image: Image.Image,
    modified_image: Image.Image,
    password: str | None,
) -> CompareOutcome:
    """Compare a stego image with a manually compressed/modified copy."""
    original = extract_message(original_image, password)
    modified = extract_lenient(modified_image, password)

    ber = None
    if original.plaintext is not None and modified.plaintext is not None:
        ber = metrics.bit_error_rate(original.plaintext, modified.plaintext)

    image_diff, diff_png = metrics.image_difference(original_image, modified_image)

    if not original.ok:
        verdict = "original_invalid"
    elif not modified.header_ok:
        verdict = "gagal_ekstraksi"
    elif modified.hash_valid:
        verdict = "utuh"
    elif ber is None:
        verdict = "tidak_terverifikasi"
    elif ber == 0:
        verdict = "pesan_sama"
    else:
        verdict = "berbeda"

    return CompareOutcome(
        original=original,
        modified=modified,
        image=image_diff,
        diff_png=diff_png,
        ber=ber,
        verdict=verdict,
    )

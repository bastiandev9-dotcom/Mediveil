"""Case orchestration for medical-image steganography."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from app.core import metrics, robust


@dataclass
class EmbedOutcome:
    stego: Image.Image
    encrypted: bool
    capacity_bits: int
    used_bits: int
    copies: int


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
    stego_image, capacity, used_bits, copies = robust.embed(
        image, plaintext, password
    )
    return EmbedOutcome(
        stego=stego_image,
        encrypted=bool(password),
        capacity_bits=capacity,
        used_bits=used_bits,
        copies=copies,
    )


def extract_message(image: Image.Image, password: str | None) -> ExtractOutcome:
    result = robust.extract_lenient(image, password)
    message = (
        result.plaintext.decode("utf-8", errors="replace")
        if result.plaintext is not None
        else None
    )
    if result.plaintext is None or not result.hash_valid:
        return ExtractOutcome(
            ok=False,
            message=message,
            plaintext=result.plaintext,
            encrypted=result.encrypted,
            hash_valid=result.hash_valid,
            error=result.error,
        )
    return ExtractOutcome(
        ok=True,
        message=message,
        plaintext=result.plaintext,
        encrypted=result.encrypted,
        hash_valid=True,
    )


def extract_lenient(image: Image.Image, password: str | None) -> LenientOutcome:
    result = robust.extract_lenient(image, password)
    return LenientOutcome(
        plaintext=result.plaintext,
        hash_valid=result.hash_valid,
        encrypted=result.encrypted,
        header_ok=result.header_ok,
        error=result.error,
    )


def _alignment_candidates(
    original: Image.Image, modified: Image.Image
) -> list[Image.Image]:
    """Candidate alignments for resize/crop attacks, using the original size."""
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
) -> CompareOutcome:
    """Compare a stego image with a manually compressed/modified copy."""
    original = extract_message(original_image, password)

    best: LenientOutcome | None = None
    best_image: Image.Image | None = None
    aligned = False
    for candidate in _alignment_candidates(original_image, modified_image):
        outcome = extract_lenient(candidate, password)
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
            plaintext=None,
            hash_valid=False,
            encrypted=False,
            header_ok=False,
            error="tidak ada kandidat yang bisa dibaca",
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

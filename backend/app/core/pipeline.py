"""Shared payload framing for every embedding method.

A payload is: repeated header | interleaved (optionally Reed-Solomon) body.
The header records the ECC scheme and parity, so extraction does not need
extra parameters.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core import bits as bitops
from app.core import crypto, ecc, interleave, packet


@dataclass
class Decoded:
    plaintext: bytes | None
    hash_valid: bool
    header_ok: bool
    encrypted: bool
    error: str | None = None


def build(plaintext: bytes, password: str | None, parity: int = 0) -> bytes:
    """Return header + interleaved body ready to be embedded as bits."""
    sealed = crypto.seal(plaintext, password)
    digest = crypto.sha256(plaintext)
    body = sealed.salt + sealed.nonce + digest + sealed.body

    ecc_name = "none"
    if parity > 0:
        body = ecc.encode(body, parity)
        ecc_name = "rs"

    header = packet.make_header(
        len(body), sealed.encrypted, ecc_name, parity
    )
    body_bits = interleave.permute(bitops.bytes_to_bits(body))
    return header + bitops.bits_to_bytes(body_bits)


def decode(data: bytes, password: str | None) -> Decoded:
    """Parse header+body, de-interleave, correct ECC, decrypt, verify hash."""
    try:
        header = packet.parse_header(data)
    except ValueError as exc:
        return Decoded(None, False, False, False, str(exc))

    body_len = header.body_len
    if len(data) - packet.HEADER_WIRE_LEN < body_len:
        return Decoded(None, False, True, header.encrypted, "payload truncated")

    body_bytes = data[
        packet.HEADER_WIRE_LEN : packet.HEADER_WIRE_LEN + body_len
    ]
    body = bitops.bits_to_bytes(
        interleave.unpermute(bitops.bytes_to_bits(body_bytes))
    )

    if header.ecc == "rs":
        try:
            body = ecc.decode(body, header.parity)
        except ecc.ECCError as exc:
            return Decoded(
                None, False, True, header.encrypted, f"ECC gagal: {exc}"
            )

    try:
        plaintext = packet.open_body(body, header, password)
    except ValueError as exc:
        try:
            data2, hash_valid = packet.open_body_lenient(body, header, password)
        except ValueError:
            return Decoded(None, False, True, header.encrypted, str(exc))
        return Decoded(
            data2,
            hash_valid,
            True,
            header.encrypted,
            None if hash_valid else str(exc),
        )
    return Decoded(plaintext, True, True, header.encrypted)

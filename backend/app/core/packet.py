"""Self-describing payload packet for medical record embedding.

Wire format (all header bits are repeated ``REPEAT`` times and decoded by
majority vote, so a few bit errors do not make extraction impossible):

    magic     4 bytes  b"VCM1"
    version   1 byte
    flags     1 byte   bit0 = encrypted
    method    1 byte   0 = LSB, 1 = PVD, 2 = HYBRID
    ecc       1 byte   0 = none, 1 = Reed-Solomon
    parity    1 byte   Reed-Solomon parity bytes
    body_len  4 bytes  uint32 little-endian (length of body after ECC)
    crc8      1 byte   checksum of the header fields above

    body (optionally Reed-Solomon coded):
      salt (16) | nonce (12) | sha256(plaintext) (32) | sealed payload

Without a password the salt/nonce are empty and the sealed payload is the
plaintext itself. The SHA-256 digest always refers to the original plaintext.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from app.core import crypto
from app.core import ecc as ecc_codec

MAGIC = b"VCM1"
VERSION = 1
REPEAT = 3
HEADER_LEN = 14
HEADER_WIRE_LEN = HEADER_LEN * REPEAT
HASH_LEN = 32

METHOD_CODES = {"lsb": 0, "pvd": 1, "hybrid": 2}
METHOD_NAMES = {v: k for k, v in METHOD_CODES.items()}
ECC_CODES = {"none": 0, "rs": 1}
ECC_NAMES = {v: k for k, v in ECC_CODES.items()}

FLAG_ENCRYPTED = 0x01


@dataclass(frozen=True)
class Header:
    method: str
    ecc: str
    parity: int
    encrypted: bool
    body_len: int


@dataclass(frozen=True)
class Packet:
    header: Header
    body: bytes


def crc8(data: bytes) -> int:
    """CRC-8 (poly 0x07) over the header fields."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def _header_fields(
    method: str, ecc: str, parity: int, encrypted: bool, body_len: int
) -> bytes:
    flags = FLAG_ENCRYPTED if encrypted else 0
    return (
        MAGIC
        + bytes([VERSION, flags, METHOD_CODES[method], ECC_CODES[ecc], parity])
        + body_len.to_bytes(4, "little")
    )


def encode(
    plaintext: bytes,
    password: str | None,
    method: str,
    ecc: str = "none",
    parity: int = 0,
) -> bytes:
    """Build a packet for ``plaintext`` and return it as raw bytes."""
    sealed = crypto.seal(plaintext, password)
    digest = crypto.sha256(plaintext)
    body = sealed.salt + sealed.nonce + digest + sealed.body
    if ecc == "rs":
        body = ecc_codec.encode(body, parity)
    fields = _header_fields(method, ecc, parity, sealed.encrypted, len(body))
    header = fields + bytes([crc8(fields)])
    repeated = bytes(b for byte in header for b in [byte] * REPEAT)
    return repeated + body


def parse_header(data: bytes) -> Header:
    """Decode the repeated header. Raises ValueError when it is invalid."""
    if len(data) < HEADER_WIRE_LEN:
        raise ValueError("payload too short for a packet header")

    header = bytearray()
    for i in range(HEADER_LEN):
        votes = [data[(i * REPEAT) + k] for k in range(REPEAT)]
        header.append(max(set(votes), key=votes.count))

    fields = bytes(header[:13])
    if fields[:4] != MAGIC:
        raise ValueError("no valid packet found (bad magic)")
    if header[13] != crc8(fields):
        raise ValueError("packet header checksum mismatch")
    if header[4] != VERSION:
        raise ValueError(f"unsupported packet version {header[4]}")

    return Header(
        method=METHOD_NAMES.get(header[6], "hybrid"),
        ecc=ECC_NAMES.get(header[7], "none"),
        parity=header[8],
        encrypted=bool(header[5] & FLAG_ENCRYPTED),
        body_len=int.from_bytes(header[9:13], "little"),
    )


def decode(data: bytes) -> Packet:
    """Parse a full packet (header + body). Raises ValueError when invalid."""
    header = parse_header(data)
    body = data[HEADER_WIRE_LEN : HEADER_WIRE_LEN + header.body_len]
    if len(body) != header.body_len:
        raise ValueError("payload truncated")
    return Packet(header=header, body=body)


def open_packet(packet: Packet, password: str | None) -> bytes:
    """Decode ECC, decrypt, and verify a parsed packet."""
    body = packet.body
    if packet.header.ecc == "rs":
        body = ecc_codec.decode(body, packet.header.parity)

    if packet.header.encrypted:
        if len(body) < 16 + 12 + HASH_LEN:
            raise ValueError("encrypted payload too short")
        salt, nonce, rest = body[:16], body[16:28], body[28:]
    else:
        salt, nonce, rest = b"", b"", body

    digest, sealed = rest[:HASH_LEN], rest[HASH_LEN:]
    plaintext = crypto.unseal(sealed, salt, nonce, password)
    if crypto.sha256(plaintext) != digest:
        raise ValueError("integrity check failed (SHA-256 mismatch)")
    return plaintext


def open_packet_lenient(packet: Packet, password: str | None) -> tuple[bytes, bool]:
    """Best-effort decode for attacked payloads.

    Returns ``(plaintext_or_ciphertext, hash_valid)``. When ECC cannot correct
    or AEAD authentication fails, the raw (possibly corrupted) data is
    returned with ``hash_valid=False`` so robustness analysis can still report
    a bit-error rate.
    """
    body = packet.body
    if packet.header.ecc == "rs":
        try:
            body = ecc_codec.decode(body, packet.header.parity)
        except ecc_codec.ECCError:
            body = body[: max(0, len(body) - packet.header.parity)]

    if packet.header.encrypted:
        if len(body) < 16 + 12 + HASH_LEN:
            raise ValueError("encrypted payload too short")
        salt, nonce, rest = body[:16], body[16:28], body[28:]
    else:
        salt, nonce, rest = b"", b"", body

    digest, sealed = rest[:HASH_LEN], rest[HASH_LEN:]
    try:
        plaintext = crypto.unseal(sealed, salt, nonce, password)
    except ValueError:
        return sealed, False
    return plaintext, crypto.sha256(plaintext) == digest


def patient_to_json(record: dict) -> bytes:
    return json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def patient_from_json(data: bytes) -> dict:
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"decoded payload is not a valid patient record: {exc}"
        ) from exc

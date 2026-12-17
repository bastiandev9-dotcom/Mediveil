"""Self-describing payload packet.

Wire format (header bits are repeated ``REPEAT`` times and decoded by
majority vote, so a few bit errors do not make extraction impossible):

    magic     4 bytes  b"VCM1"
    version   1 byte
    flags     1 byte   bit0 = encrypted
    body_len  4 bytes  uint32 little-endian
    crc8      1 byte   checksum of the fields above

    body:
      salt (16) | nonce (12) | sha256(plaintext) (32) | sealed payload

Without a password the salt/nonce are empty and the sealed payload is the
plaintext itself. The SHA-256 digest always refers to the original plaintext.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core import crypto

MAGIC = b"VCM1"
VERSION = 3
REPEAT = 3
HEADER_LEN = 13
HEADER_WIRE_LEN = HEADER_LEN * REPEAT
HASH_LEN = 32
FLAG_ENCRYPTED = 0x01
ECC_CODES = {"none": 0, "rs": 1}
ECC_NAMES = {v: k for k, v in ECC_CODES.items()}


@dataclass(frozen=True)
class Header:
    encrypted: bool
    body_len: int
    ecc: str = "none"
    parity: int = 0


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


def _fields(
    encrypted: bool, body_len: int, ecc: str = "none", parity: int = 0
) -> bytes:
    flags = FLAG_ENCRYPTED if encrypted else 0
    return (
        MAGIC
        + bytes([VERSION, flags, ECC_CODES[ecc], parity])
        + body_len.to_bytes(4, "little")
    )


def make_header(
    body_len: int,
    encrypted: bool,
    ecc: str = "none",
    parity: int = 0,
) -> bytes:
    """Build the repeated wire header for a body of ``body_len`` bytes."""
    fields = _fields(encrypted, body_len, ecc, parity)
    header = fields + bytes([crc8(fields)])
    return bytes(b for byte in header for b in [byte] * REPEAT)


def encode(plaintext: bytes, password: str | None) -> bytes:
    """Build a packet for ``plaintext`` and return it as raw bytes."""
    sealed = crypto.seal(plaintext, password)
    digest = crypto.sha256(plaintext)
    body = sealed.salt + sealed.nonce + digest + sealed.body
    return make_header(len(body), sealed.encrypted) + body


def parse_header(data: bytes) -> Header:
    """Decode the repeated header. Raises ValueError when it is invalid."""
    if len(data) < HEADER_WIRE_LEN:
        raise ValueError("payload too short for a packet header")

    header = bytearray()
    for i in range(HEADER_LEN):
        votes = [data[(i * REPEAT) + k] for k in range(REPEAT)]
        header.append(max(set(votes), key=votes.count))

    fields = bytes(header[:12])
    if fields[:4] != MAGIC:
        raise ValueError("no valid packet found (bad magic)")
    if header[12] != crc8(fields):
        raise ValueError("packet header checksum mismatch")
    if header[4] != VERSION:
        raise ValueError(f"unsupported packet version {header[4]}")

    return Header(
        encrypted=bool(header[5] & FLAG_ENCRYPTED),
        body_len=int.from_bytes(header[8:12], "little"),
        ecc=ECC_NAMES.get(header[6], "none"),
        parity=header[7],
    )


def decode(data: bytes) -> Packet:
    """Parse a full packet (header + body). Raises ValueError when invalid."""
    header = parse_header(data)
    body = data[HEADER_WIRE_LEN : HEADER_WIRE_LEN + header.body_len]
    if len(body) != header.body_len:
        raise ValueError("payload truncated")
    return Packet(header=header, body=body)


def open_body(body: bytes, header: Header, password: str | None) -> bytes:
    """Decrypt and verify a body that has already been error-corrected."""
    if header.encrypted:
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


def open_body_lenient(
    body: bytes, header: Header, password: str | None
) -> tuple[bytes | None, bool]:
    """Best-effort decode of an error-corrected body."""
    if header.encrypted:
        if len(body) < 16 + 12 + HASH_LEN:
            raise ValueError("encrypted payload too short")
        salt, nonce, rest = body[:16], body[16:28], body[28:]
    else:
        salt, nonce, rest = b"", b"", body

    digest, sealed = rest[:HASH_LEN], rest[HASH_LEN:]
    try:
        plaintext = crypto.unseal(sealed, salt, nonce, password)
    except ValueError:
        return None, False
    return plaintext, crypto.sha256(plaintext) == digest


def open_packet(packet: Packet, password: str | None) -> bytes:
    """Decrypt and verify a parsed packet."""
    return open_body(packet.body, packet.header, password)


def open_packet_lenient(
    packet: Packet, password: str | None
) -> tuple[bytes | None, bool]:
    """Best-effort decode: returns ``(plaintext_or_None, hash_valid)``."""
    return open_body_lenient(packet.body, packet.header, password)

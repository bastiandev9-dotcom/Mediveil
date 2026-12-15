"""Tests for the payload packet format."""

import pytest

from app.core import packet


def test_roundtrip_plain():
    raw = packet.encode(b"pesan medis", None)
    pkt = packet.decode(raw)
    assert not pkt.header.encrypted
    assert packet.open_packet(pkt, None) == b"pesan medis"


def test_roundtrip_encrypted():
    raw = packet.encode(b"rahasia pasien", "pw")
    pkt = packet.decode(raw)
    assert pkt.header.encrypted
    assert packet.open_packet(pkt, "pw") == b"rahasia pasien"


def test_header_survives_bit_errors():
    raw = bytearray(packet.encode(b"payload", None))
    raw[1] ^= 0x01
    pkt = packet.decode(bytes(raw))
    assert packet.open_packet(pkt, None) == b"payload"


def test_bad_magic_rejected():
    with pytest.raises(ValueError, match="magic"):
        packet.parse_header(b"\x00" * packet.HEADER_WIRE_LEN)


def test_wrong_password_rejected():
    raw = packet.encode(b"payload", "benar")
    pkt = packet.decode(raw)
    with pytest.raises(ValueError):
        packet.open_packet(pkt, "salah")


def test_integrity_mismatch_detected():
    raw = bytearray(packet.encode(b"payload asli", None))
    raw[-1] ^= 0xFF
    pkt = packet.decode(bytes(raw))
    with pytest.raises(ValueError, match="integrity"):
        packet.open_packet(pkt, None)


def test_truncated_body_rejected():
    raw = packet.encode(b"x" * 50, None)[:-4]
    with pytest.raises(ValueError, match="truncated"):
        packet.decode(raw)


def test_lenient_returns_data_without_hash():
    raw = bytearray(packet.encode(b"payload asli", None))
    raw[-1] ^= 0xFF
    pkt = packet.decode(bytes(raw))
    data, hash_valid = packet.open_packet_lenient(pkt, None)
    assert data
    assert not hash_valid

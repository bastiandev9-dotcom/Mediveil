"""Tests for the payload packet format."""

import pytest

from app.core import packet

RECORD = {
    "name": "Pasien Fiktif",
    "medical_record_id": "RM-001",
    "age": 42,
    "sex": "L",
    "diagnosis": "Observasi",
}


def test_roundtrip_plain():
    plaintext = packet.patient_to_json(RECORD)
    raw = packet.encode(plaintext, None, "hybrid")
    pkt = packet.decode(raw)
    assert pkt.header.method == "hybrid"
    assert not pkt.header.encrypted
    assert packet.open_packet(pkt, None) == plaintext


def test_roundtrip_encrypted():
    plaintext = b"data pasien rahasia"
    raw = packet.encode(plaintext, "pw", "pvd", "rs", 16)
    pkt = packet.decode(raw)
    assert pkt.header.method == "pvd"
    assert pkt.header.ecc == "rs"
    assert pkt.header.parity == 16
    assert pkt.header.encrypted
    assert packet.open_packet(pkt, "pw") == plaintext


def test_header_survives_bit_errors():
    raw = packet.encode(b"payload", None, "lsb")
    corrupted = bytearray(raw)
    corrupted[1] ^= 0x01  # one bit in the repeated magic
    pkt = packet.decode(bytes(corrupted))
    assert pkt.header.method == "lsb"


def test_bad_magic_rejected():
    with pytest.raises(ValueError, match="magic"):
        packet.parse_header(b"\x00" * packet.HEADER_WIRE_LEN)


def test_wrong_password_rejected():
    raw = packet.encode(b"payload", "benar", "hybrid")
    pkt = packet.decode(raw)
    with pytest.raises(ValueError):
        packet.open_packet(pkt, "salah")


def test_integrity_mismatch_detected():
    raw = bytearray(packet.encode(b"payload asli", None, "hybrid"))
    raw[-1] ^= 0xFF
    pkt = packet.decode(bytes(raw))
    with pytest.raises(ValueError, match="integrity"):
        packet.open_packet(pkt, None)


def test_truncated_body_rejected():
    raw = packet.encode(b"x" * 50, None, "hybrid")[:-4]
    with pytest.raises(ValueError, match="truncated"):
        packet.decode(raw)

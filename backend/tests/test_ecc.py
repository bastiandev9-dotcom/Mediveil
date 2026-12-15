"""Tests for Reed-Solomon error correction."""

import pytest

from app.core import ecc


def test_roundtrip_without_errors():
    data = bytes(range(64))
    coded = ecc.encode(data, 16)
    assert len(coded) == len(data) + 16
    assert ecc.decode(coded, 16) == data


def test_corrects_burst_errors():
    data = b"rekam medis pasien fiktif " * 4
    coded = bytearray(ecc.encode(data, 32))
    for i in range(10, 20):
        coded[i] ^= 0xA5
    assert ecc.decode(bytes(coded), 32) == data


def test_uncorrectable_raises():
    data = b"x" * 32
    coded = bytearray(ecc.encode(data, 8))
    for i in range(len(coded)):
        coded[i] ^= 0xFF
    with pytest.raises(ecc.ECCError):
        ecc.decode(bytes(coded), 8)


def test_zero_parity_is_passthrough():
    assert ecc.encode(b"abc", 0) == b"abc"
    assert ecc.decode(b"abc", 0) == b"abc"

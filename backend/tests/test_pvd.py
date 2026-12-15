"""Tests for PVD and LSB pair primitives."""

import numpy as np

from app.core import lsb, pvd


def test_pvd_roundtrip_every_range():
    table = pvd.PVD_CLASSIC
    for a, b in [(100, 90), (10, 200), (50, 55), (0, 255), (128, 128), (3, 250)]:
        d = abs(a - b)
        n = pvd.bits_for(d, table)
        value = (2**n - 1) & 0b101
        sa, sb = pvd.embed_pair(a, b, value, table)
        assert 0 <= sa <= 255 and 0 <= sb <= 255
        got, got_n = pvd.extract_pair(sa, sb, table)
        assert got_n == n
        assert got == value


def test_pvd_stays_in_bounds_at_extremes():
    table = pvd.PVD_ADAPTIVE
    for a, b in [(0, 0), (0, 255), (255, 0), (255, 255), (1, 254)]:
        for value in range(8):
            sa, sb = pvd.embed_pair(a, b, value, table)
            assert 0 <= sa <= 255 and 0 <= sb <= 255


def test_pvd_preserves_order():
    a, b = 40, 120
    sa, sb = pvd.embed_pair(a, b, 3, pvd.PVD_CLASSIC)
    assert sa < sb


def test_lsb_roundtrip():
    bits = np.array([1, 0], dtype=np.uint8)
    a, b = lsb.embed_pair(100, 101, bits)
    assert (a & 1, b & 1) == (1, 0)
    assert np.array_equal(lsb.extract_pair(a, b), bits)

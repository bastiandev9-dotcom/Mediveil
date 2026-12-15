"""Tests for QIM bit embedding."""

import pytest

from app.core import qim


@pytest.mark.parametrize("step", [8.0, 16.0, 32.0])
def test_qim_roundtrip(step: float):
    for coef in (-40.3, -3.2, 0.1, 5.7, 88.1):
        for bit in (0, 1):
            out = qim.embed_bit(coef, bit, step)
            assert qim.extract_bit(out, step) == bit
            assert abs(out - coef) <= step

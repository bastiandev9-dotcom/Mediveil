"""End-to-end tests for the medical case."""

import numpy as np
import pytest
from PIL import Image

from app.core import hybrid, medical, packet
from helpers import RECORD, color_phantom, phantom


@pytest.mark.parametrize("method", ["lsb", "pvd", "hybrid"])
def test_embed_extract_roundtrip(method: str):
    img = phantom()
    out = medical.embed_record(img, RECORD, "pw", method=method, roi_mode="auto")
    assert out.stego.mode == "L"
    assert out.metrics["psnr"] > 30
    ext = medical.extract_record(out.stego, "pw", method="auto", roi_mode="auto")
    assert ext.ok, ext.error
    assert ext.hash_valid
    assert ext.record == RECORD
    assert ext.method == method


@pytest.mark.parametrize("method", ["lsb", "pvd", "hybrid"])
def test_color_embed_extract_roundtrip(method: str):
    img = color_phantom()
    out = medical.embed_record(img, RECORD, "pw", method=method, roi_mode="auto")
    assert out.stego.mode == "RGB"
    ext = medical.extract_record(out.stego, "pw", method="auto", roi_mode="auto")
    assert ext.ok, ext.error
    assert ext.record == RECORD

    mask = medical.resolve_mask(np.asarray(img), "auto", None)
    before = np.asarray(img)
    after = np.asarray(out.stego)
    assert np.array_equal(before[mask], after[mask])


def test_wrong_password_reports_integrity_failure():
    out = medical.embed_record(phantom(), RECORD, "benar", method="hybrid")
    ext = medical.extract_record(out.stego, "salah", method="hybrid")
    assert not ext.ok
    assert not ext.hash_valid


def test_no_payload_on_clean_image():
    ext = medical.extract_record(phantom(), None, method="auto")
    assert not ext.ok
    assert ext.record is None


def test_capacity_error_when_too_small():
    small = Image.new("L", (16, 16), 128)
    with pytest.raises(hybrid.CapacityError):
        medical.embed_record(small, RECORD, None, method="hybrid", roi_mode="none")


def test_ecc_roundtrip():
    out = medical.embed_record(
        phantom(), RECORD, "pw", method="hybrid", ecc="rs", parity=16
    )
    ext = medical.extract_record(out.stego, "pw", method="hybrid")
    assert ext.ok and ext.record == RECORD


def test_analyze_pair():
    img = phantom()
    out = medical.embed_record(img, RECORD, "pw", method="hybrid")
    result = medical.analyze_pair(img, out.stego, "pw", "hybrid")
    assert result["extract"]["ok"]
    assert result["metrics"]["psnr"] > 30
    assert result["diff_png_b64"]


def test_robustness_jpeg_reports_ber():
    out = medical.embed_record(phantom(), RECORD, None, method="hybrid")
    plaintext = packet.patient_to_json(RECORD)
    results = medical.run_attacks(
        out.stego, plaintext, None, "hybrid", "auto", None, ["jpeg90", "resize50"]
    )
    assert len(results) == 2
    assert all(r.name for r in results)
    assert all(not r.hash_valid for r in results)
    assert all(r.error is not None or (r.ber or 0) > 0 for r in results)


def test_compare_variants():
    rows = medical.compare_variants(
        phantom(),
        RECORD,
        "pw",
        [("lsb", "none", 0), ("hybrid", "none", 0), ("hybrid", "rs", 16)],
    )
    assert len(rows) == 3
    assert all(r.extract_ok for r in rows)
    assert rows[1].capacity_bits >= rows[0].capacity_bits

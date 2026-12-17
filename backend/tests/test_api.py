"""API tests for the medical endpoints."""

from __future__ import annotations

import io
import json

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from helpers import RECORD, color_phantom, phantom, png_bytes

client = TestClient(app)


def _files(data: bytes, name: str = "citra.png", mime: str = "image/png") -> dict:
    return {"file": (name, data, mime)}


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_embed_download_extract():
    response = client.post(
        "/api/medical/embed",
        files=_files(png_bytes(phantom())),
        data={"patient_json": json.dumps(RECORD), "password": "pw"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["encrypted"]
    assert body["used_bits"] <= body["capacity_bits"]

    download = client.get(body["download_url"])
    assert download.status_code == 200
    assert download.headers.get("content-disposition", "").startswith("attachment")

    extract = client.post(
        "/api/medical/extract",
        files=_files(download.content, "stego.png"),
        data={"password": "pw"},
    )
    assert extract.status_code == 200
    result = extract.json()
    assert result["ok"]
    assert result["hash_valid"]
    assert result["record"] == RECORD


def test_color_embed_keeps_rgb():
    response = client.post(
        "/api/medical/embed",
        files=_files(png_bytes(color_phantom())),
        data={"patient_json": json.dumps(RECORD), "exam_type": "external"},
    )
    assert response.status_code == 200, response.text
    download = client.get(response.json()["download_url"])
    assert Image.open(io.BytesIO(download.content)).mode == "RGB"


def test_extract_wrong_password():
    response = client.post(
        "/api/medical/embed",
        files=_files(png_bytes(phantom())),
        data={"patient_json": json.dumps(RECORD), "password": "benar"},
    )
    download = client.get(response.json()["download_url"])
    extract = client.post(
        "/api/medical/extract",
        files=_files(download.content, "stego.png"),
        data={"password": "salah"},
    )
    assert extract.status_code == 200
    result = extract.json()
    assert not result["ok"]
    assert not result["hash_valid"]


def test_robustness_endpoint():
    embed = client.post(
        "/api/medical/embed",
        files=_files(png_bytes(phantom())),
        data={"patient_json": json.dumps(RECORD)},
    )
    stego = client.get(embed.json()["download_url"]).content
    buf = io.BytesIO()
    Image.open(io.BytesIO(stego)).save(buf, format="JPEG", quality=70)

    response = client.post(
        "/api/medical/robustness",
        files={
            "file": ("stego.png", stego, "image/png"),
            "modified": ("modified.jpg", buf.getvalue(), "image/jpeg"),
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["original"]["ok"]
    assert body["image"]["same_size"]
    assert body["image"]["mse"] > 0
    assert body["image"]["diff_png_b64"]
    assert body["verdict"] in {
        "utuh",
        "pesan_sama",
        "berbeda",
        "tidak_terverifikasi",
        "gagal_ekstraksi",
    }


def test_unsupported_file_type():
    response = client.post(
        "/api/medical/embed",
        files=_files(b"bukan gambar", "catatan.txt", "text/plain"),
        data={"patient_json": json.dumps(RECORD)},
    )
    assert response.status_code == 415


def test_missing_patient_json():
    response = client.post(
        "/api/medical/embed",
        files=_files(png_bytes(phantom())),
    )
    assert response.status_code == 422


def test_exam_type_rejects_mismatch():
    internal = client.post(
        "/api/medical/embed",
        files=_files(png_bytes(color_phantom())),
        data={"patient_json": json.dumps(RECORD)},
    )
    assert internal.status_code == 422

    external = client.post(
        "/api/medical/embed",
        files=_files(png_bytes(phantom())),
        data={"patient_json": json.dumps(RECORD), "exam_type": "external"},
    )
    assert external.status_code == 422


def test_embed_lsb_and_extract_auto():
    response = client.post(
        "/api/medical/embed",
        files=_files(png_bytes(phantom())),
        data={"patient_json": json.dumps(RECORD), "method": "lsb"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["method"] == "lsb"
    download = client.get(response.json()["download_url"])
    extract = client.post(
        "/api/medical/extract",
        files=_files(download.content, "stego.png"),
    )
    assert extract.status_code == 200
    assert extract.json()["ok"]
    assert extract.json()["method"] == "lsb"


def test_preview_endpoint():
    response = client.post(
        "/api/medical/preview",
        files=_files(png_bytes(phantom())),
        data={"method": "hybrid", "roi_mode": "auto"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["capacity_bits"] > 0
    assert 0 <= body["roi_ratio"] <= 1
    assert body["mask_png_b64"]
    assert body["overlay_png_b64"]


def test_compare_methods_endpoint():
    response = client.post(
        "/api/medical/compare-methods",
        files=_files(png_bytes(phantom())),
        data={
            "patient_json": json.dumps(RECORD),
            "methods": "lsb,hybrid,dct-qim",
            "parity": "64",
        },
    )
    assert response.status_code == 200, response.text
    rows = response.json()["rows"]
    assert len(rows) == 3
    assert {row["method"] for row in rows} == {"lsb", "hybrid", "dct-qim"}
    assert all(row["capacity_bits"] > 0 for row in rows)

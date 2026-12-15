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
        data={"patient_json": json.dumps(RECORD)},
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

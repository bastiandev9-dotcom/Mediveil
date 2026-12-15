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


def _embed(password: str = "pw", method: str = "hybrid", **extra) -> dict:
    data = {
        "patient_json": json.dumps(RECORD),
        "password": password,
        "method": method,
        "roi_mode": "auto",
    }
    data.update(extra)
    response = client.post(
        "/api/medical/embed", files=_files(png_bytes(phantom())), data=data
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_capacity_returns_mask_and_overlay():
    response = client.post(
        "/api/medical/capacity",
        files=_files(png_bytes(phantom())),
        data={"method": "hybrid", "roi_mode": "auto"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["capacity_bits"] > 0
    assert 0 <= body["roi_ratio"] <= 1
    assert body["mask_png_b64"]
    assert body["overlay_png_b64"]


def test_color_capacity():
    response = client.post(
        "/api/medical/capacity",
        files=_files(png_bytes(color_phantom())),
        data={"method": "hybrid", "roi_mode": "auto"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["capacity_bits"] > 0
    assert body["overlay_png_b64"]


def test_embed_download_extract():
    body = _embed()
    assert body["metrics"]["psnr"] > 30
    assert body["bpp"] > 0

    download = client.get(body["download_url"])
    assert download.status_code == 200
    assert download.headers.get("content-disposition", "").startswith("attachment")

    response = client.post(
        "/api/medical/extract",
        files=_files(download.content, "stego.png"),
        data={"password": "pw", "method": "auto", "roi_mode": "auto"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["ok"]
    assert result["hash_valid"]
    assert result["record"] == RECORD


def test_color_embed_download_extract():
    response = client.post(
        "/api/medical/embed",
        files=_files(png_bytes(color_phantom())),
        data={
            "patient_json": json.dumps(RECORD),
            "password": "pw",
            "method": "hybrid",
            "roi_mode": "auto",
        },
    )
    assert response.status_code == 200, response.text
    download = client.get(response.json()["download_url"])
    assert download.status_code == 200
    assert Image.open(io.BytesIO(download.content)).mode == "RGB"

    extract = client.post(
        "/api/medical/extract",
        files=_files(download.content, "stego.png"),
        data={"password": "pw", "method": "auto", "roi_mode": "auto"},
    )
    assert extract.status_code == 200
    result = extract.json()
    assert result["ok"]
    assert result["record"] == RECORD


def test_extract_wrong_password():
    body = _embed(password="benar")
    download = client.get(body["download_url"])
    response = client.post(
        "/api/medical/extract",
        files=_files(download.content, "stego.png"),
        data={"password": "salah", "method": "hybrid"},
    )
    assert response.status_code == 200
    result = response.json()
    assert not result["ok"]
    assert not result["hash_valid"]


def test_analyze_endpoint():
    original = phantom()
    body = _embed(method="hybrid")
    stego = client.get(body["download_url"]).content
    response = client.post(
        "/api/medical/analyze",
        files={
            "original": ("asli.png", png_bytes(original), "image/png"),
            "stego": ("stego.png", stego, "image/png"),
        },
        data={"password": "pw", "method": "hybrid"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["extract"]["ok"]
    assert result["metrics"]["psnr"] > 30
    assert result["diff_png_b64"]


def test_robustness_endpoint():
    body = _embed(password="", method="hybrid")
    stego = client.get(body["download_url"]).content
    response = client.post(
        "/api/medical/robustness",
        files=_files(stego, "stego.png"),
        data={"method": "hybrid", "attacks": "jpeg90,resize50"},
    )
    assert response.status_code == 200, response.text
    attacks = response.json()["attacks"]
    assert [a["name"] for a in attacks] == ["jpeg90", "resize50"]
    assert all("hash_valid" in a for a in attacks)


def test_compare_endpoint():
    response = client.post(
        "/api/medical/compare",
        files=_files(png_bytes(phantom())),
        data={
            "patient_json": json.dumps(RECORD),
            "password": "pw",
            "methods": "lsb,hybrid,hybrid",
            "parities": "0,0,16",
        },
    )
    assert response.status_code == 200, response.text
    rows = response.json()["rows"]
    assert len(rows) == 3
    assert all(row["extract_ok"] for row in rows)


def test_invalid_patient_json():
    response = client.post(
        "/api/medical/embed",
        files=_files(png_bytes(phantom())),
        data={"patient_json": "{}", "method": "hybrid"},
    )
    assert response.status_code == 422


def test_unsupported_file_type():
    response = client.post(
        "/api/medical/capacity",
        files=_files(b"bukan gambar", "catatan.txt", "text/plain"),
        data={"method": "hybrid"},
    )
    assert response.status_code == 415

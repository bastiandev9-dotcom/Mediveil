"""Medical-image steganography endpoints."""

from __future__ import annotations

import base64
import io
import json

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError

from app import temp
from app.core import medical, stego
from app.schemas import (
    EmbedResponse,
    ExtractResponse,
    PatientRecord,
    RobustnessResponse,
)

router = APIRouter(prefix="/api/medical", tags=["medical"])

SUPPORTED = (".png", ".bmp", ".tif", ".tiff", ".jpg", ".jpeg")


def _read_image(raw: bytes, name: str = "") -> Image.Image:
    if name and not name.lower().endswith(SUPPORTED):
        raise HTTPException(415, f"format tidak didukung: {name}")
    try:
        img = Image.open(io.BytesIO(raw))
        if img.mode in ("L", "I", "I;16", "F"):
            return img.convert("L")
        return img.convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(400, f"citra tidak bisa dibaca: {exc}") from exc


def _parse_record(record_json: str) -> dict:
    try:
        record = PatientRecord.model_validate(json.loads(record_json))
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(422, f"data rekam medis tidak valid: {exc}") from exc
    return record.model_dump()


@router.post("/embed", response_model=EmbedResponse)
async def embed(
    file: UploadFile = File(...),
    patient_json: str = Form(...),
    password: str = Form(""),
) -> EmbedResponse:
    record = _parse_record(patient_json)
    message = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    img = _read_image(await file.read(), file.filename or "")
    try:
        outcome = medical.embed_message(img, message, password or None)
    except stego.CapacityError as exc:
        raise HTTPException(413, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    out_path = temp.new_path(".png")
    outcome.stego.save(out_path, format="PNG")
    return EmbedResponse(
        encrypted=outcome.encrypted,
        capacity_bits=outcome.capacity_bits,
        used_bits=outcome.used_bits,
        copies=outcome.copies,
        output_name="stego_medis.png",
        download_url=f"/api/medical/download/{out_path.name}",
    )


@router.post("/extract", response_model=ExtractResponse)
async def extract(
    file: UploadFile = File(...),
    password: str = Form(""),
) -> ExtractResponse:
    img = _read_image(await file.read(), file.filename or "")
    outcome = medical.extract_message(img, password or None)

    record = None
    if outcome.message is not None:
        try:
            parsed = json.loads(outcome.message)
            if isinstance(parsed, dict):
                record = parsed
        except json.JSONDecodeError:
            pass

    return ExtractResponse(
        ok=outcome.ok,
        encrypted=outcome.encrypted,
        hash_valid=outcome.hash_valid,
        message=outcome.message,
        record=record,
        error=outcome.error,
    )


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


@router.post("/robustness", response_model=RobustnessResponse)
async def robustness(
    file: UploadFile = File(...),
    modified: UploadFile = File(...),
    password: str = Form(""),
) -> RobustnessResponse:
    original_img = _read_image(await file.read(), file.filename or "")
    modified_img = _read_image(await modified.read(), modified.filename or "")
    outcome = medical.compare_stego(original_img, modified_img, password or None)

    return RobustnessResponse(
        original={
            "ok": outcome.original.ok,
            "hash_valid": outcome.original.hash_valid,
            "message": outcome.original.message,
            "ber": None,
            "error": outcome.original.error,
        },
        modified={
            "ok": outcome.modified.header_ok,
            "hash_valid": outcome.modified.hash_valid,
            "message": (
                outcome.modified.plaintext.decode("utf-8", errors="replace")
                if outcome.modified.plaintext is not None
                else None
            ),
            "ber": outcome.ber,
            "error": outcome.modified.error,
        },
        image={
            **outcome.image,
            "diff_png_b64": _b64(outcome.diff_png) if outcome.diff_png else None,
        },
        verdict=outcome.verdict,
    )


@router.get("/download/{name}")
async def download(name: str) -> FileResponse:
    if "/" in name or "\\" in name or ".." in name:
        raise HTTPException(400, "nama file tidak valid")
    path = temp.ensure_root() / name
    if not path.is_file():
        raise HTTPException(404, "file tidak ditemukan")
    return FileResponse(path, filename=name, content_disposition_type="attachment")

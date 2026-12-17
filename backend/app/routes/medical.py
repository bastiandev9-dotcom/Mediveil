"""Medical-image steganography endpoints."""

from __future__ import annotations

import base64
import io
import json

import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError

from app import temp
from app.core import medical, methods, roi
from app.schemas import (
    CompareResponse,
    EmbedResponse,
    ExtractResponse,
    ImageDiffModel,
    PatientRecord,
    PreviewResponse,
    RobustnessResponse,
    SideResult,
)

router = APIRouter(prefix="/api/medical", tags=["medical"])

SUPPORTED = (".png", ".bmp", ".tif", ".tiff", ".jpg", ".jpeg")
EXAM_TYPES = {"internal", "external"}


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


def _check_method(method: str, allow_auto: bool = True) -> str:
    value = method.lower()
    if value == "auto":
        if allow_auto:
            return value
        raise HTTPException(400, "metode 'auto' tidak dipakai di sini")
    try:
        return methods.normalize(value)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _check_exam(exam_type: str, img: Image.Image) -> str:
    value = exam_type.lower()
    if value not in EXAM_TYPES:
        raise HTTPException(400, "exam_type harus 'internal' atau 'external'")
    if value == "internal" and img.mode != "L":
        raise HTTPException(
            422,
            "Mode X-ray hanya menerima citra grayscale. Konversi manual dulu "
            "atau pilih Luar tubuh.",
        )
    if value == "external" and img.mode != "RGB":
        raise HTTPException(
            422,
            "Mode luar tubuh membutuhkan citra berwarna. Pilih X-ray untuk "
            "citra grayscale.",
        )
    return value


def _parse_record(record_json: str) -> dict:
    try:
        record = PatientRecord.model_validate(json.loads(record_json))
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(422, f"data rekam medis tidak valid: {exc}") from exc
    return record.model_dump()


def _record_from_message(message: str | None) -> dict | None:
    if not message:
        return None
    try:
        data = json.loads(message)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _mask_png(mask: np.ndarray | None) -> bytes:
    if mask is None:
        return b""
    buf = io.BytesIO()
    Image.fromarray((mask.astype("uint8") * 255), "L").save(buf, format="PNG")
    return buf.getvalue()


@router.post("/preview", response_model=PreviewResponse)
async def preview(
    file: UploadFile = File(...),
    method: str = Form("dct-qim"),
    password: str = Form(""),
    roi_mode: str = Form("auto"),
    mask: UploadFile | None = File(None),
) -> PreviewResponse:
    method = _check_method(method, allow_auto=False)
    img = _read_image(await file.read(), file.filename or "")
    mask_raw = await mask.read() if mask else None
    try:
        resolved = medical.resolve_mask(img, roi_mode, mask_raw)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    bits = methods.capacity_bits(img, method, password or None, resolved)
    overlay = roi.overlay(np.asarray(img), resolved)
    return PreviewResponse(
        method=method,
        capacity_bits=bits,
        pixels=img.width * img.height,
        roi_ratio=medical.roi_ratio(resolved, (img.height, img.width)),
        mask_png_b64=_b64(_mask_png(resolved)),
        overlay_png_b64=_b64(roi.to_png_bytes(overlay)),
    )


@router.post("/embed", response_model=EmbedResponse)
async def embed(
    file: UploadFile = File(...),
    patient_json: str = Form(...),
    password: str = Form(""),
    method: str = Form("dct-qim"),
    parity: int = Form(128),
    roi_mode: str = Form("auto"),
    exam_type: str = Form("internal"),
    mask: UploadFile | None = File(None),
) -> EmbedResponse:
    record = _parse_record(patient_json)
    method = _check_method(method, allow_auto=False)
    if not 0 <= parity <= 192:
        raise HTTPException(400, "parity harus 0-192")

    img = _read_image(await file.read(), file.filename or "")
    _check_exam(exam_type, img)
    mask_raw = await mask.read() if mask else None

    try:
        resolved = medical.resolve_mask(img, roi_mode, mask_raw)
        outcome = medical.embed_message(
            img,
            json.dumps(record, ensure_ascii=False, separators=(",", ":")),
            password or None,
            method,
            parity,
            resolved,
        )
    except medical.CapacityError as exc:
        raise HTTPException(413, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    out_path = temp.new_path(".png")
    outcome.stego.save(out_path, format="PNG")
    return EmbedResponse(
        method=outcome.method,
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
    method: str = Form("auto"),
    roi_mode: str = Form("auto"),
    mask: UploadFile | None = File(None),
) -> ExtractResponse:
    img = _read_image(await file.read(), file.filename or "")
    mask_raw = await mask.read() if mask else None
    try:
        masks = medical.mask_candidates(img, roi_mode, mask_raw)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    best = None
    for candidate in masks:
        outcome = medical.extract_message(
            img, password or None, method, candidate
        )
        if outcome.ok:
            best = outcome
            break
        if best is None or (outcome.header_ok and not best.header_ok):
            best = outcome

    if best is None:
        raise HTTPException(400, "tidak ada kandidat mask yang bisa dibaca")

    return ExtractResponse(
        ok=best.ok,
        method=best.method,
        encrypted=best.encrypted,
        hash_valid=best.hash_ok,
        message=best.message,
        record=_record_from_message(best.message),
        image_mode=img.mode,
        error=best.error,
    )


@router.post("/robustness", response_model=RobustnessResponse)
async def robustness(
    file: UploadFile = File(...),
    modified: UploadFile = File(...),
    password: str = Form(""),
    method: str = Form("auto"),
    roi_mode: str = Form("auto"),
    mask: UploadFile | None = File(None),
) -> RobustnessResponse:
    original_img = _read_image(await file.read(), file.filename or "")
    modified_img = _read_image(await modified.read(), modified.filename or "")
    mask_raw = await mask.read() if mask else None

    try:
        masks = medical.mask_candidates(original_img, roi_mode, mask_raw)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    best = None
    for candidate in masks:
        outcome = medical.compare_stego(
            original_img, modified_img, password or None, method, candidate
        )
        if outcome.modified.hash_valid:
            best = outcome
            break
        if best is None or (
            outcome.modified.header_ok and not best.modified.header_ok
        ):
            best = outcome

    if best is None:
        raise HTTPException(400, "tidak ada kandidat mask yang bisa dibaca")

    return RobustnessResponse(
        original=SideResult(
            ok=best.original.ok,
            hash_valid=best.original.hash_ok,
            message=best.original.message,
            ber=None,
            error=best.original.error,
        ),
        modified=SideResult(
            ok=best.modified.header_ok,
            hash_valid=best.modified.hash_valid,
            message=(
                best.modified.plaintext.decode("utf-8", errors="replace")
                if best.modified.plaintext is not None
                else None
            ),
            ber=best.ber,
            error=best.modified.error,
        ),
        image=ImageDiffModel(
            **best.image,
            diff_png_b64=_b64(best.diff_png) if best.diff_png else None,
        ),
        verdict=best.verdict,
    )


@router.post("/compare-methods", response_model=CompareResponse)
async def compare_methods(
    file: UploadFile = File(...),
    patient_json: str = Form(...),
    password: str = Form(""),
    method_list: str = Form("lsb,pvd,hybrid,dct-qim", alias="methods"),
    parity: int = Form(128),
    roi_mode: str = Form("auto"),
    mask: UploadFile | None = File(None),
) -> CompareResponse:
    record = _parse_record(patient_json)
    if not 0 <= parity <= 192:
        raise HTTPException(400, "parity harus 0-192")

    names = [_check_method(m.strip(), allow_auto=False) for m in method_list.split(",") if m.strip()]
    if not names:
        raise HTTPException(400, "pilih minimal satu metode")

    img = _read_image(await file.read(), file.filename or "")
    mask_raw = await mask.read() if mask else None
    try:
        resolved = medical.resolve_mask(img, roi_mode, mask_raw)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    rows = medical.compare_methods(
        img,
        json.dumps(record, ensure_ascii=False, separators=(",", ":")),
        password or None,
        names,
        parity,
        resolved,
    )
    return CompareResponse(rows=[r.__dict__ for r in rows])


@router.get("/download/{name}")
async def download(name: str) -> FileResponse:
    if "/" in name or "\\" in name or ".." in name:
        raise HTTPException(400, "nama file tidak valid")
    path = temp.ensure_root() / name
    if not path.is_file():
        raise HTTPException(404, "file tidak ditemukan")
    return FileResponse(path, filename=name, content_disposition_type="attachment")

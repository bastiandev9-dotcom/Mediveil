"""Medical-record steganography endpoints."""

from __future__ import annotations

import base64
import io
import json

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError

from app import temp
from app.core import hybrid, medical, metrics, roi
from app.schemas import (
    AnalyzeResponse,
    CapacityResponse,
    CompareResponse,
    EmbedResponse,
    ExtractResponse,
    PatientRecord,
    RobustnessResponse,
)

router = APIRouter(prefix="/api/medical", tags=["medical"])

SUPPORTED = (".png", ".bmp", ".tif", ".tiff", ".jpg", ".jpeg")
METHODS = {"lsb", "pvd", "hybrid"}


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


def _check_method(method: str) -> str:
    method = method.lower()
    if method not in METHODS and method != "auto":
        raise HTTPException(400, f"metode tidak dikenal: {method}")
    return method


def _parse_record(record_json: str) -> dict:
    try:
        record = PatientRecord.model_validate(json.loads(record_json))
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(422, f"data rekam medis tidak valid: {exc}") from exc
    return record.model_dump()


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _mask_png(mask) -> bytes:
    import numpy as np

    arr = (mask.astype("uint8") * 255) if mask is not None else None
    if arr is None:
        return b""
    buf = io.BytesIO()
    Image.fromarray(arr, "L").save(buf, format="PNG")
    return buf.getvalue()


@router.post("/capacity", response_model=CapacityResponse)
async def capacity(
    file: UploadFile = File(...),
    method: str = Form("hybrid"),
    roi_mode: str = Form("auto"),
    password: str = Form(""),
    mask: UploadFile | None = File(None),
) -> CapacityResponse:
    method = _check_method(method)
    if method == "auto":
        method = "hybrid"
    img = _read_image(await file.read(), file.filename or "")
    mask_raw = await mask.read() if mask else None
    arr = medical._array(img)
    try:
        resolved = medical.resolve_mask(arr, roi_mode, mask_raw)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    bits = hybrid.capacity_bits(img, method, resolved, password or None)
    overlay = roi.overlay(arr, resolved)
    return CapacityResponse(
        capacity_bits=bits,
        pixels=img.width * img.height,
        roi_ratio=medical.roi_ratio(resolved, arr.shape),
        mask_png_b64=_b64(_mask_png(resolved)),
        overlay_png_b64=_b64(roi.to_png_bytes(overlay)),
    )


@router.post("/embed", response_model=EmbedResponse)
async def embed(
    file: UploadFile = File(...),
    patient_json: str = Form(...),
    password: str = Form(""),
    method: str = Form("hybrid"),
    roi_mode: str = Form("auto"),
    ecc: str = Form("none"),
    parity: int = Form(0),
    mask: UploadFile | None = File(None),
) -> EmbedResponse:
    method = _check_method(method)
    if method == "auto":
        method = "hybrid"
    if ecc not in {"none", "rs"}:
        raise HTTPException(400, f"skema ECC tidak dikenal: {ecc}")
    if ecc == "rs" and not 1 <= parity <= 64:
        raise HTTPException(400, "parity Reed-Solomon harus 1-64")
    record = _parse_record(patient_json)

    img = _read_image(await file.read(), file.filename or "")
    mask_raw = await mask.read() if mask else None
    try:
        outcome = medical.embed_record(
            img,
            record,
            password or None,
            method=method,
            roi_mode=roi_mode,
            mask_raw=mask_raw,
            ecc=ecc,
            parity=parity,
        )
    except hybrid.CapacityError as exc:
        raise HTTPException(413, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    out_path = temp.new_path(".png")
    outcome.stego.save(out_path, format="PNG")
    return EmbedResponse(
        method=outcome.method,
        ecc=outcome.ecc,
        parity=outcome.parity,
        encrypted=outcome.encrypted,
        capacity_bits=outcome.capacity_bits,
        used_bits=outcome.used_bits,
        bpp=outcome.bpp,
        metrics=outcome.metrics,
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
    method = _check_method(method)
    img = _read_image(await file.read(), file.filename or "")
    mask_raw = await mask.read() if mask else None
    outcome = medical.extract_record(
        img, password or None, method=method, roi_mode=roi_mode, mask_raw=mask_raw
    )
    return ExtractResponse(
        ok=outcome.ok,
        method=outcome.method,
        encrypted=outcome.encrypted,
        hash_valid=outcome.hash_valid,
        record=outcome.record,
        error=outcome.error,
    )


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(
    original: UploadFile = File(...),
    stego: UploadFile = File(...),
    password: str = Form(""),
    method: str = Form("auto"),
    roi_mode: str = Form("auto"),
    mask: UploadFile | None = File(None),
) -> AnalyzeResponse:
    before = _read_image(await original.read(), original.filename or "")
    after = _read_image(await stego.read(), stego.filename or "")
    if before.size != after.size:
        raise HTTPException(400, "dimensi citra asli dan stego harus sama")
    mask_raw = await mask.read() if mask else None
    try:
        result = medical.analyze_pair(
            before, after, password or None, method, roi_mode, mask_raw
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return AnalyzeResponse(**result)


@router.post("/robustness", response_model=RobustnessResponse)
async def robustness(
    file: UploadFile = File(...),
    password: str = Form(""),
    method: str = Form("hybrid"),
    roi_mode: str = Form("auto"),
    attacks: str = Form("jpeg90,jpeg70,jpeg50,gauss001,gauss01,salt01,salt05,resize50,crop10"),
    mask: UploadFile | None = File(None),
) -> RobustnessResponse:
    method = _check_method(method)
    if method == "auto":
        raise HTTPException(400, "pilih metode untuk uji ketahanan")
    img = _read_image(await file.read(), file.filename or "")
    mask_raw = await mask.read() if mask else None

    lenient = medical.extract_lenient(img, password or None, method, roi_mode, mask_raw)
    if lenient.plaintext is None:
        raise HTTPException(
            400, lenient.error or "payload tidak bisa dibaca dari citra ini"
        )

    names = [a.strip() for a in attacks.split(",") if a.strip()]
    try:
        results = medical.run_attacks(
            img, lenient.plaintext, password or None, method, roi_mode, mask_raw, names
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    return RobustnessResponse(
        method=method,
        attacks=[
            {
                "name": r.name,
                "description": r.description,
                "header_ok": r.header_ok,
                "hash_valid": r.hash_valid,
                "ber": r.ber,
                "error": r.error,
            }
            for r in results
        ],
    )


@router.post("/compare", response_model=CompareResponse)
async def compare(
    file: UploadFile = File(...),
    patient_json: str = Form(...),
    password: str = Form(""),
    methods: str = Form("lsb,pvd,hybrid,hybrid"),
    parities: str = Form("0,0,0,32"),
    roi_mode: str = Form("auto"),
    mask: UploadFile | None = File(None),
) -> CompareResponse:
    record = _parse_record(patient_json)
    img = _read_image(await file.read(), file.filename or "")
    mask_raw = await mask.read() if mask else None

    method_list = [m.strip() for m in methods.split(",") if m.strip()]
    parity_list = [int(p) for p in parities.split(",") if p.strip()]
    variants: list[tuple[str, str, int]] = []
    for i, method in enumerate(method_list):
        method = _check_method(method)
        if method == "auto":
            raise HTTPException(400, "metode 'auto' tidak dipakai di perbandingan")
        parity = parity_list[i] if i < len(parity_list) else 0
        variants.append((method, "rs" if parity > 0 else "none", parity))

    try:
        rows = medical.compare_variants(
            img, record, password or None, variants, roi_mode, mask_raw
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return CompareResponse(rows=[r.__dict__ for r in rows])


@router.get("/attacks")
async def list_attacks() -> dict:
    from app.core.attacks import ATTACKS

    return {"attacks": [{"name": k, "description": v[0]} for k, v in ATTACKS.items()]}


@router.get("/download/{name}")
async def download(name: str) -> FileResponse:
    if "/" in name or "\\" in name or ".." in name:
        raise HTTPException(400, "nama file tidak valid")
    path = temp.ensure_root() / name
    if not path.is_file():
        raise HTTPException(404, "file tidak ditemukan")
    return FileResponse(path, filename=name, content_disposition_type="attachment")

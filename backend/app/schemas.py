"""Request/response models for the medical steganography API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class PatientRecord(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    medical_record_id: str = Field(..., min_length=1, max_length=64)
    age: int = Field(..., ge=0, le=130)
    sex: str = Field(..., pattern="^(L|P|Laki-laki|Perempuan|Male|Female|Other)$")
    diagnosis: str = Field(..., min_length=1, max_length=2000)
    lab_results: str = Field("", max_length=2000)
    notes: str = Field("", max_length=2000)


class EmbedResponse(BaseModel):
    method: str
    encrypted: bool
    capacity_bits: int
    used_bits: int
    copies: int
    download_url: str
    output_name: str


class ExtractResponse(BaseModel):
    ok: bool
    method: str
    encrypted: bool
    hash_valid: bool
    message: str | None = None
    record: dict | None = None
    image_mode: str | None = None
    error: str | None = None


class SideResult(BaseModel):
    ok: bool
    hash_valid: bool
    message: str | None = None
    ber: float | None = None
    error: str | None = None


class ImageDiffModel(BaseModel):
    same_size: bool
    aligned: bool = False
    psnr: float | None = None
    mse: float | None = None
    changed_ratio: float | None = None
    diff_png_b64: str | None = None


class RobustnessResponse(BaseModel):
    original: SideResult
    modified: SideResult
    image: ImageDiffModel
    verdict: str


class PreviewResponse(BaseModel):
    method: str
    capacity_bits: int
    pixels: int
    roi_ratio: float
    mask_png_b64: str
    overlay_png_b64: str


class CompareRowModel(BaseModel):
    method: str
    capacity_bits: int
    used_bits: int
    bpp: float
    psnr: float | None = None
    mse: float
    ssim: float
    extract_ok: bool
    hash_valid: bool
    ber: float | None = None
    embed_ms: float
    extract_ms: float
    error: str | None = None


class CompareResponse(BaseModel):
    rows: list[CompareRowModel]

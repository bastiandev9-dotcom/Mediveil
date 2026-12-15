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


class CapacityResponse(BaseModel):
    capacity_bits: int
    pixels: int
    roi_ratio: float
    mask_png_b64: str
    overlay_png_b64: str


class EmbedResponse(BaseModel):
    method: str
    ecc: str
    parity: int
    encrypted: bool
    capacity_bits: int
    used_bits: int
    bpp: float
    metrics: dict
    download_url: str
    output_name: str


class ExtractResponse(BaseModel):
    ok: bool
    method: str
    encrypted: bool
    hash_valid: bool
    record: dict | None = None
    error: str | None = None


class AnalyzeResponse(BaseModel):
    metrics: dict
    diff_png_b64: str
    extract: ExtractResponse
    warnings: list[str]


class AttackResultModel(BaseModel):
    name: str
    description: str
    header_ok: bool
    hash_valid: bool
    ber: float | None = None
    error: str | None = None


class RobustnessResponse(BaseModel):
    method: str
    attacks: list[AttackResultModel]


class CompareRowModel(BaseModel):
    variant: str
    method: str
    ecc: str
    parity: int
    encrypted: bool
    capacity_bits: int
    used_bits: int
    bpp: float
    psnr: float | None
    mse: float
    ssim: float
    embed_ms: float
    extract_ms: float
    extract_ok: bool
    error: str | None = None


class CompareResponse(BaseModel):
    rows: list[CompareRowModel]

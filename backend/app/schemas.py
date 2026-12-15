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
    encrypted: bool
    capacity_bits: int
    used_bits: int
    copies: int
    download_url: str
    output_name: str


class ExtractResponse(BaseModel):
    ok: bool
    encrypted: bool
    hash_valid: bool
    message: str | None = None
    record: dict | None = None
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

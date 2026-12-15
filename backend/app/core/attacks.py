"""Simulated attacks used to measure payload survival."""

from __future__ import annotations

import io

import numpy as np
from PIL import Image

ATTACKS: dict[str, tuple[str, str]] = {
    "jpeg90": ("Kompresi JPEG kualitas 90", "jpeg"),
    "jpeg70": ("Kompresi JPEG kualitas 70", "jpeg"),
    "jpeg50": ("Kompresi JPEG kualitas 50", "jpeg"),
    "gauss001": ("Gaussian noise sigma 0.001", "gauss"),
    "gauss01": ("Gaussian noise sigma 0.01", "gauss"),
    "salt01": ("Salt & pepper 1%", "salt"),
    "salt05": ("Salt & pepper 5%", "salt"),
    "resize50": ("Resize 50% lalu dikembalikan", "resize"),
    "crop10": ("Crop 10% tiap tepi", "crop"),
}


def _jpeg(img: Image.Image, quality: int) -> Image.Image:
    buf = io.BytesIO()
    img.convert("L").save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("L")


def _gauss(img: Image.Image, sigma: float) -> Image.Image:
    arr = np.asarray(img.convert("L"), dtype=np.float64)
    noise = np.random.default_rng(7).normal(0.0, sigma * 255.0, arr.shape)
    return Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8), "L")


def _salt(img: Image.Image, amount: float) -> Image.Image:
    arr = np.asarray(img.convert("L")).copy()
    rng = np.random.default_rng(11)
    pick = rng.random(arr.shape)
    arr[pick < amount / 2] = 0
    arr[pick > 1 - amount / 2] = 255
    return Image.fromarray(arr, "L")


def _resize(img: Image.Image, scale: float) -> Image.Image:
    small = img.convert("L").resize(
        (max(1, int(img.width * scale)), max(1, int(img.height * scale))),
        Image.BILINEAR,
    )
    return small.resize(img.size, Image.BILINEAR)


def _crop(img: Image.Image, pct: float) -> Image.Image:
    w, h = img.size
    dx, dy = int(w * pct), int(h * pct)
    cropped = img.convert("L").crop((dx, dy, w - dx, h - dy))
    canvas = Image.new("L", img.size, 0)
    canvas.paste(cropped, ((w - cropped.width) // 2, (h - cropped.height) // 2))
    return canvas


def apply(name: str, img: Image.Image) -> Image.Image:
    if name not in ATTACKS:
        raise ValueError(f"serangan tidak dikenal: {name}")
    _, kind = ATTACKS[name]
    if kind == "jpeg":
        return _jpeg(img, int(name.removeprefix("jpeg")))
    if kind == "gauss":
        return _gauss(img, {"gauss001": 0.001, "gauss01": 0.01}[name])
    if kind == "salt":
        return _salt(img, {"salt01": 0.01, "salt05": 0.05}[name])
    if kind == "resize":
        return _resize(img, 0.5)
    if kind == "crop":
        return _crop(img, 0.10)
    raise ValueError(f"serangan tidak dikenal: {name}")


def describe(name: str) -> str:
    return ATTACKS.get(name, (name, ""))[0]

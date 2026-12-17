"""Dispatcher for the four embedding methods."""

from __future__ import annotations

import numpy as np
from PIL import Image

from app.core import pair_engine, robust

METHODS = ("lsb", "pvd", "hybrid", "dct-qim")
PAIR_METHODS = ("lsb", "pvd", "hybrid")

CapacityError = (pair_engine.CapacityError, robust.CapacityError)


def normalize(method: str) -> str:
    value = method.lower()
    if value not in METHODS:
        raise ValueError(f"metode tidak dikenal: {method}")
    return value


def method_list(method: str) -> list[str]:
    if method.lower() == "auto":
        return list(METHODS)
    return [normalize(method)]


def capacity_bits(
    image: Image.Image,
    method: str,
    password: str | None = None,
    mask: np.ndarray | None = None,
) -> int:
    method = normalize(method)
    if method == "dct-qim":
        return robust.capacity_bits(image, password, mask)
    return pair_engine.capacity_bits(image, method, mask, password)


def embed(
    image: Image.Image,
    payload: bytes,
    method: str,
    password: str | None = None,
    mask: np.ndarray | None = None,
) -> tuple[Image.Image, int]:
    """Return ``(stego_image, copies)``."""
    method = normalize(method)
    if method == "dct-qim":
        from app.core import bits

        out, _, _, copies = robust.embed_bits(
            image, bits.bytes_to_bits(payload), password, mask=mask
        )
        return out, copies
    return pair_engine.embed(image, payload, method, mask, password), 1


def extract_packet(
    image: Image.Image,
    method: str,
    password: str | None = None,
    mask: np.ndarray | None = None,
) -> bytes:
    method = normalize(method)
    if method == "dct-qim":
        return robust.extract_packet(image, password, mask)
    return pair_engine.extract_packet(image, method, mask, password)

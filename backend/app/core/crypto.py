"""AES-256-GCM encryption and SHA-256 integrity for medical payloads.

The wrapped payload layout is:
    salt (16 bytes) | nonce (12 bytes) | ciphertext || GCM tag

Key derivation uses PBKDF2-HMAC-SHA256. When no password is supplied the
plaintext is stored as-is; integrity is still checked with SHA-256 by the
packet layer.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

SALT_LEN = 16
NONCE_LEN = 12
KDF_ITERATIONS = 200_000
KEY_LEN = 32


@dataclass(frozen=True)
class Sealed:
    """Encrypted (or plain) body plus the salt/nonce used to produce it."""

    body: bytes
    salt: bytes
    nonce: bytes
    encrypted: bool


def derive_key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_LEN,
        salt=salt,
        iterations=KDF_ITERATIONS,
    )
    return kdf.derive(password.encode("utf-8"))


def sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def seal(plaintext: bytes, password: str | None) -> Sealed:
    """Encrypt ``plaintext`` when a password is given, otherwise pass through."""
    if not password:
        return Sealed(body=plaintext, salt=b"", nonce=b"", encrypted=False)

    salt = os.urandom(SALT_LEN)
    nonce = os.urandom(NONCE_LEN)
    key = derive_key(password, salt)
    ct = AESGCM(key).encrypt(nonce, plaintext, None)
    return Sealed(body=ct, salt=salt, nonce=nonce, encrypted=True)


def unseal(
    body: bytes, salt: bytes, nonce: bytes, password: str | None
) -> bytes:
    """Reverse :func:`seal`. Raises ValueError on tamper or wrong password."""
    if not salt and not nonce:
        return body
    if not password:
        raise ValueError("payload terenkripsi; password diperlukan")
    if len(salt) != SALT_LEN or len(nonce) != NONCE_LEN:
        raise ValueError("payload is missing salt/nonce")
    key = derive_key(password, salt)
    try:
        return AESGCM(key).decrypt(nonce, body, None)
    except Exception as exc:  # InvalidTag or similar
        raise ValueError("wrong password or corrupted payload") from exc


def prng_seed(password: str | None) -> int:
    """Deterministic 64-bit seed for pixel-pair shuffling.

    The password (not the random salt) is used so extraction can rebuild the
    same order before parsing the packet.
    """
    material = (password or "").encode("utf-8")
    digest = hashlib.sha256(b"mediveil-prng|" + material).digest()
    return int.from_bytes(digest[:8], "big")

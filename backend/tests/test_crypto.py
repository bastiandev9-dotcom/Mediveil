"""Tests for AES-GCM sealing and SHA-256 integrity."""

from app.core import crypto


def test_seal_unseal_with_password():
    sealed = crypto.seal(b"rahasia medis", "pw")
    assert sealed.encrypted
    assert crypto.unseal(sealed.body, sealed.salt, sealed.nonce, "pw") == b"rahasia medis"


def test_seal_without_password_is_passthrough():
    sealed = crypto.seal(b"plain", None)
    assert not sealed.encrypted
    assert crypto.unseal(sealed.body, sealed.salt, sealed.nonce, None) == b"plain"


def test_wrong_password_fails():
    sealed = crypto.seal(b"data", "benar")
    try:
        crypto.unseal(sealed.body, sealed.salt, sealed.nonce, "salah")
    except ValueError as exc:
        assert "wrong password" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("wrong password should fail")


def test_encrypted_payload_needs_password():
    sealed = crypto.seal(b"data", "pw")
    try:
        crypto.unseal(sealed.body, sealed.salt, sealed.nonce, None)
    except ValueError as exc:
        assert "password" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("missing password should fail")


def test_tamper_detected_by_gcm():
    sealed = crypto.seal(b"data", "pw")
    tampered = bytearray(sealed.body)
    tampered[-1] ^= 0xFF
    try:
        crypto.unseal(bytes(tampered), sealed.salt, sealed.nonce, "pw")
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("tampering should fail")


def test_sha256_matches_known_vector():
    assert (
        crypto.sha256(b"abc").hex()
        == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_prng_seed_is_deterministic_and_password_dependent():
    assert crypto.prng_seed("pw") == crypto.prng_seed("pw")
    assert crypto.prng_seed("pw") != crypto.prng_seed("lain")

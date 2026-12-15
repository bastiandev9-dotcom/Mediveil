"""Reed-Solomon error correction with a graceful fallback.

``reedsolo`` is used when installed. Otherwise a small GF(256) implementation
with the same API is used so the app keeps working without extra packages.
Parity bytes trade payload capacity for resilience against bit errors.
"""

from __future__ import annotations

from functools import lru_cache

try:  # pragma: no cover - depends on environment
    import reedsolo as _rs

    HAS_REEDSOLO = True
except Exception:  # pragma: no cover
    _rs = None
    HAS_REEDSOLO = False


class ECCError(ValueError):
    """Raised when errors exceed what the code can correct."""


_EXP = [0] * 512
_LOG = [0] * 256


def _init_tables() -> None:
    x = 1
    for i in range(255):
        _EXP[i] = x
        _LOG[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        _EXP[i] = _EXP[i - 255]


_init_tables()


def _mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _div(a: int, b: int) -> int:
    if b == 0:
        raise ZeroDivisionError("GF(256) division by zero")
    if a == 0:
        return 0
    return _EXP[(_LOG[a] - _LOG[b]) % 255]


def _generator(parity: int) -> list[int]:
    poly = [1]
    for i in range(parity):
        root = _EXP[i]
        new = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            new[j] ^= coef
            new[j + 1] ^= _mul(coef, root)
        poly = new
    return poly


def _rs_encode(data: bytes, parity: int) -> bytes:
    gen = _generator(parity)
    msg = list(data) + [0] * parity
    for i in range(len(data)):
        coef = msg[i]
        if coef:
            for j in range(len(gen)):
                msg[i + j] ^= _mul(gen[j], coef)
    return bytes(msg[len(data):])


def _rs_decode(codeword: bytes, parity: int) -> bytes:
    """Error correction using syndrome + Berlekamp-Massey + Chien + Forney."""
    n = len(codeword)
    msg = list(codeword)

    def syndromes() -> list[int]:
        out = []
        for i in range(parity):
            val = 0
            root = _EXP[i]
            for coef in msg:
                val = _mul(val, root) ^ coef
            out.append(val)
        return out

    synd = syndromes()
    if not any(synd):
        return bytes(msg[:-parity])

    # Berlekamp-Massey
    err_loc = [1]
    old_loc = [1]
    for i in range(parity):
        old_loc.append(0)
        delta = synd[i]
        for j in range(1, len(err_loc)):
            delta ^= _mul(err_loc[-(j + 1)], synd[i - j])
        if delta:
            if len(old_loc) > len(err_loc):
                new_loc = [_mul(coef, delta) for coef in old_loc]
                old_loc = [_div(coef, delta) for coef in err_loc]
                err_loc = new_loc
            for j, coef in enumerate(old_loc):
                err_loc[-(j + 1)] ^= _mul(coef, delta)

    errs = len(err_loc) - 1
    if errs * 2 > parity:
        raise ECCError("too many errors to correct")

    # Chien search for error positions
    positions = []
    for i in range(n):
        val = 0
        power = n - 1 - i
        for coef in err_loc:
            val = _mul(val, _EXP[power % 255]) ^ coef
        if val == 0:
            positions.append(i)
    if len(positions) != errs:
        raise ECCError("could not locate all errors")

    # Forney: solve magnitudes from the syndrome equations (GF(256) Gaussian).
    xs = [_EXP[(n - 1 - pos) % 255] for pos in positions]
    magnitudes = []
    for k, xk in enumerate(xs):
        # S_j = sum_k e_k * X_k^(j+1); solve for e_k with j = 0..errs-1
        rows = []
        for j in range(errs):
            rows.append([_EXP[(_LOG[xk] * (j + 1)) % 255] if xk else 0 for xk in xs] + [synd[j]])
        magnitudes = _gauss(rows)
        break

    for pos, mag in zip(positions, magnitudes):
        msg[pos] ^= mag

    if any(syndromes()):
        raise ECCError("uncorrectable errors remain")
    return bytes(msg[:-parity])


def _gauss(rows: list[list[int]]) -> list[int]:
    n = len(rows)
    for col in range(n):
        pivot = next((r for r in range(col, n) if rows[r][col]), None)
        if pivot is None:
            raise ECCError("singular error system")
        rows[col], rows[pivot] = rows[pivot], rows[col]
        inv = _div(1, rows[col][col])
        rows[col] = [_mul(v, inv) for v in rows[col]]
        for r in range(n):
            if r != col and rows[r][col]:
                factor = rows[r][col]
                rows[r] = [a ^ _mul(factor, b) for a, b in zip(rows[r], rows[col])]
    return [rows[i][-1] for i in range(n)]


@lru_cache(maxsize=16)
def _reedsolo_codec(parity: int):
    return _rs.RSCodec(parity)


def encode(data: bytes, parity: int) -> bytes:
    """Append ``parity`` Reed-Solomon bytes to ``data``."""
    if parity <= 0:
        return data
    if parity > 255:
        raise ValueError("parity must be <= 255")
    if HAS_REEDSOLO:
        return bytes(_reedsolo_codec(parity).encode(data))
    return _rs_encode(data, parity)


def decode(data: bytes, parity: int) -> bytes:
    """Correct ``data`` and strip parity. Raises ECCError if uncorrectable."""
    if parity <= 0:
        return data
    if len(data) <= parity:
        raise ECCError("codeword shorter than parity")
    if HAS_REEDSOLO:
        try:
            decoded, _, _ = _reedsolo_codec(parity).decode(data)
            return bytes(decoded)
        except Exception as exc:
            raise ECCError(f"too many errors to correct: {exc}") from exc
    return _rs_decode(data, parity)

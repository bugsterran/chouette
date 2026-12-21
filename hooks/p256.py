"""NIST P-256 (secp256r1) ECDSA signature verification with SHA-256, pure Python 3.9 stdlib.

Used by hooks/perm_approve.py to check a WebAuthn ES256 assertion (no external libraries, the hook runs offline).
Verify only: no signing, no key generation, so no secret ever passes through this module and timing does not matter.
⚠Every input is checked before use: public key on the curve and not infinity, r and s in [1, n-1], strict DER.
A check that is skipped here lets a forged decision through, so each one has a negative test (tests/test_p256.py).
"""
import hashlib

P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
A = P - 3
B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5


def on_curve(x, y):
    """True when (x, y) is a finite point of P-256 (affine coordinates in [0, p))."""
    if not (isinstance(x, int) and isinstance(y, int)) or not (0 <= x < P and 0 <= y < P):
        return False
    return (y * y - (x * x * x + A * x + B)) % P == 0


# Jacobian coordinates (X, Y, Z), affine = (X/Z^2, Y/Z^3); Z == 0 is the point at infinity.
_INF = (1, 1, 0)


def _dbl(p1):
    x, y, z = p1
    if z == 0 or y == 0:
        return _INF
    yy = y * y % P
    s = 4 * x * yy % P
    m = 3 * (x - z * z) * (x + z * z) % P      # a = -3
    x3 = (m * m - 2 * s) % P
    y3 = (m * (s - x3) - 8 * yy * yy) % P
    z3 = 2 * y * z % P
    return (x3, y3, z3)


def _add(p1, p2):
    x1, y1, z1 = p1
    x2, y2, z2 = p2
    if z1 == 0:
        return p2
    if z2 == 0:
        return p1
    z1z1, z2z2 = z1 * z1 % P, z2 * z2 % P
    u1, u2 = x1 * z2z2 % P, x2 * z1z1 % P
    s1, s2 = y1 * z2 * z2z2 % P, y2 * z1 * z1z1 % P
    if u1 == u2:
        return _dbl(p1) if s1 == s2 else _INF
    h, r = (u2 - u1) % P, (s2 - s1) % P
    hh = h * h % P
    hhh = h * hh % P
    v = u1 * hh % P
    x3 = (r * r - hhh - 2 * v) % P
    y3 = (r * (v - x3) - s1 * hhh) % P
    z3 = h * z1 * z2 % P
    return (x3, y3, z3)


def _affine_x(p1):
    x, _y, z = p1
    if z == 0:
        return None
    zi = pow(z, -1, P)
    return x * zi * zi % P


def _mul2(u1, g, u2, q):
    """u1*G + u2*Q in one pass (Shamir's trick)."""
    gq = _add(g, q)
    acc = _INF
    for i in range(max(u1.bit_length(), u2.bit_length()) - 1, -1, -1):
        acc = _dbl(acc)
        b1, b2 = (u1 >> i) & 1, (u2 >> i) & 1
        if b1 and b2:
            acc = _add(acc, gq)
        elif b1:
            acc = _add(acc, g)
        elif b2:
            acc = _add(acc, q)
    return acc


def der_sig(der):
    """(r, s) from a strict DER ECDSA-Sig-Value, else None.
    ⚠Strict: short-form lengths only, no trailing bytes, minimal positive INTEGERs (no needless 0x00, no sign bit)."""
    if not isinstance(der, (bytes, bytearray)) or len(der) < 8 or len(der) > 72:
        return None
    if der[0] != 0x30 or der[1] != len(der) - 2:
        return None
    out, i = [], 2
    for _ in range(2):
        if i + 2 > len(der) or der[i] != 0x02:
            return None
        ln = der[i + 1]
        if ln == 0 or ln > 33 or i + 2 + ln > len(der):
            return None
        v = der[i + 2:i + 2 + ln]
        if v[0] & 0x80:
            return None                          # negative
        if ln > 1 and v[0] == 0 and not (v[1] & 0x80):
            return None                          # non-minimal leading zero
        out.append(int.from_bytes(v, "big"))
        i += 2 + ln
    if i != len(der):
        return None
    return out[0], out[1]


def verify(x, y, msg, r, s):
    """True when (r, s) is a valid ECDSA P-256/SHA-256 signature of bytes `msg` under public key (x, y)."""
    if not isinstance(msg, (bytes, bytearray)) or not on_curve(x, y):
        return False
    if not (isinstance(r, int) and isinstance(s, int)) or not (1 <= r < N and 1 <= s < N):
        return False
    e = int.from_bytes(hashlib.sha256(bytes(msg)).digest(), "big")
    w = pow(s, -1, N)
    pt = _mul2(e * w % N, (GX, GY, 1), r * w % N, (x, y, 1))
    ax = _affine_x(pt)
    return ax is not None and ax % N == r

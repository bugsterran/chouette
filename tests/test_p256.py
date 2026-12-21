"""R2: hooks/p256.py ECDSA P-256 verify — RFC 6979 A.2.5 vectors, negative cases, strict DER, test-only signer round trip."""
import hashlib
import importlib.util
import os
import unittest

_P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "p256.py")
_spec = importlib.util.spec_from_file_location("p256_hook_test", _P)
E = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E)

# RFC 6979 A.2.5 (P-256, SHA-256).
D = 0xC9AFA9D845BA75166B5C215767B1D6934E50C3DB36E89B127B8A622B120F6721
UX = 0x60FED4BA255A9D31C961EB74C6356D68C049B8923B61FA6CE669622E60F29FB6
UY = 0x7903FE1008B8BC99A41AE9E95628BC64F2F1B20C2D7E9F5177A3C294D4462299
VEC = {
    b"sample": (0xA6E3C57DD01ABE90086538398355DD4C3B17AA873382B0F24D6129493D8AAD60,
                0xEFD48B2AACB6A8FD1140DD9CD45E81D69D2C877B56AAF991C34D0EA84EAF3716,
                0xF7CB1C942D657C41D436C7A1B6E29F65F3E900DBB9AFF4064DC4AB2F843ACDA8),
    b"test": (0xD16B6AE827F17175E040871A1C7EC3500192C4C92677336EC2537ACAEE0008E0,
              0xF1ABB023518351CD71D881567B1EA663ED3EFCF6C5132B354F28D3B0B7D38367,
              0x019F4113742A2B14BD25926B49C649155F267E60D3814B4C0CC84250E46F0083),
}


def _mul(k):
    pt = E._mul2(k, (E.GX, E.GY, 1), 0, (E.GX, E.GY, 1))
    x, y, z = pt
    zi = pow(z, -1, E.P)
    return x * zi * zi % E.P, y * zi * zi * zi % E.P


def sign(d, msg, k):
    """Test-only ECDSA signer (fixed k); the hook never signs."""
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    r = _mul(k)[0] % E.N
    s = pow(k, -1, E.N) * (e + r * d) % E.N
    return r, s


def der(r, s):
    def i(v):
        b = v.to_bytes((v.bit_length() + 8) // 8 or 1, "big")
        return b"\x02" + bytes([len(b)]) + b
    body = i(r) + i(s)
    return b"\x30" + bytes([len(body)]) + body


class P256(unittest.TestCase):
    def test_r2_public_key_matches_rfc(self):
        self.assertEqual(_mul(D), (UX, UY))
        self.assertTrue(E.on_curve(UX, UY))

    def test_r2_rfc6979_vectors_verify(self):
        for msg, (k, r, s) in VEC.items():
            self.assertTrue(E.verify(UX, UY, msg, r, s), msg)
            self.assertEqual(sign(D, msg, k), (r, s), msg)

    def test_r2_flipped_bits_fail(self):
        msg, (_k, r, s) = b"sample", VEC[b"sample"]
        self.assertFalse(E.verify(UX, UY, b"samplf", r, s))
        self.assertFalse(E.verify(UX, UY, msg, r ^ 1, s))
        self.assertFalse(E.verify(UX, UY, msg, r, s ^ (1 << 100)))
        self.assertFalse(E.verify(UX, UY, msg, s, r))
        # ⚠(r, n-s) is also valid (ECDSA malleability; WebAuthn does not require low-S) — harmless, the nonce is single-use.
        self.assertTrue(E.verify(UX, UY, msg, r, E.N - s))

    def test_r2_range_checks(self):
        msg, (_k, r, s) = b"sample", VEC[b"sample"]
        for rr, ss in ((0, s), (r, 0), (E.N, s), (r, E.N), (r + E.N, s), (-r, s), (r, s + E.N)):
            self.assertFalse(E.verify(UX, UY, msg, rr, ss), (rr, ss))
        self.assertFalse(E.verify(UX, UY, "sample", r, s))       # str, not bytes

    def test_r2_off_curve_and_infinity_keys_fail(self):
        msg, (_k, r, s) = b"sample", VEC[b"sample"]
        self.assertFalse(E.on_curve(UX, UY ^ 1))
        self.assertFalse(E.verify(UX, UY ^ 1, msg, r, s))
        self.assertFalse(E.verify(0, 0, msg, r, s))                # the usual infinity encoding is not on the curve
        self.assertFalse(E.verify(UX + E.P, UY, msg, r, s))        # coordinates must be reduced
        self.assertFalse(E.on_curve(UX, UY + E.P))

    def test_r2_strict_der(self):
        _k, r, s = VEC[b"sample"]
        good = der(r, s)
        self.assertEqual(E.der_sig(good), (r, s))
        bad = [
            good + b"\x00",                                         # trailing byte
            b"\x30" + bytes([good[1] + 1]) + good[2:],              # wrong outer length
            b"\x31" + good[1:],                                     # not a SEQUENCE
            b"\x30\x81" + bytes([good[1]]) + good[2:],              # long-form length
            der(r, s)[:-1],                                         # truncated
        ]
        bad.append(b"\x30\x07\x02\x02\x00\x05\x02\x01\x07")         # needless leading zero (5 as 00 05)
        bad.append(b"\x30\x06\x02\x01\x85\x02\x01\x07")             # negative INTEGER (top bit set, no 0x00 pad)
        bad.append(b"\x30\x06\x02\x00\x02\x02\x01\x01")             # zero-length INTEGER
        bad.append(b"\x30\x06\x03\x01\x01\x02\x01\x01")             # BIT STRING instead of INTEGER
        for b in bad:
            self.assertIsNone(E.der_sig(b), b.hex())
        self.assertIsNone(E.der_sig("30"))
        self.assertIsNone(E.der_sig(b""))

    def test_r2_der_minimal_zero_pad_kept(self):
        # A value with the top bit set needs exactly one 0x00; the parser must accept it.
        r = (1 << 255) | 5
        self.assertEqual(E.der_sig(der(r, 7)), (r, 7))

    def test_r2_round_trip_signer(self):
        d = 0x1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF % E.N
        qx, qy = _mul(d)
        for i, msg in enumerate((b"", b"chouette-approve/1\nx", bytes(range(256)))):
            r, s = sign(d, msg, 0xC0FFEE + 7919 * i)
            self.assertTrue(E.verify(qx, qy, msg, r, s))
            self.assertEqual(E.der_sig(der(r, s)), (r, s))
            self.assertFalse(E.verify(UX, UY, msg, r, s))


if __name__ == "__main__":
    unittest.main()

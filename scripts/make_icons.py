"""Rasterise the Sidereus mark (web/icon.svg, a photo-like waxing crescent) to web/icon-192.png and web/icon-512.png.

Stdlib only (zlib + struct) and deterministic: limb darkening, maria, texture and the soft terminator of icon.svg are
approximated procedurally with 4x4 supersampling (svg filters have no stdlib renderer), so re-running produces the
same bytes. Run after editing icon.svg:
    /usr/bin/python3 scripts/make_icons.py
⚠Keep the shapes below in step with web/icon.svg and the data: favicon in web/index.html.
"""
import math
import os
import struct
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
SS = 4  # samples per axis per pixel

TERM_RX = 7.0   # terminator half-ellipse rx in viewBox units (r 12): waxing crescent, about a fifth of the disc lit
NIGHT = (0x3a, 0x42, 0x53)
NIGHT_A = .35   # night side opacity: a faint disc (earthshine) so the crescent dominates but still reads as a moon
LIT_IN, LIT_OUT = (0xf6, 0xf1, 0xe4), (0xbd, 0xb4, 0xa0)   # radialGradient bmg-style limb darkening
MARE = (0x6f, 0x6a, 0x60)
# Near-side maria, same table as web/js/92e-moon.js MARIA: [x, y, rx, ry, rot deg, darkness] in disc units (y up).
MARIA = [[-0.58, 0.08, 0.30, 0.48, 15, .9], [-0.20, 0.46, 0.34, 0.25, -10, 1], [0.26, 0.38, 0.20, 0.19, 0, 1],
         [0.40, 0.08, 0.27, 0.20, 20, 1], [0.73, 0.30, 0.11, 0.09, 0, 1], [0.62, -0.12, 0.13, 0.18, -20, .85],
         [0.38, -0.28, 0.09, 0.09, 0, .8], [-0.18, -0.32, 0.20, 0.15, 10, .8], [-0.52, -0.36, 0.11, 0.10, 0, .85],
         [0.02, 0.76, 0.42, 0.06, 0, .7], [0.08, 0.16, 0.16, 0.12, 0, .7]]


def _smooth(e0, e1, v):
    t = min(1.0, max(0.0, (v - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def _mix(c0, c1, t):
    return tuple(a + (b - a) * t for a, b in zip(c0, c1))


def _noise(x, y):
    """Deterministic value noise in [0, 1] (stands in for the svg feTurbulence texture)."""
    def h(i, j):
        n = (i * 374761393 + j * 668265263) & 0xffffffff
        n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
        return (n & 0xffff) / 65535.0
    i, j = math.floor(x), math.floor(y)
    fx, fy = x - i, y - j
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    top = h(i, j) + (h(i + 1, j) - h(i, j)) * fx
    bot = h(i, j + 1) + (h(i + 1, j + 1) - h(i, j + 1)) * fx
    return top + (bot - top) * fy


def _sample(x, y):
    """(r, g, b, alpha) at viewBox point (x, y), or None outside the disc. Static waxing crescent: lit on the right."""
    d2 = (x - 16) ** 2 + (y - 16) ** 2
    if d2 > 12.0 ** 2:
        return None
    t = math.hypot(x - 14.56, y - 14.08) / 14.88   # gradient centre (.44, .42) and r .62 of the 24-unit disc box
    c = LIT_IN if t <= .72 else _mix(LIT_IN, LIT_OUT, min(1.0, (t - .72) / .28))
    u, v = (x - 16) / 12, (16 - y) / 12
    for k, (mx, my, rx, ry, rot, dark) in enumerate(MARIA):
        a0 = math.radians(rot)
        dx, dy = u - mx, v - my
        ex, ey = dx * math.cos(a0) + dy * math.sin(a0), -dx * math.sin(a0) + dy * math.cos(a0)
        ang = math.atan2(ey / ry, ex / rx)
        seed = k * 2.3
        w = 1 + .16 * math.sin(3 * ang + seed) + .09 * math.cos(5 * ang + seed * 1.7)
        rho = math.hypot(ex / rx, ey / ry) / w
        c = _mix(c, MARE, dark * .5 * (1 - _smooth(.72, 1.28, rho)))   # soft edge stands in for the .45 blur
    n = .6 * _noise(x * 1.1 * 4, y * 1.1 * 4) + .4 * _noise(x * 2.2 * 4, y * 2.2 * 4)
    c = tuple(ch * (1 - .16 * n) for ch in c)
    xt = 16 + TERM_RX * math.sqrt(max(0.0, 1 - ((y - 16) / 12) ** 2))   # terminator half-ellipse, bulging right
    lit = _smooth(xt - 1.1, xt + 1.1, x)   # soft terminator (mask blur .55)
    c = _mix(NIGHT, c, lit)
    return tuple(int(round(ch)) for ch in c) + (NIGHT_A + (1 - NIGHT_A) * lit,)


def render(size):
    """RGBA rows (bytes) for a size x size icon."""
    rows = []
    step = 32.0 / size / SS
    n = SS * SS
    for py in range(size):
        row = bytearray()
        for px in range(size):
            r = g = b = a = 0
            for sy in range(SS):
                y = (py * SS + sy + .5) * step
                for sx in range(SS):
                    c = _sample((px * SS + sx + .5) * step, y)
                    if c is not None:
                        r += c[0] * c[3]
                        g += c[1] * c[3]
                        b += c[2] * c[3]
                        a += c[3]
            if a:
                row += bytes((int(r / a + .5), int(g / a + .5), int(b / a + .5), int(a * 255 / n + .5)))
            else:
                row += b"\0\0\0\0"
        rows.append(bytes(row))
    return rows


def png(size, rows):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    raw = b"".join(b"\0" + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    for size in (192, 512):
        path = os.path.join(WEB, "icon-%d.png" % size)
        with open(path, "wb") as f:
            f.write(png(size, render(size)))
        print(path)


if __name__ == "__main__":
    main()

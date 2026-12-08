#!/usr/bin/env python3
"""Crop and magnify a region of a PNG, with no third-party dependencies.

Written because Assignment 007-A §6 asks for "magnified evidence of any
remaining artifacts" and an 8-pixel-wide artifact in a 256 x 240 screenshot is
not visible at native size. PIL is not installed in this environment, and
adding a dependency to look at eight pixels would be the wrong trade; zlib and
struct are in the standard library and a PNG is a short format.

Only what is needed is implemented: 8-bit RGB and RGBA, no interlacing, no
palette images, all five filter types. It refuses anything else rather than
guessing, because a silently mis-decoded screenshot would be worse than no
screenshot.

    python3 -I tools/magnify_png.py in.png out.png --x 0 --w 32 --scale 8
    python3 -I tools/magnify_png.py in.png out.png --x 0 --w 32 --grid 8
"""
import argparse
import pathlib
import struct
import sys
import zlib

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class PngError(Exception):
    pass


def read_chunks(data: bytes):
    if data[:8] != PNG_MAGIC:
        raise PngError("not a PNG: magic bytes do not match")
    pos = 8
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        yield kind, payload
        pos += 12 + length          # length + type + payload + CRC


def decode(path: pathlib.Path):
    """-> (width, height, rows) where each row is a list of (r, g, b)."""
    data = path.read_bytes()
    header, idat = None, bytearray()
    for kind, payload in read_chunks(data):
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", payload)
        elif kind == b"IDAT":
            idat += payload
        elif kind == b"IEND":
            break
    if header is None:
        raise PngError("no IHDR chunk")

    width, height, depth, colour, compression, filt, interlace = header
    if depth != 8:
        raise PngError(f"bit depth {depth} is not supported, only 8")
    if colour not in (2, 6):
        raise PngError(f"colour type {colour} is not supported, only 2 (RGB) "
                       f"and 6 (RGBA)")
    if interlace != 0:
        raise PngError("interlaced PNG is not supported")

    channels = 3 if colour == 2 else 4
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    if len(raw) != (stride + 1) * height:
        raise PngError(f"decompressed {len(raw)} bytes, expected "
                       f"{(stride + 1) * height}")

    rows, previous = [], bytearray(stride)
    pos = 0
    for _ in range(height):
        filter_type = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        unfilter(filter_type, line, previous, channels)
        rows.append([tuple(line[x * channels:x * channels + 3])
                     for x in range(width)])
        previous = line
    return width, height, rows


def unfilter(kind, line, previous, bpp):
    """The five PNG filter types, from the specification."""
    if kind == 0:
        return
    for i in range(len(line)):
        a = line[i - bpp] if i >= bpp else 0          # left
        b = previous[i]                                # up
        c = previous[i - bpp] if i >= bpp else 0       # up-left
        if kind == 1:
            line[i] = (line[i] + a) & 0xFF
        elif kind == 2:
            line[i] = (line[i] + b) & 0xFF
        elif kind == 3:
            line[i] = (line[i] + ((a + b) >> 1)) & 0xFF
        elif kind == 4:
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
            line[i] = (line[i] + pred) & 0xFF
        else:
            raise PngError(f"unknown filter type {kind}")


def encode(path: pathlib.Path, rows):
    height = len(rows)
    width = len(rows[0])
    raw = bytearray()
    for row in rows:
        raw.append(0)                      # filter type 0: none
        for r, g, b in row:
            raw += bytes((r, g, b))

    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))

    out = bytearray(PNG_MAGIC)
    out += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    out += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    out += chunk(b"IEND", b"")
    path.write_bytes(bytes(out))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("dest")
    ap.add_argument("--x", type=int, default=0)
    ap.add_argument("--y", type=int, default=0)
    ap.add_argument("--w", type=int, default=32)
    ap.add_argument("--h", type=int, default=0, help="0 = to the bottom")
    ap.add_argument("--scale", type=int, default=8)
    ap.add_argument("--grid", type=int, default=0,
                    help="draw a 1px rule every N source pixels, so the "
                         "artifact can be measured off the image")
    a = ap.parse_args()

    try:
        width, height, rows = decode(pathlib.Path(a.source))
    except PngError as exc:
        print(f"error: {a.source}: {exc}", file=sys.stderr)
        return 1

    h = a.h or (height - a.y)
    if a.x + a.w > width or a.y + h > height:
        print(f"error: crop {a.w}x{h} at ({a.x},{a.y}) is outside the "
              f"{width}x{height} image", file=sys.stderr)
        return 1

    out = []
    for sy in range(a.y, a.y + h):
        line = []
        for sx in range(a.x, a.x + a.w):
            px = rows[sy][sx]
            on_rule = a.grid and ((sx - a.x) % a.grid == 0)
            for k in range(a.scale):
                # A one-pixel rule on the left edge of every grid cell, drawn
                # in a colour chosen to contrast with whatever is underneath.
                if on_rule and k == 0:
                    line.append((255, 0, 255) if sum(px) < 384 else (0, 255, 0))
                else:
                    line.append(px)
        for _ in range(a.scale):
            out.append(list(line))

    encode(pathlib.Path(a.dest), out)
    print(f"{a.dest}: {a.w}x{h} at ({a.x},{a.y}) magnified {a.scale}x "
          f"-> {len(out[0])}x{len(out)}"
          + (f", rule every {a.grid} source px" if a.grid else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())

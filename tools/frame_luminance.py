#!/usr/bin/env python3
"""Mean screen brightness of captured frames, as a number.

    python3 -I tools/frame_luminance.py --from 14 --to 32

WHY A NUMBER AND NOT AN EYE. Looking at a captured fade frame, I read it as
full brightness; its mean was 27.5 against the unfaded 61.5. A palette fade
subtracts $10 from each entry, which moves the NES palette by a large
perceptual step, and a screenshot of one step still looks like "the village".
So the ramp is reported as measured luminance per frame, which is also what
makes an uneven ramp visible.

PURE PYTHON, no image library: the harness container has none and adding a
dependency to read evidence would be a poor trade. PNG filter types 0-4 are
all implemented; ca65-built screenshots are palette or truecolour.
"""
import argparse
import pathlib
import struct
import sys
import zlib

REPO = pathlib.Path(__file__).resolve().parent.parent
FPS = 60.0988
PREFIX = {2: "capture-transition-cap"}


def mean_rgb(path):
    """Mean of all R, G and B samples in a PNG. 0 = black, 255 = white."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"{path} is not a PNG")
    i, w, h, idat, pal, ct = 8, 0, 0, b"", None, 0
    while i < len(data):
        ln = struct.unpack(">I", data[i:i + 4])[0]
        typ, body = data[i + 4:i + 8], data[i + 8:i + 8 + ln]
        if typ == b"IHDR":
            w, h = struct.unpack(">II", body[:8])
            bitd, ct = body[8], body[9]
            if bitd != 8:
                raise SystemExit(f"{path}: {bitd}-bit is not handled")
        elif typ == b"PLTE":
            pal = body
        elif typ == b"IDAT":
            idat += body
        i += 12 + ln
    raw = zlib.decompress(idat)
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ct]
    stride, pos = w * bpp, 0
    prev, tot, n = bytearray(stride), 0, 0
    for _y in range(h):
        f = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        pos += stride
        for x in range(stride):            # un-filter, per PNG spec
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        for x in range(0, stride, bpp):
            if ct == 3:
                r, g, bl = pal[line[x] * 3:line[x] * 3 + 3]
            else:
                r, g, bl = line[x], line[x + 1], line[x + 2]
            tot += r + g + bl
            n += 3
        prev = line
    return tot / n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(REPO / "build" / "capture"
                                        / "authentic"))
    # Retained as a no-op selector: there is one presentation now, and the
    # key 2 is kept because the capture directory and the superseded
    # candidates''' measurements in the review document both use it.
    ap.add_argument("--style", type=int, action="append", default=None)
    ap.add_argument("--from", dest="lo", type=int, default=1)
    ap.add_argument("--to", dest="hi", type=int, default=72)
    args = ap.parse_args()
    src = pathlib.Path(args.src)
    styles = args.style or [0, 1]

    print(f"MEAN SCREEN BRIGHTNESS per frame, frames {args.lo}-{args.hi}")
    print("0.00 = every sampled channel black. "
          "An unfaded village frame is about 61.5.\n")
    head = "frame   ms  " + "  ".join(f"style {s:>1}" for s in styles)
    print(head)
    for f in range(args.lo, args.hi + 1):
        cells = []
        for s in styles:
            p = src / f"{PREFIX[s]}-f{f:03d}.png"
            cells.append(f"{mean_rgb(p):7.2f}" if p.exists() else "      -")
        print(f"{f:5d} {1000.0 * f / FPS:6.1f}  " + "  ".join(cells))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

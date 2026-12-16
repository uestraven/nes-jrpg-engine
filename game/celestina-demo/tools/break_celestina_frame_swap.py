#!/usr/bin/env python3
"""NEGATIVE CONTROL: swap Celestina's left-facing and right-facing artwork.

negative control applied to the game resource root: left and right artwork swapped

THIS IS THE SHARPEST CONTROL IN CH001-D, and it is sharp because of what it
does NOT break. Every frame is still 16x16, every index is still 0-3, the
frame table is still 4 * index, all twelve frames are still distinct, the
quadrant geometry is unchanged, the palette is unchanged, and the engine
still selects `facing * 3 + pose` correctly -- so every tile-index oracle,
every geometry oracle and every movement oracle passes completely. The
character simply faces the wrong way, which is what the Executive would see
in three seconds of play.

Only an oracle that compares the compiled artwork against the APPROVED
BYTES can see it. That is the whole reason CH001-D section 10 asks for
"byte-for-byte correspondence between compiled player CHR and the approved
768-byte artwork" rather than for a structural check.

    python3 -I break_celestina_frame_swap.py <resource-root>
"""
import pathlib
import sys

A, B = "left", "right"
POSES = ("stand", "step_a", "step_b")


def parse(text):
    """-> (preamble, {name: [16 rows]}, order)."""
    frames, order, name, preamble = {}, [], None, []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("frame "):
            name = s[6:].strip()
            frames[name] = []
            order.append(name)
            continue
        if name is None:
            preamble.append(line)
            continue
        if s and not s.startswith("#"):
            frames[name].append(s)
    return preamble, frames, order


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = pathlib.Path(sys.argv[1]) / "sprites" / "celestina.sprites"
    preamble, frames, order = parse(path.read_text())

    for pose in POSES:
        for side in (A, B):
            key = f"{side}_{pose}"
            if len(frames.get(key, [])) != 16:
                print(f"FATAL: {key} is not 16 rows; the control's anchor is "
                      f"stale", file=sys.stderr)
                return 1
    if frames[f"{A}_stand"] == frames[f"{B}_stand"]:
        print("FATAL: the two side profiles are already identical, so the "
              "swap would change nothing", file=sys.stderr)
        return 1

    for pose in POSES:
        ka, kb = f"{A}_{pose}", f"{B}_{pose}"
        frames[ka], frames[kb] = frames[kb], frames[ka]

    out = ["\n".join(preamble).rstrip(), ""]
    for name in order:
        out.append(f"frame {name}")
        out.extend(frames[name])
        out.append("")
    path.write_text("\n".join(out) + "\n")
    print("negative control applied to the game resource root: left and "
          "right artwork swapped, all three poses")
    return 0


if __name__ == "__main__":
    sys.exit(main())

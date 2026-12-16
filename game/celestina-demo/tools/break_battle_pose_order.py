#!/usr/bin/env python3
"""NEGATIVE CONTROL: exchange Celestina's attack and defend poses.

negative control applied to the game resource root: attack and defend exchanged

CH002-C section 10 asks for a control establishing that INCORRECT POSE
ORDERING would be detected. This is that control, and what makes it worth
having is how little it breaks: the sheet still carries ten poses with the
ten contract names in the contract order, every pose is still 16x24, every
index is still 0-3, the tile bases are still 6 * index, all ten are still
distinct, and the palette is untouched. So every structural check passes --
only a comparison against the APPROVED BYTES sees it, and in play the
character would guard when she should swing.

    python3 -I break_battle_pose_order.py <resource-root>
"""
import pathlib
import sys

A, B = "attack", "defend"


def parse(text):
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
    path = pathlib.Path(sys.argv[1]) / "battle" / "celestina.battlesprites"
    preamble, frames, order = parse(path.read_text())
    for k in (A, B):
        if len(frames.get(k, [])) != 24:
            print(f"FATAL: {k} is not 24 rows; the control's anchor is stale",
                  file=sys.stderr)
            return 1
    if frames[A] == frames[B]:
        print("FATAL: the two poses are already identical", file=sys.stderr)
        return 1
    frames[A], frames[B] = frames[B], frames[A]
    out = ["\n".join(preamble).rstrip(), ""]
    for name in order:
        out.append(f"frame {name}")
        out.extend(frames[name])
        out.append("")
    path.write_text("\n".join(out) + "\n")
    print("negative control applied to the game resource root: attack and "
          "defend exchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())

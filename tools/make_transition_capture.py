#!/usr/bin/env python3
"""Assemble the per-frame PNG sequences into real-time clips.

    python3 -I tools/make_transition_capture.py

MESEN HAS NO VIDEO RECORDING API. The API probe's full listing of `emu`
carries no recorder, and the sandbox has no `io` or `os`, so a Lua script
cannot write a container itself. What it CAN do is `emu.takeScreenshot` once
per frame, which is a lossless record of exactly what the PPU presented.

So the animation is assembled here, at the NTSC frame rate, from frames the
reference emulator produced in AUTHENTIC mode -- the transition happened
because the player walked onto a trigger, with no memory write and no
injected state. The clip is therefore real-time evidence and not a
re-creation: this tool does no interpolation, no resampling and no frame
dropping. One PNG in, one frame out.

Output: build/capture/candidate-a.mp4, candidate-b.mp4, and a side-by-side.
"""
import argparse
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
FPS = "60.0988"          # NTSC NES, docs/architecture/FRAME_TIMING.md
STYLES = {0: ("capture-abrupt", "candidate-a-abrupt"),
          1: ("capture-fade", "candidate-b-fade")}


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write(p.stderr[-2000:])
        raise SystemExit(f"ffmpeg failed: {' '.join(cmd[:4])} ...")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(REPO / "build" / "capture"
                                        / "authentic"))
    ap.add_argument("--out", default=str(REPO / "build" / "capture"))
    args = ap.parse_args()
    src, out = pathlib.Path(args.src), pathlib.Path(args.out)
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg is not on PATH; the PNG sequences are in "
                         f"{src} and can be assembled anywhere")

    made = []
    for style, (prefix, name) in STYLES.items():
        frames = sorted(src.glob(f"{prefix}-cap-style{style}-f*.png"))
        if not frames:
            raise SystemExit(f"no frames for style {style} in {src}; run "
                             f"qualify.py --only {prefix} first")
        nums = [int(re.search(r"-f(\d+)\.png$", f.name).group(1))
                for f in frames]
        if nums != list(range(1, len(nums) + 1)):
            raise SystemExit(f"style {style}: the frame numbers are not a "
                             f"complete run 1..{len(nums)} -- a gap would "
                             f"make the clip faster than real time")
        # A GAP WOULD LIE ABOUT THE TIMING, which is the whole point of the
        # clip, so the sequence is required to be complete rather than
        # ffmpeg's glob being left to skip quietly.
        mp4 = out / f"{name}.mp4"
        gif = out / f"{name}.gif"
        pat = str(src / f"{prefix}-cap-style{style}-f%03d.png")
        run(["ffmpeg", "-y", "-framerate", FPS, "-start_number", "1",
             "-i", pat, "-vf", "scale=512:480:flags=neighbor",
             "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "16",
             str(mp4)])
        run(["ffmpeg", "-y", "-framerate", FPS, "-i", pat,
             "-vf", "scale=256:240:flags=neighbor,split[a][b];"
                    "[a]palettegen=max_colors=64[p];[b][p]paletteuse",
             str(gif)])
        made.append((name, len(frames), mp4, gif))
        print(f"  {name:<22}{len(frames):>3} frames, "
              f"{1000.0 * len(frames) / float(FPS):6.1f} ms  -> {mp4.name}, "
              f"{gif.name}")

    # Side by side, A left and B right, so the owner sees the difference
    # rather than having to remember the first clip while watching the second.
    a, b = made[0][2], made[1][2]
    pair = out / "candidates-side-by-side.mp4"
    run(["ffmpeg", "-y", "-i", str(a), "-i", str(b), "-filter_complex",
         "[0:v]pad=iw+8:ih:0:0:black[l];[l][1:v]hstack=inputs=2",
         "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "16", str(pair)])
    print(f"  {'side by side':<22}     A left, B right      -> {pair.name}")
    print("\nReal time, assembled from authentic-mode frames at "
          f"{FPS} fps. No interpolation, no dropped frames.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

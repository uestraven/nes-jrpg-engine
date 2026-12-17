#!/usr/bin/env python3
"""024-E-R2 §D -- the weak pose, measured as TWO separate questions.

    python3 -I tools/measure_weak_pose.py [--rom NAME] [--slot N]

§D requires the runtime defect and the artistic readability be investigated
SEPARATELY, because they have different owners and different remedies. The
tool answers them in that order and never conflates them:

  1. **DOES THE RUNTIME SELECT IT?** `bt_pose_rest` must produce BT_POSE_WEAK
     when current HP is at or below `floor(maximum / 4)`, KO must still take
     precedence, and the composited metasprite must use the pose's own six
     tiles. Driven by an AUTHENTIC route where one is reachable and by an
     injected HP otherwise -- each labelled, because 024-D is explicit that a
     diagnostic write does not establish a gameplay-reachability criterion.

  2. **DOES IT READ AS DIFFERENT?** The six native tiles of WEAK are compared
     pixel for pixel against both idles at NATIVE RESOLUTION, and the tool
     prints all three frames as text so a reader can see what the player sees.
     Differing pixels, differing silhouette pixels and the per-row profile are
     reported. **A pose whose artwork renders correctly and is still
     indistinguishable is an ARTWORK finding, not a runtime defect**, and §D
     returns it to the artwork workstream rather than changing the engine.

**THE PATTERNS ARE READ THROUGH THE LIVE MAPPER**, which is the point: the
battle scene maps its own CHR units, so this sees the bank the scene selected
rather than a file offset computed from an assumption.
"""
import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                       / "tests"))
import support                                                # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent
GEN = REPO / "build" / "generated" / "world_battle_data.inc"

POSE = {"IDLE_A": 0, "IDLE_B": 1, "WALK": 2, "ATTACK": 3, "CAST": 4,
        "DEFEND": 5, "HURT": 6, "WEAK": 7, "KO": 8, "VICTORY": 9}
#: The sprite pattern table the battle scene selects. PPUCTRL bit 3.
SPR_BASE = 0x1000
SHADE = " .:#"


def pose_tables():
    """-> (bt_pose_tile, bt_char_offset) from the generated include."""
    t = GEN.read_text()
    out = {}
    for label in ("bt_pose_tile", "bt_char_offset"):
        m = re.search(rf"^{label}:$", t, re.M)
        assert m, f"{GEN} has no {label}"
        vals = []
        for line in t[m.end():].splitlines()[1:]:
            s = line.strip()
            if not s or s.startswith(";"):
                continue
            if not s.startswith(".byte"):
                break
            vals += [int(v.strip(), 0) for v in s[5:].split(";")[0].split(",")]
        out[label] = vals
    return out["bt_pose_tile"], out["bt_char_offset"]


def frame_pixels(s, base):
    """The 16x24 frame starting at native tile `base` -> 24 rows of 16 values.

    The quadrant order is `ms_draw_16x16_at`'s: bit 0 is right, bit 1 is
    bottom, then cells 4 and 5 are the bottom 16x8 at y + 16.
    """
    def tile(idx):
        rows = []
        for y in range(8):
            lo = s.nes.ppu.vram_read(SPR_BASE + idx * 16 + y)
            hi = s.nes.ppu.vram_read(SPR_BASE + idx * 16 + 8 + y)
            rows.append([((lo >> (7 - x)) & 1) | (((hi >> (7 - x)) & 1) << 1)
                         for x in range(8)])
        return rows

    tl, tr, bl, br = (tile(base + i) for i in range(4))
    fl, fr = tile(base + 4), tile(base + 5)
    out = []
    for y in range(8):
        out.append(tl[y] + tr[y])
    for y in range(8):
        out.append(bl[y] + br[y])
    for y in range(8):
        out.append(fl[y] + fr[y])
    return out


def show(frames, names):
    """Print the frames side by side at native resolution."""
    print("    " + "   ".join(f"{n:<16s}" for n in names))
    for y in range(24):
        line = []
        for f in frames:
            line.append("".join(SHADE[v] for v in f[y]))
        print(f"{y:2d}  " + " | ".join(line))


def compare(a, b, label_a, label_b):
    diff = sum(1 for y in range(24) for x in range(16) if a[y][x] != b[y][x])
    sil = sum(1 for y in range(24) for x in range(16)
              if (a[y][x] != 0) != (b[y][x] != 0))
    rows = [y for y in range(24)
            if any(a[y][x] != b[y][x] for x in range(16))]
    ink_a = sum(1 for y in range(24) for x in range(16) if a[y][x])
    ink_b = sum(1 for y in range(24) for x in range(16) if b[y][x])
    print(f"{label_a} vs {label_b}: {diff} of 384 pixels differ, "
          f"{sil} silhouette pixels differ, {len(rows)} of 24 rows affected "
          f"{rows}; ink {ink_a} -> {ink_b}")
    return diff, sil, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=None)
    ap.add_argument("--slot", type=int, default=0)
    a = ap.parse_args()

    cls = support.BattleSession
    if a.rom:
        b = REPO / "build"
        roms = (b / f"{a.rom}.nes", b / f"{a.rom}.map", b / f"{a.rom}.dbg")
        if any(not p.exists() for p in roms):
            print("missing:", [str(p) for p in roms if not p.exists()])
            return 1

        class _Named(support.BattleSession):
            ARTIFACTS = staticmethod(lambda: roms)
            REQUIRE = staticmethod(lambda: None)
        cls = _Named

    pose_tile, char_offset = pose_tables()
    s = cls()
    s.enter_battle()
    slot = a.slot
    base = char_offset[slot]

    # =================================================================== (1)
    print("=" * 70)
    print("QUESTION 1 -- DOES THE RUNTIME SELECT THE WEAK POSE?  (runtime)")
    print("=" * 70)
    hpmax = (s.u8("pty_hpmax_lo", slot) | (s.u8("pty_hpmax_hi", slot) << 8))
    threshold = hpmax // 4
    print(f"slot {slot}: maximum HP {hpmax}, threshold floor(max/4) = "
          f"{threshold}")

    verdicts = []
    for hp, want in ((threshold + 1, "IDLE"), (threshold, "WEAK"),
                     (max(threshold - 1, 1), "WEAK"), (0, "WEAK")):
        # INSTRUMENTED: the HP is written. An authentic route to a weak
        # character exists and is measured by
        # `tools/measure_combat_progression.py`; what is under test here is
        # the THRESHOLD, which needs its exact boundary values.
        s.nes.cpu_write(s.addr("cb_hp_lo") + slot, hp & 0xFF)
        s.nes.cpu_write(s.addr("cb_hp_hi") + slot, hp >> 8)
        s.nes.run_frames(40)
        got = s.u8("bt_pose", slot)
        name = next((k for k, v in POSE.items() if v == got), str(got))
        ok = (name == "WEAK") if want == "WEAK" else name.startswith("IDLE")
        verdicts.append(ok)
        print(f"  HP {hp:5d} -> pose {name:<8s} expected {want:<5s} "
              f"{'OK' if ok else 'WRONG'}")

    # KO precedence, with HP already at the weak threshold.
    flags = s.u8("cb_flags", slot)
    s.nes.cpu_write(s.addr("cb_flags") + slot, flags & ~0x04)   # clear ALIVE
    s.nes.run_frames(40)
    got = s.u8("bt_pose", slot)
    ko_ok = got == POSE["KO"]
    verdicts.append(ko_ok)
    print(f"  ALIVE clear at the weak threshold -> pose "
          f"{next((k for k, v in POSE.items() if v == got), got)} "
          f"{'OK' if ko_ok else 'WRONG'}  (KO must take precedence)")
    s.nes.cpu_write(s.addr("cb_flags") + slot, flags)
    s.nes.cpu_write(s.addr("cb_hp_lo") + slot, threshold)
    s.nes.cpu_write(s.addr("cb_hp_hi") + slot, 0)
    s.nes.run_frames(40)

    # The COMPOSITED metasprite must use the pose's own six tiles.
    want_tile = pose_tile[base + POSE["WEAK"]]
    tiles = sorted({sp["tile"] for sp in s.live_sprites()})
    composed = want_tile in tiles
    verdicts.append(composed)
    print(f"  composited first tile {want_tile} present in OAM: "
          f"{'OK' if composed else 'WRONG'}  (OAM holds {tiles})")
    print()
    print(f"RUNTIME VERDICT: {'PASS' if all(verdicts) else 'FAIL'} "
          f"({sum(verdicts)} of {len(verdicts)} checks)")

    # =================================================================== (2)
    print()
    print("=" * 70)
    print("QUESTION 2 -- DOES IT READ AS DIFFERENT?  (artwork)")
    print("=" * 70)
    frames = {n: frame_pixels(s, pose_tile[base + POSE[n]])
              for n in ("IDLE_A", "IDLE_B", "WEAK", "KO", "HURT")}
    show([frames["IDLE_A"], frames["IDLE_B"], frames["WEAK"]],
         ["IDLE_A", "IDLE_B", "WEAK"])
    print()
    da, sa, _ = compare(frames["IDLE_A"], frames["WEAK"], "IDLE_A", "WEAK")
    db, sb, _ = compare(frames["IDLE_B"], frames["WEAK"], "IDLE_B", "WEAK")
    print()
    # The two idles differ from each other by the approved breathing change,
    # which is the natural yardstick: a pose that differs from an idle by less
    # than the idles differ from each other cannot read as a distinct state.
    di, si, _ = compare(frames["IDLE_A"], frames["IDLE_B"],
                        "IDLE_A", "IDLE_B")
    dk, sk, _ = compare(frames["IDLE_A"], frames["KO"], "IDLE_A", "KO")
    dh, sh, _ = compare(frames["IDLE_A"], frames["HURT"], "IDLE_A", "HURT")
    print()
    print("THE YARDSTICK: the two idles are the approved BREATHING change, so "
          "a pose that differs from an idle by no more than that cannot read "
          "as a distinct state at 16x24.")
    print(f"  WEAK vs the nearer idle: {min(da, db)} pixels, "
          f"{min(sa, sb)} silhouette")
    print(f"  the breathing change:    {di} pixels, {si} silhouette")
    print(f"  KO vs an idle:           {dk} pixels, {sk} silhouette")
    print(f"  HURT vs an idle:         {dh} pixels, {sh} silhouette")
    # **IS IT A DISTINCT POSE, OR THE SAME POSE MOVED?** The weak frame looked
    # like the idle translated downward, which is the WEAKEST kind of
    # difference at 16x24: the party stands still, so a vertical shift has
    # nothing to be read against and simply looks like the sprite sitting
    # lower. The test is direct -- shift each idle down and compare again.
    print()
    print("IS IT A DISTINCT POSE, OR THE SAME POSE TRANSLATED?")
    best = None
    for name in ("IDLE_A", "IDLE_B"):
        for dy in range(0, 5):
            shifted = ([[0] * 16 for _ in range(dy)]
                       + frames[name][:24 - dy])
            d = sum(1 for y in range(24) for x in range(16)
                    if shifted[y][x] != frames["WEAK"][y][x])
            sil = sum(1 for y in range(24) for x in range(16)
                      if (shifted[y][x] != 0) != (frames["WEAK"][y][x] != 0))
            print(f"  {name} shifted down {dy}: {d:3d} pixels, "
                  f"{sil:3d} silhouette pixels differ from WEAK")
            if best is None or d < best[0]:
                best = (d, sil, name, dy)
    d, sil, name, dy = best
    if dy > 0 and d < min(da, db):
        print(f"  **THE CLOSEST MATCH IS {name} SHIFTED DOWN {dy} ROWS** "
              f"({d} pixels against {min(da, db)} unshifted), so most of the "
              f"measured difference is a TRANSLATION rather than a changed "
              f"posture. A translated sprite in a party that stands still has "
              f"nothing to be read against: it looks like the character "
              f"sitting lower, not like a character in trouble.")
    print()
    if min(da, db) <= di:
        print("ARTWORK FINDING: WEAK differs from an idle by no more than the "
              "two idles differ from each other. The runtime selects it "
              "correctly; what a player cannot do is SEE it. §D returns this "
              "to the artwork workstream -- 16x24, six tiles, the approved "
              "palette, pose index 7, costume consistency, and Executive "
              "artistic approval.")
    else:
        print("ARTWORK: WEAK differs from the nearer idle by more than the "
              "breathing change. Whether that is ENOUGH is an Executive "
              "artistic judgement, not a measurement.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

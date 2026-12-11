"""Negative control: the far call does not restore the outgoing bank.

ASSIGNMENT 017 §8, first control. `far_call` pushes the resident window-A bank
and restores it after the callee returns. This removes the restore, so
PROBE_BANK stays resident after the call -- which is the difference §5 draws
between **intentional temporary residency** and **mapper drift**.

WHAT MUST FAIL:
  * `tools/measure_farcall.py`, on "R6 after every far call returned": it
    would report bank 2 where the tileset bank 0 is required;
  * the ROM's own `probe_r6_bad` counter, which `probe_tick` and
    `probe_stress` both increment -- so the failure is visible to the ROM and
    not only to the host;
  * `EmulatedBankedExecution.test_the_outgoing_bank_is_restored`;
  * and then the WORLD ITSELF, which is the point: with bank 2 resident in
    window A the tileset is gone, so `column_metatile`, `row_metatile`,
    `world_palette_at` and `player_terrain_at` all read bank 2's bytes.
    Terrain collision, streaming and attribute palettes all break at once.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:
  * every test of the PRODUCTION ROM. The production build contains no probe
    hook, so no far call is ever made there and removing the restore changes
    nothing it does. A control that broke the production ROM would be
    breaking something other than the convention.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/farcall.s")
t = p.read_text()
a = """        sta far_retv
        pla
        jsr mmc3_set_prg_a
        lda far_retv            ; Z and N now reflect the return value
        rts"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        sta far_retv
        pla
        ; DELIBERATELY REMOVED: the restore. The outgoing bank is pulled off
        ; the stack to keep the stack balanced -- an unbalanced stack would
        ; crash rather than demonstrate drift -- and then discarded.
        lda far_retv            ; Z and N now reflect the return value
        rts"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: far_call no longer restores the outgoing "
      "bank")

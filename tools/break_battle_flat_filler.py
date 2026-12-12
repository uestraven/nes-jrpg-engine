"""Negative control: 020-C's flat filler instead of 020-D's compositing.

THE CONTROL FOR THE ARTISTIC DEFECT THE EXECUTIVE CONFIRMED. `bt_composite`
takes the battlefield's own pixel wherever the enemy's mask is clear. This
restores the approach it replaced: every clear pixel becomes one flat colour,
chosen to match the ground.

WHY IT LOOKS LIKE IT WORKS. On flat ground the rectangle really is invisible,
which is why 020-C's qualification passed and why the defect had to be found
by eye. What a matched colour cannot do is preserve TEXTURE: every blade of
grass, every floor crack, every scenery edge and the horizon rim inside the
enemy's bounding box is erased. 020-D §3 states the rule plainly -- "do not
simulate transparency merely by replacing surrounding textures with a uniform
color".

WHAT MUST FAIL:

  * `test_the_terrain_survives_under_every_transparent_pixel` -- the
    RENDERED-PIXEL check. Measured on the shipped build, 15,770 transparent
    pixels are examined and 2,315 of them sit over terrain that differs from
    its own first pixel; every one of those 2,315 is wrong here.
  * `test_the_composite_preserves_the_tile_behind_the_mask` -- the same claim
    against the built CHR image.

WHAT MUST STILL PASS, AND THIS IS THE WHOLE POINT:

  * `test_no_formation_writes_a_tile_outside_its_enemies` and
    `test_every_formation_composites_its_authored_tiles` -- every tile INDEX
    is still correct and in the right place. A nametable oracle cannot see
    this defect at all, which is exactly why 020-D §5 requires rendered-pixel
    evidence.
  * `EmulatedBattleCommandCursor`, `EmulatedBattleInterface` -- untouched.
  * the CHR capacity checks: a flat composite is no larger than a real one.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("tools/gen_world_assets.py")
t = p.read_text()

a = """    return [[env_rows[y][x] if enemy_rows[y][x] == BT_TRANSPARENT
             else enemy_rows[y][x]
             for x in range(8)]
            for y in range(8)]"""
assert a in t, "the compositing expression was not found"
b = """    # DEFECT RESTORED: 020-C's flat filler. A clear pixel becomes one colour
    # chosen to match the ground instead of the ground's own pixel, so every
    # texture inside the enemy's bounding box is erased.
    _ = env_rows
    return [[1 if enemy_rows[y][x] == BT_TRANSPARENT else enemy_rows[y][x]
             for x in range(8)]
            for y in range(8)]"""
t = t.replace(a, b, 1)
p.write_text(t)
print("negative control applied: enemy masks are filled with a flat colour "
      "instead of the battlefield behind them")

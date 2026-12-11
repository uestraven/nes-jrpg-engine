"""Negative control: the character-id value check is removed.

ASSIGNMENT 019 §6's third control, against the one field whose VALUE
`party_put` validates.

`PF_ID` is validated because the engine DEREFERENCES it -- `chardef_name`,
`chardef_sprite` -- so an id past `PTY_CHAR_COUNT` reads past the ROM tables.
That is the hazard CLAUDE.md records for `ent_def`: "Anything that resolves
an authored record from `ent_def` must gate on `ent_state == 0` and bound the
index against `map_npc_count` -- both, and for different reasons."

WHAT MUST FAIL:
`EmulatedPartyNumericBounds.test_a_character_id_the_rom_does_not_define_is_refused`.
An id of 200 is accepted into a four-character roster, and any later reader
resolving a name or a sprite from it indexes 196 bytes past the table.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:

  * `test_a_defined_character_id_and_pty_empty_are_accepted`. Every id the
    ROM defines, and the empty marker, were writable before and after -- so
    this is not a control that simply made PF_ID unwritable.
  * `test_a_value_that_does_not_fit_an_eight_bit_field_is_refused`. The WIDTH
    check is a separate decision in the same routine and is untouched.
  * `EmulatedPartyBounds` entirely: the index bounds are elsewhere.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/party.s")
t = p.read_text()
a = """        cpx #PF_ID
        bne width
        ; PF_ID: PTY_EMPTY, or a character the ROM actually defines.
        lda tmp5
        bne bad                     ; an id is one byte
        lda tmp4
        cmp #PTY_EMPTY
        beq width
        cmp #PTY_CHAR_COUNT
        bcs bad
width:"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: PF_ID's value check. An id the ROM has no
        ; definition for is now accepted, and resolving a name or a sprite
        ; from it reads past the character tables.
width:"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: party_put no longer validates a character "
      "id")

"""NC19 control A -- a PROHIBITED NESTED far call, in the integrated build.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** 022-B §4 forbids nesting and no nested far call has ever executed
in this project; the design argument is that the outgoing bank lives on the
STACK, so a variable would be overwritten by an inner call and the outer call
would restore the wrong bank.

This makes bank-5 code issue a far call of its own, so the scheduler's own
invocation nests inside the scene's. It is applied to a throwaway worktree and
the resulting ROM is discarded.

Runs with the throwaway worktree as its working directory. **022-E.2 moved
the integration into production source**, so it no longer needs a patch
applied ahead of it -- `src/world/combat_sched.s`, `combat_adapt.s` and
the four production edits are committed.
"""
import pathlib

p = pathlib.Path('src/world/combat_sched.s')
t = p.read_text()
a = """frame:  jmp cb_schedule"""
assert t.count(a) == 1, f"cb_entry frame arm not found exactly once ({t.count(a)})"
t = t.replace(a, """frame:  ; CONTROL: a far call FROM INSIDE banked execution -- nesting
        ; Bank 5 far-calls back into BANK 5 -- the bank it is already
        ; executing from. That is the cheapest nesting to construct and it
        ; violates the same invariant: a far call is in flight when another
        ; begins, so the outgoing bank on the stack is no longer the only
        ; record of where to return.
        lda #::COMBAT_BANK
        sta far_bank
        lda #<cb_schedule
        sta far_addr
        lda #>cb_schedule
        sta far_addr + 1
        jsr far_call
        rts""", 1)
p.write_text(t)
print("negative control applied (NC19-A): bank-5 code issues its own far "
      "call, nesting inside the scene's")

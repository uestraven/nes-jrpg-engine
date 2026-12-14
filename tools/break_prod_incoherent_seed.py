"""NC30 -- RESTORE THE FEASIBILITY'S TWO INDEPENDENT FRAME-COUNTER READS.

022-E.2 §7.2 rejects the feasibility `cb_seed` by name: it read `frame_count`
and `frame_count + 1` as two independent instructions and rested on forced
blank, a sampled absence of NMI execution, and the weaker claim that an
incoherent seed is merely a different seed.

This control puts that procedure back. Nothing else changes -- the mix, the
`CB_QUALIFY_SEED` override and the fallback are untouched -- so the only thing
a failure can be about is coherence.

**AND THE WINDOW IS ONE INSTRUCTION WIDE.** Measured with this control
applied: of fourteen injected NMI boundaries, exactly ONE produces the
256-too-high pair. That is precisely why the feasibility's "no NMI occurred
inside it" observation was not a guarantee -- the sample would have to land on
one instruction.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        ldx frame_count + 1     ; hi
        lda frame_count         ; lo
        cpx frame_count + 1     ; did hi move under us?
        beq coherent
        ldx frame_count + 1     ; it did -- take the NEW hi
        lda frame_count         ; and the post-wrap lo
coherent:"""

BROKEN = """        ; NC30: the feasibility's two independent reads, restored.
        lda frame_count         ; lo
        ldx frame_count + 1     ; hi -- a different epoch if a wrap intervened
"""

p = pathlib.Path("src/world/combat_sched.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the coherent read was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: the coherent 16-bit frame-counter read is "
      "replaced by two independent reads")

"""Negative control: bound the selective park one entry short.

Runs with the throwaway worktree as its working directory -- tools/isolated_build.sh
puts it there and aborts if it cannot. Asserts its target exists before patching.
"""
import pathlib
p = pathlib.Path("src/world/metasprite.s")
t = p.read_text()
a = """        inx
        cpx ms_prev
        bcc park_loop

no_shrink:"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        inx
        inx                         ; DELIBERATELY WRONG: skips one entry,
                                    ; so the last vacated entry stays live
        cpx ms_prev
        bcc park_loop

no_shrink:"""
t = t.replace(a, b, 1)
p.write_text(t)
print("negative control applied: park loop bounded one entry short")

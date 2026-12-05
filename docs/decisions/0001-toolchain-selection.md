# ADR 0001 — Toolchain selection: cc65 / ca65 / ld65

Date: 2026-12-05
Status: **accepted** for M0
Decision: **cc65 2.19, used as a pure ca65 assembly toolchain with ld65 linking.**

## Context

The assignment's approved starting preference is cc65 with ca65 assembly, to be
adopted unless a material technical blocker is found, with llvm-mos and NESFab to
be evaluated as alternatives.

Evidence basis, stated plainly: cc65 was **installed, built and used** to produce
the deliverable, so every claim about it below is first-hand. llvm-mos and NESFab
were evaluated from their published documentation only; neither was installed.
Claims about them are documentation-based and are labelled as such.

## Evaluation

| Criterion | cc65 / ca65 / ld65 | llvm-mos | NESFab |
|---|---|---|---|
| Native 6502 code generation | ca65 is an assembler: output is exactly what is written. **Verified first-hand.** | LLVM backend, C and C++; README calls the backend "young-ish". Generally reported to produce smaller/faster code than cc65's C compiler. | Own language; the project claims faster output than other NES compilers. Beta. |
| MMC3 banking | No built-in support; banking is explicit, via a hand-written linker config and an API this project owns. **Done, verified.** | `mos-nes-mmc3-clang` target exists; mapper support listed includes MMC3. | Compiler places code and data into banks automatically. |
| Interrupt handling | Plain assembly handlers at the vectors. Full control over cycle counts. **Verified.** | C interrupt support exists but adds prologue/epilogue the programmer does not write. | Not documented on the project page. |
| Explicit RAM placement | `MEMORY`/`SEGMENTS` in the linker config; every byte placed by hand. **Verified: 58 bytes zero page, 180 bytes BSS, 0 bytes compiler runtime.** | Whole-program zero-page allocation and relocatable "imaginary registers": powerful, but the compiler decides placement. | Not documented on the project page. |
| Assembly interoperability | It *is* an assembler. | Inline and separate assembly supported. | Not documented on the project page. |
| Debugging | `--dbgfile` emits 4,916 symbols with addresses, scopes and line spans; `-m` emits a segment/memory map. Both are consumed by this project's own tests. **Verified.** | Symbol map export and linker scripts documented. | Not documented on the project page. |
| Reproducible builds | **Verified byte-identical** across independent clean builds (`make validate`). | No statement either way. | No statement either way. |
| Automated testing | Deterministic CLI, exit codes, machine-readable map and debug output. **Verified: the whole 177-test suite is built on them.** | CLI toolchain; same in principle. | Not documented. |
| Long-term maintenance | Released 2.19 tag, stable since 2019, widely used, source builds from a 2.3 MB tarball with no dependencies beyond a C compiler. **Verified: built from source in about 20 seconds.** | Active, but no versioning scheme documented; downloads point at "latest". | Beta, "likely has bugs and missing features" per its own page. |
| Large data-driven JRPG | Data generation is done by this project's own tools (Python) and included with `.incbin`/`.repeat`; the assembler imposes no structure. | C/C++ would help for complex systems code later. | Designed around NES game structure; automatic bank placement is attractive for a large project. |

## Decision

cc65 2.19, used as a **pure assembly** toolchain. No C is compiled.

### Why pure assembly rather than cc65's C compiler

The decisive argument is the memory contract. The assignment requires measuring
compiler-generated stack and runtime overhead and enforcing an explicit RAM
allocation. With pure ca65 that overhead is **exactly zero** and every byte of
the 2 KiB is accounted for by name in one file. cc65's C compiler would add a
software stack, zero-page register reservations and library initialisation —
all manageable, but all of it overhead that M0 has no use for, in a ROM whose
entire runtime is 2 KiB of code.

The second argument is timing. The NMI handler has a 2,273-cycle hard budget. In
assembly the cost of every path is readable from the source; in C it is a
property of the code generator.

### Why not llvm-mos

No material technical blocker was found with cc65, so by the terms of the
assignment the alternative does not get adopted. On the merits: llvm-mos's
strengths are its C/C++ code quality and automatic zero-page allocation, both of
which matter for compiled high-level code and neither of which applies to a
pure-assembly M0. Its weaknesses for this project are that it decides memory
placement where this project needs to dictate it, and that it publishes no
versioning scheme, which makes the "pin the toolchain version" requirement harder
to satisfy than a tagged source tarball with a recorded hash.

### Why not NESFab

Its automatic bank placement is genuinely attractive for a large game, and it is
worth revisiting at M6 scale. It is ruled out for M0 for three reasons: it is
self-described beta; its documentation does not cover assembly interoperability
or debugging, both of which M0 depends on heavily; and automatic bank placement
is the opposite of what a milestone whose deliverable is an *explicit, audited
banking contract* needs.

### Revisit conditions

This decision should be revisited if any of the following becomes true:

* Game logic grows to where hand-written assembly is the schedule risk rather
  than the memory budget — most likely around M3/M6. A hybrid (ca65 for the
  runtime and interrupt paths, a compiler for content-heavy systems code) is the
  obvious shape.
* A toolchain-level defect in ca65 or ld65 blocks work and has no workaround.
* Bank placement by hand becomes error-prone at scale, at which point NESFab's
  automatic placement is worth a real trial rather than a documentation review.

## Version pinning

| Item | Value |
|---|---|
| Source | `https://github.com/cc65/cc65/archive/refs/tags/V2.19.tar.gz` |
| Tarball SHA-256 | `157b8051aed7f534e5093471e734e7a95e509c577324099c3c81324ed9d0de77` |
| Install prefix | `$HOME/.local/cc65-2.19` (overridable via `CC65_PREFIX`) |
| `ca65 --version` reports | `ca65 V2.18 - N/A` |

**The version string is a known wrinkle, not a mistake.** cc65 derives its
version from git metadata, which a release tarball does not carry, so binaries
built from the V2.19 source archive self-report `V2.18`. The pinned identity of
the toolchain is therefore the **tarball hash**, which the build manifest records
alongside the self-reported string. `docs/architecture/BUILD_SYSTEM.md` has the
installation procedure.

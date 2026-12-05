# Build system

## 1. Toolchain installation

Pinned to **cc65 2.19**, built from the release source tarball. See
`docs/decisions/0001-toolchain-selection.md` for why.

```sh
# Download and record the hash
mkdir -p /tmp/cc65-dl && cd /tmp/cc65-dl
curl -sL -o cc65-2.19.tar.gz \
    https://github.com/cc65/cc65/archive/refs/tags/V2.19.tar.gz
sha256sum cc65-2.19.tar.gz
# expected: 157b8051aed7f534e5093471e734e7a95e509c577324099c3c81324ed9d0de77

# Build and install
mkdir -p /tmp/cc65-src && tar -xzf cc65-2.19.tar.gz -C /tmp/cc65-src
cd /tmp/cc65-src/cc65-2.19
make -j8 PREFIX="$HOME/.local/cc65-2.19"
make install PREFIX="$HOME/.local/cc65-2.19"
```

Requirements: a C compiler and `make`. Nothing else. Verified on Amazon Linux 2
with GCC 7.3.1; the build takes about 20 seconds.

The `Makefile` looks for the toolchain at `$HOME/.local/cc65-2.19` and this can
be overridden:

```sh
make CC65_PREFIX=/opt/cc65-2.19 build
```

### The version-string wrinkle

`ca65 --version` on these binaries reports `ca65 V2.18 - N/A`, not V2.19. cc65
derives its version string from git metadata, which a release tarball does not
carry. The authoritative identity of the toolchain is therefore the **tarball
SHA-256**, which the build manifest records alongside the self-reported string.
This is a cosmetic quirk of the upstream release process, not a sign that the
wrong version was built.

Only Python 3 (standard library only — no third-party packages) is needed for
the generators and the test suite.

## 2. Targets

| Target | Does |
|---|---|
| `make build` | generate, assemble, link, split, and write the manifest |
| `make test` | `build`, then run the 177-test suite |
| `make validate` | `build`, then structural validation of the ROM and a determinism check |
| `make timing` | `build`, then measure NMI cost and idle time per workload |
| `make release` | `build`, `validate`, `test`, and print the artifact hashes |
| `make clean` | remove everything under `build/` |
| `make crosscheck` | independent cross-check under jsnes (skips cleanly if absent) |
| `make mesen-verify` | independent verification under containerised Mesen 2 |
| `make mesen-capture` | boot the ROM under Mesen and capture the screen to a PNG |
| `make release-package` | assemble `release/`, the package for the project owner |
| `make toolchain-version` | print what `ca65` and `ld65` report |

## 3. Artifacts

| Path | Contents |
|---|---|
| `build/m0-diagnostics.nes` | the full ROM: 16-byte NES 2.0 header + 512 KiB PRG + 256 KiB CHR = **786,448 bytes** |
| `build/m0-diagnostics.prg` | raw PRG programming data, 524,288 bytes, **no header** |
| `build/m0-diagnostics.chr` | raw CHR programming data, 262,144 bytes, **no header** |
| `build/m0-diagnostics.map` | ld65 memory and segment map, plus exports |
| `build/m0-diagnostics.dbg` | ld65 debug file: 4,916 symbols with addresses, scopes and line spans |
| `build/m0-diagnostics-manifest.json` | build identifier, git commit, toolchain, ROM configuration, file sizes, SHA-256 hashes, per-bank usage, ROM utilisation, RAM allocation |
| `build/obj/**/*.o`, `*.lst` | object files and assembler listings |
| `build/generated/` | generated inputs: linker config, CHR image, tile constants, build id |

`.prg` and `.chr` are produced by `tools/split_rom.py`, which does nothing but
slice the image — no transformation of any kind, which
`tests/test_host_rom.py::test_prg_and_chr_artifacts_match_the_rom` verifies by
reconstructing them from the `.nes` file.

## 4. Build pipeline

```
config/rom.json ──┬──> tools/gen_linker_cfg.py ──> build/generated/mmc3_512k.cfg
                  ├──> tools/gen_chr.py ─────────> build/generated/chr.bin
                  │      ^                         build/generated/chr_tiles.inc
                  │      └── assets/diagnostics/font5x7.py, tools/romsig.py
                  └──> tools/make_manifest.py, tools/validate_rom.py, tests/

git HEAD ────────────> tools/gen_build_id.py ────> build/generated/build_id.inc

src/**/*.s ──ca65──> build/obj/**/*.o ──ld65──> .nes + .map + .dbg
                                                  │
                                                  ├── tools/split_rom.py ──> .prg, .chr
                                                  └── tools/make_manifest.py ──> manifest
```

`config/rom.json` is the single authoritative ROM configuration. The NES 2.0
header is hand-written in `src/boot/header.s` so that every byte carries a
comment explaining it; `tests/test_host_rom.py` cross-checks every field against
the config, so the two cannot drift apart.

### Generated files are not committed — with one deliberate exception

Everything under `build/` is reproducible from source and is gitignored. The
generators rewrite a file only when its content actually changes, which keeps
`make` from relinking unnecessarily.

**`release/` is committed on purpose.** It is the physical validation package:
the ROM, the two raw programming images, the manifest, checksums and the four
documents the project owner needs. The whole point is that it can be handed over
without the recipient installing cc65 or building anything, which a gitignored
directory could not do. `tools/make_release.py` refuses to package a ROM that is
not exactly 786,448 bytes, and warns when the build came from a dirty tree.

## 5. Linker configuration

`build/generated/mmc3_512k.cfg` is generated because it contains 64 near-identical
`MEMORY` entries and 68 `SEGMENTS` entries; writing those by hand invites exactly
the kind of silent transcription error the bank tests exist to catch. The
generator is deterministic and takes its input from `config/rom.json` alone.

Memory areas, in the order they are written to the file:

| Area | Address | Size | File order |
|---|---|---|---|
| `HEADER` | `$0000` | 16 | 1st |
| `PRG00`-`PRG61` | `$8000` | 8 KiB each | 2nd-63rd |
| `PRG62` | `$C000` | 8 KiB | 64th |
| `PRG63` | `$E000` | `$1F00` | 65th |
| `DMCSAMP` | `$FF00` | `$00FA` | 66th |
| `VECTORS` | `$FFFA` | 6 | 67th |
| `CHR` | `$0000` | 256 KiB | 68th |

ROM areas are filled with `$FF` (the erased state of a flash or EPROM device) so
unused space does not look like valid code or data. The header and CHR areas fill
with `$00`.

The DMC sample has its own fixed-address area so that the `$4012` register value
(`($FF00 - $C000) / 64 = 252`) is a build-time constant rather than a link-time
expression. `tests/test_host_memory_map.py::test_dmc_sample_is_64_byte_aligned`
checks both the alignment and the register value.

## 6. Reproducibility

`make validate` runs `tools/check_determinism.py`, which performs a complete
second build into a fresh directory — regenerating every generated file,
reassembling every source and relinking from scratch — and compares the `.nes`,
`.prg` and `.chr` byte for byte.

**Result: byte-identical.** Verified repeatedly during development.

What makes it deterministic:

* `ca65` and `ld65` are deterministic given identical inputs.
* The generators depend only on committed files, and sort or enumerate in a
  fixed order.
* The build identifier is derived from the git commit, never from the clock, the
  hostname or the build path.
* The manifest contains no timestamp.
* **Nothing post-processes the build output.** The ROM that `ld65` writes is the
  ROM that ships. Determinism is a property of the toolchain and the generators,
  not of a fixup pass.

### Build identifier

8 characters, displayed on the menu and the system status screen:

| HEAD state | Build id |
|---|---|
| clean | 8 uppercase hex characters of the commit |
| dirty | 7 hex characters plus `+` |
| no commits yet | `NOCOMMIT` |

A ROM necessarily carries the hash of the commit it was built *from*, so the ROM
committed as part of commit N carries the id of commit N-1. The `+` suffix makes
an uncommitted build unmistakable, which matters because a dirty build is not
reproducible by anyone else.

## 7. Adding a source file

1. Create it under `src/`.
2. Add it to `SOURCES` in the `Makefile`, in dependency order.
3. If it declares storage: don't. `src/runtime/ram.s` is the only place storage
   is reserved, and `tests/test_host_memory_map.py` enforces the allocation.
4. If it needs a new segment, add it to `tools/gen_linker_cfg.py` and decide
   which bank it belongs in. Bank 62 is `DIAG`/`DIAGRO`; bank 63 is
   `CODE`/`RODATA`/`DIAG2`/`DIAGRO2`. Both are fixed, so calls between them are
   ordinary `jsr`.

## 8. Known build-system limitations

* ~~The include-file dependency graph is not tracked.~~ **Fixed in M0-B.**
  `ca65 --create-full-dep` emits the include graph per module and the Makefile
  `-include`s the resulting `.d` files, so editing `src/engine.inc` rebuilds
  every module that includes it. `make clean` is no longer required after
  editing an `.inc`.
* `make -j` is untested. The generators are not written to be concurrency-safe
  against each other.
* `make test` runs the full suite, which takes about three minutes — almost all
  of it in the emulated tests (they execute tens of millions of CPU cycles in
  pure Python). `python3 -m unittest discover -s tests -t tests -k Host` runs
  just the fast host-side tests.

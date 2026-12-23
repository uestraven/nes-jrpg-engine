# =============================================================================
# nes-jrpg-engine -- M0 diagnostic ROM build
#
# Targets:
#   make build     assemble and link build/m0-diagnostics.nes and its artifacts
#   make test      run the host-side test suite (also builds)
#   make validate  structural validation of the built ROM + determinism check
#   make release   build, validate, test, and record artifact hashes
#   make clean     remove everything under build/
#
# Toolchain: cc65 2.19 (ca65 / ld65). See docs/architecture/BUILD_SYSTEM.md for
# installation and version-pinning requirements.
# =============================================================================

SHELL      := /bin/sh
ROM_NAME   := m0-diagnostics

CC65_PREFIX ?= $(HOME)/.local/cc65-2.19
CA65       ?= $(CC65_PREFIX)/bin/ca65
LD65       ?= $(CC65_PREFIX)/bin/ld65
PYTHON     ?= python3

BUILD      ?= build
OBJ        := $(BUILD)/obj
GEN        := $(BUILD)/generated

CONFIG     := config/rom.json
CFG        := $(GEN)/mmc3_512k.cfg
CHRBIN     := $(GEN)/chr.bin
CHRINC     := $(GEN)/chr_tiles.inc
BUILDIDINC := $(GEN)/build_id.inc

ROM        := $(BUILD)/$(ROM_NAME).nes
PRG        := $(BUILD)/$(ROM_NAME).prg
CHR        := $(BUILD)/$(ROM_NAME).chr
MAP        := $(BUILD)/$(ROM_NAME).map
DBG        := $(BUILD)/$(ROM_NAME).dbg
MANIFEST   := $(BUILD)/$(ROM_NAME)-manifest.json

SOURCES := \
  src/boot/header.s \
  src/boot/prg_banks.s \
  src/boot/reset.s \
  src/boot/vectors.s \
  src/runtime/ram.s \
  src/runtime/frame.s \
  src/runtime/text.s \
  src/runtime/save.s \
  src/hardware/ppu/ppu.s \
  src/hardware/apu/apu.s \
  src/hardware/input/input.s \
  src/hardware/mapper/mmc3.s \
  src/diagnostics/app_entry.s \
  src/diagnostics/chr_data.s \
  src/diagnostics/diag.s \
  src/diagnostics/menu.s \
  src/diagnostics/status.s \
  src/diagnostics/graphics.s \
  src/diagnostics/controller.s \
  src/diagnostics/audio.s \
  src/diagnostics/prgbank.s \
  src/diagnostics/chrbank.s \
  src/diagnostics/mirror.s \
  src/diagnostics/savemem.s \
  src/diagnostics/timing.s \
  src/diagnostics/stress.s

OBJECTS := $(patsubst %.s,$(OBJ)/%.o,$(SOURCES))

# ------------------------------------------------ production engine target ---
# A SEPARATE ROM. The accepted diagnostic artifact is frozen (see
# docs/milestones/M0_CLOSURE.md); M1-A adds a second target rather than
# changing it. The two share the boot sequence and every hardware service, and
# differ in their RAM allocation, their application and their resources.
WORLD_NAME   := jrpg-engine-demo
WORLD_CONFIG := config/engine-demo.json
WORLD_ROOT   ?= assets/world

WORLD_CFG    := $(GEN)/world_mmc3_512k.cfg
WORLD_CHRBIN := $(GEN)/world_chr.bin
WORLD_TSINC  := $(GEN)/world_tileset.inc
WORLD_SPRINC := $(GEN)/world_sprites.inc
WORLD_MAPINC := $(GEN)/world_maps.inc
WORLD_DEFINC := $(GEN)/world_defs.inc
WORLD_TXTINC := $(GEN)/world_text.inc
WORLD_GEN    := $(WORLD_CFG) $(WORLD_CHRBIN) $(WORLD_TSINC) $(WORLD_SPRINC) \
                $(WORLD_MAPINC) $(WORLD_DEFINC) $(WORLD_TXTINC)

WORLD_ROM      := $(BUILD)/$(WORLD_NAME).nes
WORLD_PRG      := $(BUILD)/$(WORLD_NAME).prg
WORLD_CHR      := $(BUILD)/$(WORLD_NAME).chr
WORLD_MAP      := $(BUILD)/$(WORLD_NAME).map
WORLD_DBG      := $(BUILD)/$(WORLD_NAME).dbg
WORLD_MANIFEST := $(BUILD)/$(WORLD_NAME)-manifest.json

# Shared with the diagnostic ROM, unchanged. Reusing these rather than forking
# them is what Assignment 005 section 6 asks for.
WORLD_SHARED := \
  src/boot/header.s \
  src/boot/reset.s \
  src/boot/vectors.s \
  src/runtime/frame.s \
  src/hardware/ppu/ppu.s \
  src/hardware/apu/apu.s \
  src/hardware/input/input.s \
  src/hardware/mapper/mmc3.s

# Production only.
WORLD_OWN := \
  src/world/ram_world.s \
  src/world/app_entry.s \
  src/world/renderer.s \
  src/world/metasprite.s \
  src/world/camera.s \
  src/world/stream.s \
  src/world/player.s \
  src/world/entity.s \
  src/world/occupancy.s \
  src/world/interact.s \
  src/world/npc.s \
  src/world/fade.s \
  src/world/water.s \
  src/world/farcall.s \
  src/world/wtext.s \
  src/world/party.s \
  src/world/battle.s \
  src/world/battle_fx.s \
  src/world/battle_entry.s \
  src/world/combat.s \
  src/world/combat_sched.s \
  src/world/combat_adapt.s \
  src/world/combat_resolve.s \
  src/world/combat_abil.s \
  src/world/combat_reso.s \
  src/world/demo.s \
  src/world/resources.s \
  src/world/chr_data.s

# Modules added by an ISOLATED TEST BUILD only. Empty for the production
# ROM, so nothing a test needs can reach it. `make probe-fixture` sets this to
# src/world/bank_probe.s; see assignment 017 section 6.
WORLD_EXTRA ?=

WORLD_SOURCES := $(WORLD_SHARED) $(WORLD_OWN) $(WORLD_EXTRA)
WORLD_OBJECTS := $(patsubst %.s,$(OBJ)/world/%.o,$(WORLD_SOURCES))

WORLD_INCDIRS := src src/hardware src/hardware/mapper src/runtime src/world $(GEN)
# WORLD_CA65EXTRA is how an isolated test build adds a define without
# touching the production flags. Empty for the production ROM.
WORLD_CA65EXTRA ?=
# `WORLD_CA65_EXTRA` is empty for the production ROM and carries a -D for an
# isolated feasibility build; 025-B uses it for ABIL_FEASIBILITY.
WORLD_CA65_EXTRA ?=
WORLD_CA65FLAGS := --cpu 6502 -g -t none $(WORLD_CA65_EXTRA) $(addprefix -I ,$(WORLD_INCDIRS)) \
                   --bin-include-dir $(GEN) $(WORLD_CA65EXTRA)

INCDIRS := src src/hardware src/hardware/mapper src/runtime src/diagnostics $(GEN)
CA65FLAGS := --cpu 6502 -g -t none $(addprefix -I ,$(INCDIRS)) \
             --bin-include-dir $(GEN)

.PHONY: all build world world-assets world-validate test test-quick validate release clean \
        generated toolchain-version timing \
        crosscheck mesen-verify mesen-capture release-package \
        reference-config mesen-qualify mesen-qualify-quick preserve-evidence \
        world-package axis-fixture capacity-fixture test-fixtures \
        engine-package probe-fixture text-fixture

all: build world test-fixtures

build: $(ROM) $(PRG) $(CHR) $(MANIFEST)

generated: $(CFG) $(CHRBIN) $(CHRINC) $(BUILDIDINC)

# --------------------------------------------------------------- generators ---
$(CFG): tools/gen_linker_cfg.py $(CONFIG)
	@mkdir -p $(GEN)
	$(PYTHON) -I tools/gen_linker_cfg.py --config $(CONFIG) --out $@

$(CHRBIN) $(CHRINC): tools/gen_chr.py tools/romsig.py \
                     assets/diagnostics/font5x7.py $(CONFIG)
	@mkdir -p $(GEN)
	$(PYTHON) -I tools/gen_chr.py --config $(CONFIG) \
	    --out $(CHRBIN) --symbols $(CHRINC)

# The build identifier depends on repository state, so it is regenerated on
# every invocation; the generator rewrites the file only when the value changed,
# which keeps make from relinking unnecessarily.
.PHONY: $(BUILDIDINC)
$(BUILDIDINC): tools/gen_build_id.py
	@mkdir -p $(GEN)
	@$(PYTHON) -I tools/gen_build_id.py --out $@

# ------------------------------------------------------------------ assemble ---
# --create-full-dep records the include graph, so editing an .inc file rebuilds
# every module that includes it. Without this a stale object file can silently
# produce a ROM that does not match its sources.
$(OBJ)/%.o: %.s $(CFG) $(CHRBIN) $(CHRINC) $(BUILDIDINC)
	@mkdir -p $(dir $@)
	$(CA65) $(CA65FLAGS) --create-full-dep $(@:.o=.d) \
	    -o $@ --listing $(@:.o=.lst) $<

DEPFILES := $(OBJECTS:.o=.d)
-include $(DEPFILES)

# --------------------------------------------------------------------- link ---
$(ROM): $(OBJECTS) $(CFG)
	@mkdir -p $(BUILD)
	$(LD65) -C $(CFG) -o $@ -m $(MAP) --dbgfile $(DBG) $(OBJECTS)

$(MAP) $(DBG): $(ROM)

# ------------------------------------------------- raw programming artifacts ---
$(PRG) $(CHR): $(ROM) tools/split_rom.py $(CONFIG)
	$(PYTHON) -I tools/split_rom.py --config $(CONFIG) --rom $(ROM) \
	    --prg $(PRG) --chr $(CHR)

# ----------------------------------------------------------------- manifest ---
$(MANIFEST): $(ROM) $(PRG) $(CHR) $(MAP) tools/make_manifest.py $(CONFIG)
	$(PYTHON) -I tools/make_manifest.py --config $(CONFIG) --rom $(ROM) \
	    --prg $(PRG) --chr $(CHR) --map $(MAP) --out $@ \
	    --ca65 $(CA65) --ld65 $(LD65)

# ------------------------------------------- production engine build rules ---
$(WORLD_CFG): tools/gen_linker_cfg.py $(WORLD_CONFIG)
	@mkdir -p $(GEN)
	$(PYTHON) -I tools/gen_linker_cfg.py --config $(WORLD_CONFIG) --out $@

# One tool produces all four resource artifacts from the authored resource set,
# so they cannot disagree with each other. WORLD_ROOT is a parameter: decision
# record 0002 requires resource loading to be able to consume content from an
# external game repository, and this is where that happens.
$(WORLD_CHRBIN) $(WORLD_TSINC) $(WORLD_SPRINC) $(WORLD_MAPINC) $(WORLD_DEFINC) \
$(WORLD_TXTINC): \
    tools/gen_world_assets.py $(WORLD_CONFIG) \
    $(shell find -L $(WORLD_ROOT) -type f 2>/dev/null)
	@mkdir -p $(GEN)
	$(PYTHON) -I tools/gen_world_assets.py --config $(WORLD_CONFIG) \
	    --resource-root $(WORLD_ROOT) --out $(GEN)

$(OBJ)/world/%.o: %.s $(WORLD_GEN) $(BUILDIDINC)
	@mkdir -p $(dir $@)
	$(CA65) $(WORLD_CA65FLAGS) --create-full-dep $(@:.o=.d) \
	    -o $@ --listing $(@:.o=.lst) $<

WORLD_DEPFILES := $(WORLD_OBJECTS:.o=.d)
-include $(WORLD_DEPFILES)

$(WORLD_ROM): $(WORLD_OBJECTS) $(WORLD_CFG)
	@mkdir -p $(BUILD)
	$(LD65) -C $(WORLD_CFG) -o $@ -m $(WORLD_MAP) --dbgfile $(WORLD_DBG) \
	    $(WORLD_OBJECTS)

$(WORLD_MAP) $(WORLD_DBG): $(WORLD_ROM)

$(WORLD_PRG) $(WORLD_CHR): $(WORLD_ROM) tools/split_rom.py $(WORLD_CONFIG)
	$(PYTHON) -I tools/split_rom.py --config $(WORLD_CONFIG) --rom $(WORLD_ROM) \
	    --prg $(WORLD_PRG) --chr $(WORLD_CHR)

$(WORLD_MANIFEST): $(WORLD_ROM) $(WORLD_PRG) $(WORLD_CHR) $(WORLD_MAP) \
                   tools/make_manifest.py $(WORLD_CONFIG)
	$(PYTHON) -I tools/make_manifest.py --config $(WORLD_CONFIG) \
	    --rom $(WORLD_ROM) --prg $(WORLD_PRG) --chr $(WORLD_CHR) \
	    --map $(WORLD_MAP) --out $@ --ca65 $(CA65) --ld65 $(LD65)

world: $(WORLD_ROM) $(WORLD_PRG) $(WORLD_CHR) $(WORLD_MANIFEST)

world-assets:
	$(PYTHON) -I tools/gen_world_assets.py --config $(WORLD_CONFIG) \
	    --resource-root $(WORLD_ROOT) --out $(GEN)

# The demonstration package handed to the project owner for M1-A review. A
# SEPARATE directory from release/, which holds the frozen accepted M0
# artifact: the two must not be confused, and overwriting release/ with a
# demonstration build would destroy an accepted deliverable.
WORLD_RELEASE ?= release-demo
world-package: world world-validate
	$(PYTHON) -I tools/make_release.py --config $(WORLD_CONFIG) \
	    --build $(BUILD) --out $(WORLD_RELEASE) --name $(WORLD_NAME) \
	    --docs docs/hardware/DEMO_QUICK_START.md:DEMO_QUICK_START.md \
	    --docs docs/hardware/EMULATOR_VALIDATION.md:EMULATOR_VALIDATION.md \
	    --tree config/reference-emulator:reference-emulator

# ------------------------------------------- isolated test-only ROM build ---
# ASSIGNMENT 015-A SECTION 2: "Test fixtures must be compiled through a
# separate resource tree or isolated test build. Merely making a fixture
# unreachable through ordinary gameplay is insufficient."
#
# This is the isolated build. It is a recursive $(MAKE) with four overrides --
# the resource root, the artifact name, the generated-asset directory and the
# object directory -- so it shares EVERY line of engine source with the
# production ROM and shares NOTHING else. Nothing it produces can reach
# build/jrpg-engine-demo.*, and `make world` does not depend on it.
#
# What the fixtures are for: no authored map scrolls on one axis only, and no
# authored transition arrives at a clamped camera on a scrolling map, so
# stream_column's boundary guard and stream_row's unguarded equivalent have
# never run in those states. M1F_ASSESSMENT.md gaps G1 and G3.
AXIS_ROOT  ?= tests/fixtures/axis-world
AXIS_NAME  := jrpg-axis-fixture
AXIS_GEN   := $(BUILD)/generated-axis
AXIS_OBJ   := $(BUILD)/obj-axis
AXIS_ROM   := $(BUILD)/$(AXIS_NAME).nes

axis-fixture:
	$(MAKE) --no-print-directory world \
	    WORLD_ROOT=$(AXIS_ROOT) WORLD_NAME=$(AXIS_NAME) \
	    GEN=$(AXIS_GEN) OBJ=$(AXIS_OBJ)

# The capacity fixture: ONE map at the engine's row-addressing limit, 60 x 128
# metatiles. A SECOND tree rather than a third map in the axis tree, because
# 7,961 bytes of an 8,192-byte bank leaves no room for the other two -- which
# is the aggregate limit `validate_map_bank` now reports. It qualifies the
# 128-row cap and the 16-bit coordinate paths; see §6 of assignment 015-A.
CAP_ROOT   ?= tests/fixtures/capacity-world
CAP_NAME   := jrpg-capacity-fixture
CAP_GEN    := $(BUILD)/generated-capacity
CAP_OBJ    := $(BUILD)/obj-capacity
CAP_ROM    := $(BUILD)/$(CAP_NAME).nes

capacity-fixture:
	$(MAKE) --no-print-directory world \
	    WORLD_ROOT=$(CAP_ROOT) WORLD_NAME=$(CAP_NAME) \
	    GEN=$(CAP_GEN) OBJ=$(CAP_OBJ)

# The M2-A banked-execution probe: a THIRD isolated test build. It differs
# from the other two in WHAT it adds rather than in which resources it
# compiles -- `WORLD_EXTRA` links src/world/bank_probe.s and
# `-DFARCALL_PROBE=1` turns on demo.s's one-line call site. The production ROM
# gets neither, so PRG bank 2 stays $FF filler there.
#
# It uses the AUTHORED resources, deliberately: the convention has to work
# while the real exploration engine is running, which is the whole point of
# measuring a far call against the production frame budget.
PROBE_NAME  := jrpg-probe-fixture
PROBE_GEN   := $(BUILD)/generated-probe
PROBE_OBJ   := $(BUILD)/obj-probe
PROBE_ROM   := $(BUILD)/$(PROBE_NAME).nes

probe-fixture:
	$(MAKE) --no-print-directory world \
	    WORLD_EXTRA=src/world/bank_probe.s \
	    WORLD_NAME=$(PROBE_NAME) \
	    GEN=$(PROBE_GEN) OBJ=$(PROBE_OBJ) \
	    WORLD_CA65EXTRA=-DFARCALL_PROBE=1

# The M2-B text-rendering demonstration: a FOURTH isolated test build.
# Assignment 018 §6 asks for an isolated text-rendering test ROM using the
# existing engine and the approved font, with qualification content kept out
# of the production exploration experience.
TEXT_NAME   := jrpg-text-fixture
TEXT_GEN    := $(BUILD)/generated-text
TEXT_OBJ    := $(BUILD)/obj-text
TEXT_ROM    := $(BUILD)/$(TEXT_NAME).nes

text-fixture:
	$(MAKE) --no-print-directory world \
	    WORLD_EXTRA=src/world/text_probe.s \
	    WORLD_NAME=$(TEXT_NAME) \
	    GEN=$(TEXT_GEN) OBJ=$(TEXT_OBJ) \
	    WORLD_CA65EXTRA=-DWTEXT_PROBE=1

# The M2-C party-state qualification subsystem: a FIFTH isolated test build.
# Assignment 019 §6 asks for an isolated test-only qualification subsystem
# with qualification content kept out of the production gameplay experience.
# All four overrides matter, for the reason HostAxisFixtureIsolation records:
# missing any one lets a fixture build overwrite a production artifact.
PARTY_NAME  := jrpg-party-fixture
PARTY_GEN   := $(BUILD)/generated-party
PARTY_OBJ   := $(BUILD)/obj-party
PARTY_ROM   := $(BUILD)/$(PARTY_NAME).nes

party-fixture:
	$(MAKE) --no-print-directory world \
	    WORLD_EXTRA=src/world/party_probe.s \
	    WORLD_NAME=$(PARTY_NAME) \
	    GEN=$(PARTY_GEN) OBJ=$(PARTY_OBJ) \
	    WORLD_CA65EXTRA=-DPARTY_PROBE=1

# The M2-E scene-overlay qualification subsystem: a SIXTH isolated test
# build. Assignment 021-B §5 asks for a qualification fixture that exercises
# the approved battle-side aliases through executed 6502 instructions, using
# the production scene lifecycle, with the writer kept out of the production
# ROM. All four overrides matter, for the reason HostAxisFixtureIsolation
# records: missing any one lets a fixture build overwrite a production
# artifact.
OVERLAY_NAME := jrpg-overlay-fixture
OVERLAY_GEN  := $(BUILD)/generated-overlay
OVERLAY_OBJ  := $(BUILD)/obj-overlay
OVERLAY_ROM  := $(BUILD)/$(OVERLAY_NAME).nes

overlay-fixture:
	$(MAKE) --no-print-directory world \
	    WORLD_EXTRA=src/world/overlay_probe.s \
	    WORLD_NAME=$(OVERLAY_NAME) \
	    GEN=$(OVERLAY_GEN) OBJ=$(OVERLAY_OBJ) \
	    WORLD_CA65EXTRA=-DOVERLAY_PROBE=1

# The 023-C.2 CORE ACTION RESOLUTION FEASIBILITY BUILD. A seventh isolated
# test build, on the `overlay-fixture` pattern: it links one extra module and
# defines a symbol that guards conditional blocks inside PRODUCTION files, so
# the ordinary `make world` assembles those files with the blocks ABSENT and
# must still produce the accepted R4 artifact byte for byte.
#
# ALL FOUR OVERRIDES MATTER and CLAUDE.md records why -- WORLD_NAME, GEN and
# OBJ each stop the fixture overwriting a production artifact: the ROM, the
# compiled resources, or the objects the production link consumes.
#
# **THIS IS NOT A PRODUCTION CANDIDATE.** 023-C section 13 forbids designating
# a feasibility ROM as one, and the distinct name is the first line of that.
RESOLVE_ROOT ?= assets/world
RESOLVE_NAME := jrpg-resolver-fixture
RESOLVE_GEN  := $(BUILD)/generated-resolver
RESOLVE_OBJ  := $(BUILD)/obj-resolver
RESOLVE_ROM  := $(BUILD)/$(RESOLVE_NAME).nes

# **THE RESOLVER IS PRODUCTION NOW, SO THIS FIXTURE IS NO LONGER WHAT MAKES IT
# EXIST.** 023-D §3 adopts `combat_resolve.s` into `WORLD_OWN` and removes
# every `.ifdef ::RESOLVER_FEASIBILITY` gate, so the fixture no longer adds the
# module. It is RETAINED because §3 asks for it wherever it remains useful,
# and it remains useful for two reasons: it builds the same sources into a
# separately named artifact, which keeps the twelve isolated-build negative
# controls able to break a copy of the source without touching the production
# ROM; and it is the only configuration defining `RESOLVER_TEST_HOOKS`, the
# test-only cost injection that makes NC-A12 discriminating. The production
# build charges zero, which is the ratified cost of every authorized action.
# ---- BPI-002 feasibility, RETIRED -----------------------------------------
# It measured what the presentation package costs while bank 4 had zero
# authorised bytes left. Headquarters then authorised the measured request --
# bank 4 to 4,584 and bank 6 to 4,226 -- and BPI-002's production
# implementation adopted `src/world/battle_fx.s` into `WORLD_OWN` and removed
# the `BPI002_FEASIBILITY` gate, after which this target would link the module
# TWICE and fail at the link rather than measure anything.
#
# Kept as a recipe that says so, for the reason the retired resonance and
# dispatch targets are: a target that quietly vanishes is indistinguishable
# from one nobody noticed was stale. Its figures are the record in
# `docs/milestones/BPI002_REPORT.md`.
fx-feasibility:
	@echo "RETIRED: battle_fx.s is in WORLD_OWN as of BPI-002, and the"
	@echo "BPI002_FEASIBILITY gate is gone. The feasibility figures stand in"
	@echo "docs/milestones/BPI002_REPORT.md. Build the production ROM with"
	@echo "'make world' instead."
	@false

resolver-fixture:
	$(MAKE) --no-print-directory world \
	    WORLD_NAME=$(RESOLVE_NAME) \
	    GEN=$(RESOLVE_GEN) OBJ=$(RESOLVE_OBJ) \
	    WORLD_CA65EXTRA=-DRESOLVER_TEST_HOOKS=1

# THE 022-B.3 DISPATCHER CANDIDATE TARGETS ARE RETIRED. Headquarters
# formally accepted Candidate B on 2026-12-12 and 022-C §6 requires it adopted
# into the ORDINARY production build rather than left behind a build flag, so
# the dispatcher is now unconditional in `battle_entry.s` and there is no
# candidate-specific source left to link. `src/world/combat_probe.s` -- the
# synthetic bank-5 workload -- is removed from this branch entirely, which is
# the strongest form of §6.2's "must not be linked into ordinary production
# builds".
#
# NOTHING IS LOST: branch `m2f-execution` at 4ed30bb preserves the exact
# sources that build both candidate ROMs, and `release-m2f-candidates/` holds
# the artifacts with their checksums. That branch is not modified.

# ---- 026-B: THE RESONANCE FEASIBILITY BUILD, RETIRED -----------------------
# **RETIRED WITH THE GATE IT MEASURED, NOT DELETED**, exactly as
# `abil-feasibility` was. 026-B needed the ASSEMBLED AND LINKED size of the
# mark, evaluation, reaction and expiry paths and built them in isolation
# behind `RESONANCE_FEASIBILITY` so the production ROM was untouched.
# Headquarters accepted the measurement and expanded the ceilings, so 026-C
# adopted `src/world/combat_reso.s` into `WORLD_OWN` and removed the gate --
# after which this target would link the module TWICE and fail at the link
# rather than measure anything.
#
# It is kept as a recipe that says so, for the reason the retired dispatch
# controls are: a target that quietly vanishes is indistinguishable from one
# nobody noticed was stale. The figures it produced are the 026-B record in
# `docs/milestones/M2F6_FEASIBILITY.md`.
resonance-feasibility resonance-fixture:
	@echo "RETIRED: combat_reso.s is in WORLD_OWN as of 026-C, and the"
	@echo "RESONANCE_FEASIBILITY gate is gone. The 026-B figures stand in"
	@echo "docs/milestones/M2F6_FEASIBILITY.md. Build the production ROM"
	@echo "with 'make world' instead."
	@false

# Every isolated test build. `make all` builds them so that a gate run, which
# must report zero skips, finds them present.
test-fixtures: axis-fixture capacity-fixture probe-fixture text-fixture \
               party-fixture overlay-fixture resolver-fixture

# ---- 025-B: the functional-ability FEASIBILITY build, RETIRED --------------
# **RETIRED WITH THE GATE IT MEASURED, NOT DELETED.** 025-B needed the
# ASSEMBLED AND LINKED size of the ability, cost, targeting, status and AI
# paths, and built them in isolation behind `ABIL_FEASIBILITY` so the
# production ROM was untouched. Headquarters accepted that measurement and
# authorized the banks, so 025-C adopted `src/world/combat_abil.s` into
# `WORLD_OWN` and removed the gate -- after which this target would link the
# module TWICE and fail at the link rather than measure anything.
#
# It is kept as a recipe that says so, for the reason the retired dispatch
# controls are kept: a target that quietly vanishes is indistinguishable from
# one nobody noticed was stale. The figures it produced are the 025-B record in
# `docs/milestones/M2F5_FEASIBILITY.md`.
abil-feasibility:
	@echo "RETIRED: combat_abil.s is in WORLD_OWN as of 025-C, and the"
	@echo "ABIL_FEASIBILITY gate is gone. The 025-B figures stand in"
	@echo "docs/milestones/M2F5_FEASIBILITY.md. Build the production ROM"
	@echo "with 'make world' instead."
	@false

# ----------------------------------- the M1 world-engine baseline package ---
# ASSIGNMENT 015-A SECTION 14. A NEW, DEDICATED DIRECTORY. `release/` holds
# the frozen accepted M0 diagnostic artifact and `release-demo/` holds the
# owner-validated M1-A demonstration package; §14 requires BOTH be preserved
# without modification, and `tools/make_engine_release.py` refuses to write to
# either.
#
# It also refuses to package a production ROM whose SHA-256 is not the
# owner-accepted one -- §16 -- because a package built from different bytes
# would carry the owner's acceptance onto something they never played.
ENGINE_RELEASE ?= release-engine
engine-package: world world-validate
	$(PYTHON) -I tools/make_engine_release.py --repo . --build $(BUILD) \
	    --out $(ENGINE_RELEASE) --name $(WORLD_NAME)

world-validate: world
	$(PYTHON) -I tools/validate_rom.py --config $(WORLD_CONFIG) \
	    --rom $(WORLD_ROM) --map $(WORLD_MAP) --manifest $(WORLD_MANIFEST)
	$(PYTHON) -I tools/check_determinism.py --rom $(WORLD_ROM) --target world

# --------------------------------------------------------------------- test ---
# THE QUALIFICATION GATE. Everything, including both 36,230-frame stability
# runs. About 39 minutes. Must report zero failures, errors AND skips.
#
# JRPG_QUICK IS EXPLICITLY UNSET, not merely left unmentioned. Assignment
# 008-C.2 §17: the gate did not SET the variable, but it inherited whatever
# the surrounding environment had, so `JRPG_QUICK=1 make test` ran the gate
# with both stability runs skipped and reported `OK (skipped=3)` -- a gate
# that silently skips its two most expensive tests is worse than no gate,
# because it looks like one. `unset` rather than `JRPG_QUICK=` because an
# empty assignment still exports the name, and the guard should be robust to
# tests/support.py ever widening its test from `== "1"` to "is set". The
# effective behaviour is checked by HostRunTiers, which runs THIS recipe with
# JRPG_QUICK=1 in its parent environment -- not by grepping this file.
# **A GATE TARGET MUST BUILD THE FIXTURES, NOT JUST `build`.** Every gate
# target depended on `build` alone, and the seven test-only fixtures are built
# only by `test-fixtures`, which only `all` invoked. The sessions raise
# `SkipTest` when a fixture artifact is MISSING, and a gate run reports zero
# skips -- so the project was protected against an absent fixture and not at
# all against a STALE one. `build/jrpg-overlay-fixture.nes` had not been
# rebuilt since before the M2-F.3 branch point, and
# `EmulatedOverlayOwnershipWindow` had been passing against an artifact from
# an unknown commit; rebuilding it turned the test red immediately. A stale
# artifact is not a passing test.
test: build test-fixtures
	unset JRPG_QUICK; $(PYTHON) -I -m unittest discover -s tests -t tests -v

# THE ITERATION LOOP. Everything except the two stability runs, which are 25 of
# the gate's 39 minutes for 2 of its ~480 tests. About 14 minutes.
#
# It REPORTS ITS SKIPS, so it cannot be mistaken for the gate. Use it while
# changing code; run `make test` once, at the end, for the gate.
test-quick: build test-fixtures
	JRPG_QUICK=1 $(PYTHON) -I -m unittest discover -s tests -t tests -v

# THE PARALLEL QUALIFICATION GATE. The same complete inventory as `test`,
# across GATE_WORKERS processes. Assignment 008-C.3.
#
# IT DOES NOT REPLACE `test`. The serial gate stays authoritative and is the
# diagnostic fallback -- when a parallel run fails, reproduce it serially
# before believing anything about it. `HostGateTargets` asserts the serial
# gate still runs the suite directly and does not delegate here.
#
# `unset JRPG_QUICK` for the same reason the serial gate has it: inheriting
# the variable would skip the three 36,230-frame stability runs and report a
# passing gate. The runner ALSO strips it per worker and fails if any worker
# reports having seen it, so the protection is in two places independently.
#
# Fail-closed: a worker that crashes, exits non-zero, skips a test, leaves no
# result file or leaves an incomplete one fails the gate, and so does any
# THE PRE-GATE. Run this after EVERY change and before the gate, once.
#
# **023-D SPENT ABOUT TWO AND A HALF HOURS OF GATE TIME LEARNING THINGS THIS
# CATCHES IN SECONDS.** Of the failures the full gate reported across that
# assignment, four were in `test_host_*` -- which runs in EIGHT SECONDS -- and
# the rest were in the battle, scheduler, closure and resolver suites. Exactly
# one, an order-dependent DEFEND test, genuinely required the parallel runner.
# A 35-minute run per failure is not a qualification strategy; it is a slow
# way to read a test name.
#
# The host suite is the highest-yield second of the lot: it checks the resource
# ledger records, every negative control's patch still applying, every test
# class named in the docs resolving, and the Makefile's own invariants. Three
# separate 023-D gate runs failed on exactly those.
#
# This is NOT a substitute for the gate -- it skips the three 36,230-frame
# stability runs and every suite not listed -- and it reports what it skipped
# so it cannot be mistaken for one.
PREGATE_SUITES := test_host_assets test_host_gate_runner test_host_memory_map \
                  test_host_npc test_host_reference_emulator test_host_rom \
                  test_host_signatures test_host_world \
                  test_emulated_resolver test_emulated_battle \
                  test_emulated_combat test_emulated_closure \
                  test_emulated_scheduler
test-pregate: build test-fixtures
	@echo "PRE-GATE: host suites + the battle/combat/resolver/scheduler/closure"
	@echo "          emulated suites. NOT the gate: no stability runs, and"
	@echo "          suites outside the list are not run."
	cd tests && unset JRPG_QUICK; $(PYTHON) -m unittest -q $(PREGATE_SUITES)
	@echo "PRE-GATE PASSED -- now run the gate ONCE."

# inventory that does not reconcile exactly.
# **SIX, NOT FOUR, AND THE FIGURE IS MEASURED.** The 027-R1 gate ran 1,662
# tests in 2,613 s wall across four workers -- 9,558 CPU-seconds on an
# EIGHT-core host with a 114 MB peak, so half the machine sat idle for
# three quarters of an hour. The partitioner deals the quick-guarded long
# runs one per worker before anything else, so more workers also spreads the
# three 36,230-frame stability runs further apart rather than merely slicing
# the short tests thinner. The floor is the longest single test, not the
# worker count. Override with `make test-parallel GATE_WORKERS=n` on a
# smaller host; the serial `make test` is unchanged and remains the
# reference.
GATE_WORKERS ?= 6
test-parallel: build test-fixtures
	unset JRPG_QUICK; $(PYTHON) -I tools/gate_runner.py \
	    --workers $(GATE_WORKERS) --outdir $(BUILD)/gate-parallel

# The canonical inventory the parallel gate partitions, for inspection.
test-inventory:
	$(PYTHON) -I tools/gate_runner.py --list

validate: build
	$(PYTHON) -I tools/validate_rom.py --config $(CONFIG) --rom $(ROM) \
	    --map $(MAP) --manifest $(MANIFEST)
	$(PYTHON) -I tools/check_determinism.py --rom $(ROM)

timing: build
	$(PYTHON) -I tools/measure_timing.py --rom $(ROM) --map $(MAP) --dbg $(DBG)

# Independent emulator cross-check. jsnes is deliberately NOT a project
# dependency: it is installed out of tree, and this target says so and exits 0
# when it is absent, so a missing optional tool never fails the build.
MESEN_IMAGE ?= nes-jrpg-mesen:2.1.1
JSNES_DIR ?= /tmp/jsnes-check/node_modules/jsnes
crosscheck: build
	@if [ ! -f "$(JSNES_DIR)/src/index.js" ]; then \
	  echo "jsnes not installed; skipping the independent cross-check."; \
	  echo "to enable it, run:"; \
	  echo "  mkdir -p /tmp/jsnes-check && cd /tmp/jsnes-check && npm --registry=https://registry.npmjs.org install jsnes@3.1.0"; \
	else \
	  node tools/crosscheck/jsnes_crosscheck.mjs $(ROM) "$(JSNES_DIR)/src/index.js" \
	    "$$($(PYTHON) -I tools/dump_symbols.py --map $(MAP) --dbg $(DBG))"; \
	fi

# Independent emulator verification under containerised Mesen 2. Skips cleanly
# when docker or the image is unavailable, so a missing optional tool never
# fails the build. See docs/hardware/EMULATOR_ENVIRONMENT.md.
mesen-verify: build
	@tools/container/mesen.sh verify || \
	  { echo "mesen-verify unavailable or failed (see the message above)"; exit 1; }

mesen-capture: build
	@tools/container/mesen.sh capture

# ------------------------------------------------- reference emulator config ---
# Regenerate the pinned settings file from the contract and check it. The
# generator is deterministic and rewrites the file only when the value changed,
# so this is safe to run at any time. See docs/architecture/REFERENCE_EMULATOR.md.
REF_DIR  := config/reference-emulator
CONTRACT := $(REF_DIR)/contract.json
SETTINGS := $(REF_DIR)/settings.json
reference-config:
	$(PYTHON) -I tools/container/build_reference_settings.py \
	    --contract $(CONTRACT) --out $(SETTINGS)
	$(PYTHON) -I tools/container/validate_config.py \
	    --contract $(CONTRACT) --settings $(SETTINGS)

# The full Mesen qualification suite: every diagnostic screen, the self-tests,
# PPU access timing with its controls, controller-driven integration, native
# save persistence across independent emulator processes, a representative
# session, and the long stress run. Evidence lands under build/evidence,
# separated by execution mode.
#
# KNOWN BLOCKER: a Mesen process in this container exits 255 after about 100
# seconds of wall clock, so the sustained stress item cannot currently
# complete. Run tools/container/ceiling_probe.sh to diagnose it;
# mesen-qualify-quick runs everything that fits inside the ceiling.
#
# 109,000 frames, not 108,000: NTSC is 60.0988 fps, so 108,000 frames is three
# seconds short of the required 30 emulated minutes.
EVIDENCE ?= build/evidence
STRESS_FRAMES ?= 109000
mesen-qualify: build reference-config
	$(PYTHON) -I tools/container/qualify.py --out $(EVIDENCE) \
	    --stress-frames $(STRESS_FRAMES)

mesen-qualify-quick: build reference-config
	$(PYTHON) -I tools/container/qualify.py --out $(EVIDENCE) \
	    --only probe --only config --only screens --only diag \
	    --only integration --only guard --only save --only transport

# Copy qualification evidence out of build/ into the committed evidence/ tree.
# Run this after a qualification run and BEFORE `make clean`, which destroys
# build/. make_release.py packages from evidence/, never from build/, so the
# release does not depend on files that disappear.
preserve-evidence:
	$(PYTHON) -I tools/preserve_evidence.py --build $(BUILD) --out evidence

# The validation package handed to the project owner. Committed to the
# repository as a deliberate exception to "generated files are not committed":
# it is a deliverable the owner must be able to obtain without a toolchain.
# Requires the committed evidence/ tree; see preserve-evidence above.
release-package: build validate
	$(PYTHON) -I tools/make_release.py --build $(BUILD) --out release

release: build validate test
	@$(PYTHON) -I tools/make_manifest.py --config $(CONFIG) --rom $(ROM) \
	    --prg $(PRG) --chr $(CHR) --map $(MAP) --out $(MANIFEST) \
	    --ca65 $(CA65) --ld65 $(LD65) --print-hashes

toolchain-version:
	@$(CA65) --version 2>&1 || true
	@$(LD65) --version 2>&1 || true

# Mesen runs as root in its container and leaves root-owned files in the scratch
# directory, which the host user cannot delete. Remove those from inside a
# container first, when docker is available.
clean:
	@if [ -d $(BUILD)/mesen ] && command -v docker >/dev/null 2>&1 \
	   && docker image inspect $(MESEN_IMAGE) >/dev/null 2>&1; then \
	  docker run --rm -v "$(CURDIR)/$(BUILD)/mesen:/scratch" $(MESEN_IMAGE) \
	    sh -c 'rm -rf /scratch/..?* /scratch/.[!.]* /scratch/*' >/dev/null 2>&1 || true; \
	fi
	rm -rf $(BUILD)

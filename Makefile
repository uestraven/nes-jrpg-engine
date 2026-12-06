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

INCDIRS := src src/hardware src/hardware/mapper src/runtime src/diagnostics $(GEN)
CA65FLAGS := --cpu 6502 -g -t none $(addprefix -I ,$(INCDIRS)) \
             --bin-include-dir $(GEN)

.PHONY: all build test validate release clean generated toolchain-version timing \
        crosscheck mesen-verify mesen-capture release-package \
        reference-config mesen-qualify mesen-qualify-quick preserve-evidence

all: build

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

# --------------------------------------------------------------------- test ---
test: build
	$(PYTHON) -I -m unittest discover -s tests -t tests -v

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

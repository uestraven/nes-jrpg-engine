; -----------------------------------------------------------------------------
; oamdma.inc -- the one definition of the OAM DMA sequence.
;
; INCLUDED BY BOTH engine.inc AND world.inc, because the two ROM targets
; declare their RAM separately but share this hardware sequence, and the two
; callers live on opposite sides of that split:
;
;   * the NMI handler in src/runtime/frame.s, which includes engine.inc;
;   * load_scene in src/world/demo.s, which includes world.inc.
;
; A copy in each would be this project's seventh duplicated-definition defect.
; The guard below makes the double include harmless.
; -----------------------------------------------------------------------------

.ifndef OAMDMA_INC
OAMDMA_INC = 1

; -----------------------------------------------------------------------------
; OAM_DMA_NOW -- copy the composed OAM shadow into the PPU's sprite memory and
; consume `oam_dirty`. Clobbers A. OAMADDR is set to 0 first, as the DMA starts
; from whatever OAMADDR holds.
;
; A MACRO AND NOT A ROUTINE, DELIBERATELY. There are two callers and they are
; both timing-sensitive in different ways:
;
;   * the NMI handler, where the DMA's 513-or-514 cycles sit in a vertical
;     blank of 2,273 and a `jsr`/`rts` pair would add 12 cycles to the
;     measured NMI-entry-to-last-PPU-write window that invariant 5 governs;
;   * `load_scene`, in forced blank, where nothing is timing-critical.
;
; Inlining via a macro gives ONE definition with no call overhead, so the
; vertical-blank cost is unchanged while the two sites cannot drift apart.
; This project has had six defects from a constant or a format being written
; down twice; a hand-copied DMA sequence would be the seventh waiting.
;
; THIS IS NOT A SECOND OAM PATH. Both expansions move the SAME shadow buffer
; that `src/world/metasprite.s` composes, and both consume the SAME
; `oam_dirty` flag that is its publication interface. The rule in CLAUDE.md
; section 6b forbids a second way of getting sprites on screen, not a second
; moment at which the one way may run.
;
; THE DIAGNOSTIC ROM DOES NOT EXPAND THIS. The stale-OAM defect is in the
; production transition path, and the diagnostic ROM is an accepted release
; artifact whose bytes a test pins -- so the flush lives in `load_scene`
; rather than in the shared `ppu_render_on`, and the diagnostic ROM is
; byte-identical apart from its build identifier.
; -----------------------------------------------------------------------------
.macro OAM_DMA_NOW
        lda #0
        sta OAMADDR
        lda #>oam_buffer            ; page $02
        sta OAMDMA
        lda #0
        sta oam_dirty               ; consumed
.endmacro

.endif

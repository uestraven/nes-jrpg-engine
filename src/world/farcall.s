; -----------------------------------------------------------------------------
; farcall.s -- the fixed-bank far-call trampoline.
;
; M2-A, assignment 017 section 4. THE MINIMUM REUSABLE BANK-SWITCHED EXECUTION
; CONVENTION, and deliberately nothing more. It is not a banking framework:
; there is one entry point, one calling convention, and no relocation,
; overlaying or paging of anything that already exists.
;
; THE PROBLEM IT SOLVES. Banks 62 and 63 are the only always-mapped code
; space, 16,384 bytes, of which 9,739 are used. Banks 2-61 are 480 KiB that no
; code could execute from, because invariant 11 requires code in a switchable
; bank to run only while that bank is in window A ($8000-$9FFF) and nothing
; put it there and took it away again safely. This does that.
;
; WHERE IT LIVES AND WHY. Segment WORLD2, which the world link profile places
; in PRG bank 63 -- FIXED. A trampoline in a switchable bank could not restore
; the bank it switched away from, because the instruction doing the restoring
; would vanish with the bank. Section 4 asks for bank 63 preferably and this
; is the stronger reason: it is the only place it can correctly be.
;
; -----------------------------------------------------------------------------
; THE ABI
;
;   In     far_bank   the target PRG bank, 2..61
;          far_addr   the target address, $8000..$9FFF, little endian
;          tmp0-tmp7  arguments, by the ordinary main-thread scratch contract
;          Y          an argument, if one register is enough
;
;   Out    A          whatever the callee returned in A
;          C          whatever the callee returned in C -- PRESERVED
;          Z, N       reflect the returned A, NOT the callee's own Z and N
;          X, Y       CLOBBERED
;
;   Owns   far_retv   one byte, this routine's alone
;
; A AND X ARE NOT ARGUMENT REGISTERS, and that is a consequence rather than a
; choice: `mmc3_set_prg_a` runs BEFORE the callee and clobbers both. Y
; survives the switch, so Y is the one register argument available. Anything
; more goes in tmp0-tmp7, which is how the rest of this codebase passes
; arguments anyway.
;
; C IS PRESERVED, and that is worth knowing because it is this codebase's
; idiom for a boolean return -- `stream_queue_bytes` already works that way.
; Nothing between the callee's `rts` and this routine's `rts` touches the
; carry: `sta`, `pla`, `jsr`, `lda` and `mmc3_set_bank`'s own body are all
; carry-transparent.
;
; -----------------------------------------------------------------------------
; NESTING
;
; SAFE, AND THE REASON IS THAT THE OUTGOING BANK LIVES ON THE STACK. A
; variable would be overwritten by an inner call and the outer call would
; restore the wrong bank -- which is the obvious way to write this and is
; wrong. `far_retv` is a variable and is nesting-safe for the opposite reason:
; it is written only AFTER the callee has returned, so an inner call has
; finished with it before an outer call touches it.
;
; Depth is bounded by the stack, and the cost is measured:
; docs/architecture/BANKED_EXECUTION.md section 5.
;
; -----------------------------------------------------------------------------
; INTERRUPT SAFETY
;
; AN NMI DURING A FAR CALL IS HARMLESS, including during the bank-switching
; sequence itself, and that rests on three properties of the handler that are
; already invariants:
;
;   * it executes only from fixed banks -- it is linked into bank 63 and
;     reaches nothing else;
;   * it reads no resource through window A or window B -- `queue_flush` reads
;     RAM, `input_poll` reads $4016, `apu_tick` touches the APU;
;   * INVARIANT 3: it writes no MMC3 register. This is what makes the
;     $8000/$8001 bank-select/bank-data pair safe without masking interrupts,
;     and it is why an NMI landing BETWEEN those two writes cannot corrupt the
;     switch.
;
; It follows that the handler preserves the banked execution context without
; doing anything: it saves A, X and Y, touches none of far_bank, far_addr or
; far_retv, and leaves window A alone.
;
; THIS IS A CONSTRAINT ON FUTURE WORK, NOT JUST A PROPERTY OF TODAY. No code
; in a switchable bank may ever be called from the NMI, and the NMI must never
; read through a PRG window. An audio driver reading sequence data through
; window A would break the convention for everything.
;
; -----------------------------------------------------------------------------
; WHAT THE CALLEE MAY AND MAY NOT DO
;
;   MAY   read its own bank's data at $8000-$9FFF -- code and data in the same
;         bank is the simplest arrangement and the one to prefer
;         call fixed-bank services in banks 62 and 63 with an ordinary `jsr`
;         use tmp0-tmp7 as its own scratch
;         make further far calls
;
;   MAY NOT
;         read the tileset through window A. The tileset is what this call
;         switched OUT, and it is not resident while the callee runs
;         write an MMC3 register. Mapper ownership is unchanged: R0 is the
;         water animation's, R1-R5 are the CHR mapping, R6 is this routine's
;         for the duration of the call, and R7 -- window B, the maps -- is
;         untouched and stays untouched
;         rely on A, X or Y on entry except Y
;         be called from the NMI
;
; -----------------------------------------------------------------------------
; VALID RANGES
;
;   far_bank   2..61. Bank 0 is the tileset and bank 1 the maps -- switching
;              to either would "work" and is a resource bank, not code.
;              62 and 63 are the fixed banks and are already addressable with
;              an ordinary `jsr`; routing a fixed-bank call through here would
;              switch window A pointlessly.
;   far_addr   $8000..$9FFF. Every switchable bank is linked at $8000 and
;              window A is 8 KiB.
;
; NEITHER IS CHECKED AT RUN TIME, and that is deliberate: a check would cost
; cycles on every call to catch a programming error, and the range is a
; property of the call site rather than of the data. `HostBankedExecutionAbi`
; checks the documented range against the ROM configuration, and
; `tools/break_farcall_wrong_bank.py` is the negative control that shows what
; an out-of-range bank does. Known limitation, recorded in
; BANKED_EXECUTION.md section 8.
;
; Clobbers A, X, Y, far_retv. Preserves C. Does not touch tmp0-tmp7.
; -----------------------------------------------------------------------------

.include "world.inc"

.segment "WORLD2"

; -----------------------------------------------------------------------------
; far_call -- call `far_addr` with bank `far_bank` resident in window A.
; -----------------------------------------------------------------------------
.proc far_call
        ; ---- save the OUTGOING bank, on the stack ----
        ; From the mapper shadow, which `mmc3_set_bank` maintains and which is
        ; the authoritative record of what R6 holds. Reading the register is
        ; not an option: MMC3 bank registers are write-only.
        lda mmc3_banks + MMC3_R_PRG_A
        pha

        ; ---- switch window A to the target bank ----
        ; An NMI anywhere in here is safe; see the header.
        lda far_bank
        jsr mmc3_set_prg_a

        ; ---- the callee ----
        jsr far_thunk

        ; ---- restore ----
        ; The callee's A is stashed first because `pla` and `mmc3_set_prg_a`
        ; both destroy it. X and Y are already gone by contract.
        sta far_retv
        pla
        jsr mmc3_set_prg_a
        lda far_retv            ; Z and N now reflect the return value
        rts
.endproc

; -----------------------------------------------------------------------------
; far_thunk -- the indirect jump, in a fixed bank.
;
; A SEPARATE ROUTINE SO THAT THE CALLEE'S `rts` RETURNS HERE and `far_call`
; can regain control to restore the bank. Jumping indirectly from `far_call`
; itself would hand the callee `far_call`'s own return address and the bank
; would never be restored -- which is precisely what
; `tools/break_farcall_no_restore.py` demonstrates.
; -----------------------------------------------------------------------------
.proc far_thunk
        ; THE 6502 `jmp (abs)` PAGE BUG. On an NMOS 6502, `jmp ($xxFF)` reads
        ; the high byte from $xx00 rather than from $xx00+256. far_addr is in
        ; BSS at a link-time address, so the hazard is excluded at build time
        ; rather than hoped about.
        .assert (<far_addr) <> $FF, error, "far_addr straddles a page boundary: jmp (abs) would read its high byte from the wrong address. Move it in ram_world.s."
        jmp (far_addr)
.endproc

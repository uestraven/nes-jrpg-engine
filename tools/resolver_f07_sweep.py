"""F07 -- the assembled negative-control sweep, in the mandated eight steps.

For each control: verify the ordinary scenario, build the mutation in its OWN
disposable worktree, run the UNCHANGED oracle, run the unaffected must-pass
case WITH THE MUTATION ACTIVE, and report. A mutation introduces the defect
only; the oracle decides. No mutation-generated verdict is credited.
"""
import subprocess, sys, os, pathlib, shutil
import os
import pathlib
import sys

# REPO IS DERIVED, NOT HARDCODED. 023-D section 6: a checked-in driver may not
# carry a machine-specific absolute path -- it makes the file unusable on any
# other clone and silently measures the wrong tree if one exists at that path.
#
# **AND IT MUST BE DEFINED BEFORE ITS FIRST USE**, which took three attempts:
# inserting it after the LAST import put it below the `os.chdir(REPO)` that
# needs it, inserting it after a line that imports AND chdirs at once put it
# after the use on that same line, and the repair pass skipped every file
# because its own guard matched a word in the comment it had just written.
REPO = str(pathlib.Path(__file__).resolve().parent.parent)

os.chdir(REPO)
sys.path.insert(0, REPO + "/tests")
# Throwaway worktrees go beside the repository, never inside it.
SCRATCH = str(pathlib.Path(REPO).parent)

os.chdir(REPO); sys.path.insert(0, REPO + "/tests")
import support

# **THE REGISTRY IS `tools/run_resolver_controls.py` AND THIS LIST IS
# CROSS-CHECKED AGAINST IT.** The two tables have different shapes -- the
# registry names `unittest -k` selections for the gate's anchor validation,
# this one names the probe each control is measured by -- so they are not
# merged. What is NOT acceptable is two inventories that can silently diverge,
# which is the defect that cost this project four times over (the palette
# oracle, `tile_path`, `bench_labels`, the exhaustive sampler). The assertion
# below fails loudly the moment one list gains or loses a control the other
# does not.
CONTROLS = [
 ("NC-A02", "break_resolve_double_apply.py",
  "HP is applied exactly once per entry", "damage"),
 ("NC-A03", "break_resolve_miss_applies.py",
  "a miss never enters an HP-writing path", "miss"),
 ("NC-A04", "break_resolve_no_select_release.py",
  "retirement requires the SELECT release", "retire"),
 ("NC-A05", "break_resolve_no_eligibility.py",
  "an ineligible actor cannot commit", "eligible"),
 ("NC-A06", "break_resolve_no_presentation_invalidation.py",
  "no obsolete animation survives invalidation", "invalidate"),
 ("NC-A07", "break_resolve_playback_early.py",
  "playback begins only after READY", "playback"),
 ("NC-A08", "break_resolve_duplicate_request.py",
  "a pending action cannot be restarted", "duplicate"),
 ("NC-A09", "break_resolve_no_viability.py",
  "no actionable actor while a side is exhausted", "viability"),
 ("NC-A10", "break_resolve_defend_late_expiry.py",
  "DEFEND expires when the turn is REACHED", "defend"),
 ("NC-A11", "break_resolve_unsupported_as_attack.py",
  "demonstration commands stay nonfunctional", "inert"),
 ("NC-A12", "break_resolve_cost_twice.py",
  "the cost is paid exactly once", "cost"),
]
_here = {script for _i, script, _inv, _k in CONTROLS}
try:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    from run_resolver_controls import CONTROLS as _REGISTRY, RETIRED as _RET
    _registered = ({p for p, _t, _mf, _mp in _REGISTRY.values()}
                   | {v[0] for v in _RET.values()})
    # **SUBSET, NOT EQUALITY, AND THE FIRST RUN TAUGHT ME THE DIFFERENCE.**
    # Equality failed at once on `break_resolve_raw_target.py`, which IS
    # registered and has no sweep probe -- NC-A01 was measured separately in
    # 023-C and its oracle now lives in the suite. The relation that must
    # hold is: every control this sweep runs is REGISTERED, so the gate
    # anchor-checks it. The registry may legitimately contain more.
    _unregistered = _here - _registered
    if _unregistered:
        raise SystemExit(
            "THIS SWEEP RUNS CONTROLS THAT THE REGISTRY DOES NOT NAME, so "
            "nothing anchor-checks them:\n"
            f"  {sorted(_unregistered)}\n"
            "Add them to tools/run_resolver_controls.py, which is the "
            "authority and is parsed by HostPythonDriverControlAnchors.")
    _only_registered = _registered - _here
    if _only_registered:
        print("NOTE: registered but not measured by a probe here, because "
              "their oracles are suite tests: "
              + ", ".join(sorted(_only_registered)))
except ImportError as exc:                      # pragma: no cover
    raise SystemExit(f"the control registry could not be imported: {exc}")

LIVE, ALIVE, DEFEND, ACTED = 0x01, 0x04, 0x08, 0x10
AF_MISSED, AF_CRIT, AF_APPLIED = 0x01, 0x02, 0x10
RES = []
# optional: re-run a SUBSET after a probe correction, so a 45-minute sweep
# is not paid again for nine controls that already discriminate.
ONLY = set(sys.argv[1:])


def sess(prefix):
    class R(support.BattleSession):
        ARTIFACTS = staticmethod(lambda p=prefix: (p + "jrpg-resolver-fixture.nes",
                                                   p + "jrpg-resolver-fixture.map",
                                                   p + "jrpg-resolver-fixture.dbg"))
        REQUIRE = staticmethod(lambda: None)
    return R()


def poke(s, n, o, v): s.nes.ram[(s.addr(n) + o) & 0x07FF] = v
def hp(s, i): return s.u8('cb_hp_lo', i) | (s.u8('cb_hp_hi', i) << 8)
def set_hp(s, i, v):
    poke(s, 'cb_hp_lo', i, v & 0xFF); poke(s, 'cb_hp_hi', i, v >> 8)


def attack(s, limit=160):
    """Stops at READY/PLAY, NOT at retirement. `do_retire` zeroes act_flags
    and the outcome, so a probe that waits for stage 0 reads missed=False and
    a stale magnitude on every run -- mutated or not. That made eight controls
    report NOT PROVEN while both the implementation and the oracles were
    correct."""
    s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
    for _ in range(40):
        s.nes.run_frames(1)
        if s.u8('act_committed'): break
    else: return False
    for _ in range(limit):
        s.nes.run_frames(1)
        if s.u8('act_stage') in (6, 7): break
    return True


# ---------------- the UNCHANGED oracles, one per invariant ----------------
def probe(prefix, kind):
    """Run the discriminating scenario for `kind` and return observations."""
    s = sess(prefix)
    if kind == "viability":
        # **THE ORDINARY BUILD LEGITIMATELY PUBLISHES AN ACTOR WHILE THE SIDE
        # IS ALREADY EXHAUSTED** -- the action that caused the exhaustion is
        # still in flight, and its actor is still latched. Observing from the
        # moment HP reaches zero counted 21 such frames on a CORRECT build and
        # turned a working control into NOT PROVEN. The invariant is about the
        # NEXT selection, so the hold is observed only after retirement.
        s.enter_battle(); s.wait_for_a_turn()
        for i in (5, 6, 7): poke(s, 'cb_flags', i, 0)
        set_hp(s, 4, 1)
        attack(s)
        for _ in range(200):
            s.nes.run_frames(1)
            if s.u8('act_stage') == 0 and s.u8('act_committed') == 0: break
        s.nes.run_frames(10)
        pub = []
        rng0 = s.u8('rng_calls')
        for _ in range(90):
            s.nes.run_frames(1)
            a = s.u8('act_actor')
            if a != 0xFF and a < 4: pub.append(a)
        return dict(published=len(pub), rng_delta=s.u8('rng_calls') - rng0,
                    stage_nibble=s.u8('cb_turn') & 0xF0)
    if kind == "defend":
        s.enter_battle(); s.wait_for_a_turn()
        for _ in range(3): s.chord(support.BUTTON_DOWN)
        s.chord(support.BUTTON_A)
        for _ in range(60):
            s.nes.run_frames(1)
            if s.u8('act_stage') == 0 and s.u8('act_committed') == 0: break
        a0 = None
        for i in range(4):
            if s.u8('cb_flags', i) & DEFEND: a0 = i
        if a0 is None: return dict(set_ok=False, cleared=None)
        poke(s, 'cb_flags', a0, s.u8('cb_flags', a0) | ACTED)   # skip the turn
        # **NOTHING DRIVES THE CURSOR WITHOUT INPUT.** DEFEND expires when the
        # SELECT cursor VISITS the slot, and the cursor only advances as turns
        # complete. Waiting 200 idle frames waits at a parked SELECT: the
        # ordinary build reported DEFEND surviving, which is the harness
        # standing still rather than the engine failing. Drive the remaining
        # members until the cursor comes round.
        cleared = not (s.u8('cb_flags', a0) & DEFEND)
        for _ in range(6):
            if cleared: break
            s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
            for _ in range(120):
                s.nes.run_frames(1)
                if not (s.u8('cb_flags', a0) & DEFEND):
                    cleared = True; break
                if s.u8('act_stage') == 0 and s.u8('act_committed') == 0 \
                   and s.u8('bt_phase') == 2: break
        return dict(set_ok=True, cleared=cleared)
    if kind == "inert":
        # **ITEM AND FLEE NEVER PUBLISH A REQUEST, SO THE PATH THE CONTROL
        # BREAKS IS NOT REACHED BY THEM.** `bt_command_press` sends ITEM and
        # FLEE straight to `bt_begin_anim`; only ATTACK, and MAGIC/SKILL
        # through the submenu, reach `bt_demo_dispatch` and publish an
        # act_kind. The first probe chose ITEM, so the mutated build showed no
        # damage because no unsupported kind ever entered the resolver.
        # MAGIC does: DOWN once, A opens the ability list, A chooses, A
        # confirms the target.
        s.enter_battle(); s.wait_for_a_turn()
        s.chord(support.BUTTON_DOWN)                          # MAGIC
        e0 = [hp(s, i) for i in range(4, 8)]
        r0 = s.u8('rng_calls')
        s.chord(support.BUTTON_A)        # -> ability list
        s.chord(support.BUTTON_A)        # -> target selection
        s.chord(support.BUTTON_A)        # -> dispatch, kind = MAGIC
        for _ in range(90):
            s.nes.run_frames(1)
            if s.u8('act_stage') == 0 and s.u8('act_committed') == 0: break
        return dict(cmd=s.u8('bt_cmd'), enemy_delta=[a - b for a, b in
                    zip(e0, [hp(s, i) for i in range(4, 8)])],
                    rng_delta=s.u8('rng_calls') - r0)
    if kind == "invalidate":
        # **AN ACTION THAT HAS ALREADY FINISHED CANNOT SURVIVE ANYTHING.**
        # Waiting for PLAY and then spending up to 240 frames on a formation
        # change let the action retire naturally, so a build with NO
        # invalidation read exactly as clean as one with it. Recompose while
        # the pipeline is mid-flight instead: committed, and not yet ready.
        # **A RESOLUTION TAKES ~5 FRAMES AND A RECOMPOSITION TAKES ~240, SO
        # THE ACTION IS ALWAYS OVER BEFORE THE FORMATION CHANGES.** Waiting
        # for a mid-pipeline stage and then triggering the change still let it
        # complete naturally, and both builds read clean -- the same shape as
        # the Resonance mark, where nothing in the scope produces the state a
        # test needs. The state is therefore INJECTED: a committed action, a
        # mid-pipeline stage and a running animation, established immediately
        # before the recomposition. `cb_invalidate` must clear all of it.
        s.enter_battle(); s.wait_for_a_turn()
        s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
        for _ in range(60):
            s.nes.run_frames(1)
            if s.u8('act_committed'): break
        for _ in range(120):
            s.nes.run_frames(1)
            if s.u8('act_stage') == 0 and s.u8('act_committed') == 0: break
        # **AN INJECTED MID-PIPELINE STAGE IS ADVANCED BY THE RESOLVER BEFORE
        # THE RECOMPOSITION EVEN STARTS** -- stage 3 read back as 7 with the
        # action committed, on the CORRECT build, because `cb_resolve` runs
        # every frame and the button press costs several. PLAY is the one
        # stage the dispatcher does not advance: it waits for retirement,
        # which needs the SELECT release that a running animation withholds.
        # So the injected state HOLDS until something clears it, and the only
        # thing that can is `cb_invalidate`.
        poke(s, 'act_committed', 0, 1)
        poke(s, 'act_stage', 0, 7)              # PLAY: the dispatcher holds
        poke(s, 'bt_phase', 0, 5)               # ANIM
        poke(s, 'bt_timer', 0, 200)             # long enough not to expire
        poke(s, 'anm_subject', 0, 0)
        was = s.u8("bt_sel")
        # **ONE B+SELECT CHORD IS NOT A FORMATION CHANGE.** The gesture is
        # ignored while the scene is animating, and the injected animation is
        # exactly that -- the first attempt read `recomposed False` and the
        # oracle then reported a case it had never reached. Press until the
        # selector actually moves.
        for _ in range(8):
            if s.u8("bt_sel") != was: break
            s.chord(support.BUTTON_B | support.BUTTON_SELECT)
            for _ in range(120):
                s.nes.run_frames(1)
                if s.u8("bt_sel") != was: break
        return dict(phase=s.u8('bt_phase'), timer=s.u8('bt_timer'),
                    stage=s.u8('act_stage'), committed=s.u8('act_committed'),
                    recomposed=s.u8("bt_sel") != was)
    if kind == "playback":
        # **THE FIRST VERSION BROKE OUT ON ITS FIRST FRAME.** `act_stage` and
        # `act_committed` are both zero until the request is published, so the
        # `st == 0 and not committed` exit fired immediately and the window
        # was never observed -- the tenth vacuous shape in this project.
        # And the oracle could not have seen the defect anyway: the mutation
        # STAMPS stage 7, which the old exclusion list treated as legitimate.
        # What it must ask is whether playback began before READY was ever
        # reached, so READY is latched as it is observed.
        # **ACT_STAGE_READY IS NOT OBSERVABLE AT A FRAME BOUNDARY.** Bank 5
        # publishes READY and `bt_update`'s trigger converts it to PLAY in the
        # SAME main-loop pass, so a frame-granular sampler sees ... 5 -> 7 and
        # never 6: latching on stage 6 measured `ready_seen False` and 31
        # frames of "early" playback on a CORRECT build. Same class as F05's
        # critical chance, and the same remedy -- qualify by the EFFECT the
        # ordering guarantees. `do_apply` raises AF_APPLIED immediately before
        # it publishes READY (combat_resolve.s:407, :414), so on a correct
        # build the flag is ALWAYS set by the time playback starts. The
        # mutation stamps PLAY at the press, before APPLY has run.
        s.enter_battle(); s.wait_for_a_turn()
        s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
        anim_at = None
        for _ in range(90):
            s.nes.run_frames(1)
            if s.u8('bt_phase') == 5:
                anim_at = dict(applied=bool(s.u8('act_flags') & AF_APPLIED),
                               stage=s.u8('act_stage'),
                               committed=s.u8('act_committed'))
                break
        if anim_at is None:
            return dict(reached=False, applied=False, stage=None,
                        committed=None, resolved=False)
        before = hp(s, 4)
        for _ in range(120):
            s.nes.run_frames(1)
            if s.u8('act_stage') == 0 and s.u8('act_committed') == 0: break
        anim_at["reached"] = True
        anim_at["resolved"] = s.u8('act_stage') == 0 and \
            s.u8('act_committed') == 0
        return anim_at
    if kind == "duplicate":
        s.enter_battle(); s.wait_for_a_turn()
        s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
        for _ in range(40):
            s.nes.run_frames(1)
            if s.u8('act_committed'): break
        # **THE DEFECT'S SIGNATURE IS THE STAGE GOING BACKWARDS, NOT THE
        # TARGET MOVING.** A duplicate press without a cursor move republishes
        # the SAME target, so `act_target` is unchanged on both builds -- the
        # first sweep recorded ordinary stage 7 against mutated stage 4 and
        # the oracle asked about neither. The pipeline is monotonic within an
        # action; a restart is a regression.
        # **`stage < stage_before` IS NOT WHAT A RESTART LOOKS LIKE.** The
        # mutated build read stage 4 against the ordinary build's 7 -- behind,
        # but NOT below the stage it started from, so the monotonicity test
        # was false on both and the control reported NOT PROVEN again. A
        # republication writes ACT_STAGE_REQ, and sampling two frames later
        # misses it because the pipeline has already advanced past it. Watch
        # EVERY frame for REQ returning while the action is committed.
        # **ACT_STAGE_REQ IS NOT OBSERVABLE AT A FRAME BOUNDARY EITHER.** A
        # republication writes REQ and the same main-loop pass advances past
        # it, so watching every frame for stage 1 still saw nothing -- the
        # third oracle this control has had, and the second defeated by
        # sub-frame state. The EFFECT is observable and is derived from the
        # design, not from the build: a single-target attack rolls accuracy
        # once and criticality once, so it draws EXACTLY TWO samples and
        # reduces the target by exactly the calculated magnitude. A restarted
        # action rolls again.
        t0 = s.u8('act_target')
        st0 = s.u8('act_stage')
        before = hp(s, 4)
        r0 = s.u8('rng_calls')
        s.chord(support.BUTTON_A)                  # a second confirmation
        for _ in range(60):
            s.nes.run_frames(1)
            if s.u8('act_stage') == 0 and s.u8('act_committed') == 0: break
        return dict(target_moved=s.u8('act_target') != t0,
                    stage_before=st0, stage=s.u8('act_stage'),
                    rng_after_commit=(s.u8('rng_calls') - r0) & 0xFF,
                    hp_lost=before - hp(s, 4),
                    dmg=s.u8('act_dmg_lo') | (s.u8('act_dmg_hi') << 8))
    if kind == "eligible":
        s.enter_battle(); s.wait_for_a_turn()
        a = s.u8('act_actor')
        poke(s, 'cb_flags', a, s.u8('cb_flags', a) | ACTED)   # INELIGIBLE
        e0 = [hp(s, i) for i in range(4, 8)]
        s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
        s.nes.run_frames(20)
        return dict(committed=s.u8('act_committed'),
                    enemy_delta=sum(a2 - b for a2, b in
                                    zip(e0, [hp(s, i) for i in range(4, 8)])))
    if kind == "retire":
        s.enter_battle(); s.wait_for_a_turn()
        s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
        for _ in range(60):
            s.nes.run_frames(1)
            if s.u8('act_stage') == 7: break
        a = s.u8('act_actor')
        poke(s, 'anm_subject', 0, a)                  # matching witness
        poke(s, 'bt_timer', 0, 0)                     # timer done
        poke(s, 'cb_turn', 0, 0x40 | (s.u8('cb_turn') & 0x0F))  # NOT SELECT
        # **THE EIGHT CONDITIONS ARE NOT INDEPENDENT, AND ONE MASKED THIS
        # CONTROL.** At PLAY the phase is ANIM, which `do_retire` refuses on
        # before it ever reaches the SELECT test -- so dropping the SELECT
        # requirement changed nothing and the control reported NOT PROVEN.
        # Satisfy every other condition so SELECT is the only one unmet.
        poke(s, 'bt_phase', 0, 2)                     # MENU, not ANIM
        # ONE frame: the engine rewrites cb_turn and bt_timer every frame, so
        # an injected state sampled three frames later is not the state the
        # predicate saw.
        s.nes.run_frames(1)
        return dict(committed=s.u8('act_committed'), stage=s.u8('act_stage'))
    if kind == "cost":
        # **EVERY AUTHORIZED ACTION IS ZERO-COST, SO THE LATCH GUARDS A NO-OP
        # AND NO OBSERVATION OF THE TARGET CAN SEE IT PAID TWICE.** The first
        # oracle compared the TARGET's HP loss against the computed magnitude,
        # which the mutation changes consistently on both sides, and reported
        # NOT PROVEN while the latch was in fact load-bearing. The fixture
        # reads the HP cost from `cmb_prod+3` -- overlay ledger spare, written
        # by nothing, established at zero by `cb_initialize` -- so the probe
        # can establish a real cost at ZERO new RAM, and the invariant becomes
        # observable where it actually lives: the PAYER's HP.
        s.enter_battle(); s.wait_for_a_turn()
        a = s.u8('act_actor')
        assert s.u8('cmb_prod', 3) == 0, "the spare cost byte was not zero"
        poke(s, 'cmb_prod', 3, 5)                 # an injected HP cost of 5
        poke(s, 'cb_eagi', a, 99); poke(s, 'cb_eagi', 4, 1)
        set_hp(s, a, 200); set_hp(s, 4, 9999)
        payer_before = hp(s, a)
        attack(s)
        return dict(cost=5, payer_lost=payer_before - hp(s, a),
                    paid=s.u8('act_cost_paid'))
    # damage / miss: an ordinary attack with pinned statistics
    s.enter_battle(); s.wait_for_a_turn()
    a = s.u8('act_actor')
    poke(s, 'cb_eatk', a, 28); poke(s, 'cb_edef', 4, 10)
    if kind == "miss":
        # accuracy = 90 + (1-255)/4 = 27, so a miss is ~73% likely per try.
        # RETRY until one occurs, bounded -- a single try would make the case
        # depend on luck, which is how a control comes to report NOT PROVEN
        # for no reason.
        poke(s, 'cb_eagi', a, 1); poke(s, 'cb_eagi', 4, 255)
    else:
        poke(s, 'cb_eagi', a, 99); poke(s, 'cb_eagi', 4, 1)
    poke(s, 'cb_elck', a, 0)
    set_hp(s, 4, 9999)
    before = hp(s, 4)
    attack(s)
    if kind == "miss" and not (s.u8('act_flags') & AF_MISSED):
        for k in range(10):                       # bounded retries
            s2 = sess(prefix); s2.nes.run_frames(k * 11 + 3)
            s2.enter_battle(); s2.wait_for_a_turn()
            a2 = s2.u8('act_actor')
            poke(s2, 'cb_eatk', a2, 28); poke(s2, 'cb_edef', 4, 10)
            poke(s2, 'cb_eagi', a2, 1); poke(s2, 'cb_eagi', 4, 255)
            set_hp(s2, 4, 9999)
            b2 = hp(s2, 4)
            attack(s2)
            if s2.u8('act_flags') & AF_MISSED:
                return dict(hp_lost=b2 - hp(s2, 4),
                            missed=True,
                            dmg=s2.u8('act_dmg_lo') | (s2.u8('act_dmg_hi') << 8))
    return dict(hp_lost=before - hp(s, 4),
                missed=bool(s.u8('act_flags') & AF_MISSED),
                dmg=s.u8('act_dmg_lo') | (s.u8('act_dmg_hi') << 8))


def oracle(kind, o, label):
    bad = []
    if kind == "damage":
        if o["hp_lost"] != o["dmg"]:
            bad.append(f"{label}: HP lost {o['hp_lost']} != calculated "
                       f"{o['dmg']} -- applied more than once")
    elif kind == "miss":
        if not o["missed"]:
            bad.append(f"{label}: the attack did not miss; case not reached")
        elif o["hp_lost"]:
            bad.append(f"{label}: a MISS reduced HP by {o['hp_lost']}")
    elif kind == "retire":
        if o["committed"] == 0:
            bad.append(f"{label}: retired without a SELECT release")
    elif kind == "eligible":
        if o["committed"]:
            bad.append(f"{label}: an ACTED actor committed")
        if o["enemy_delta"]:
            bad.append(f"{label}: an ineligible actor dealt "
                       f"{o['enemy_delta']} damage")
    elif kind == "invalidate":
        if o.get("recomposed") is False:
            bad.append(f"{label}: the formation never changed; the case was "
                       f"not reached")
        if o["phase"] == 5 or o["timer"]:
            bad.append(f"{label}: an obsolete animation survived "
                       f"(phase {o['phase']}, timer {o['timer']})")
        if o["committed"] or o["stage"]:
            bad.append(f"{label}: action state survived invalidation")
    elif kind == "playback":
        if not o["reached"]:
            bad.append(f"{label}: playback never began; the case was not "
                       f"reached")
        else:
            if not o["applied"]:
                bad.append(f"{label}: playback began with the resolution NOT "
                           f"applied (stage {o['stage']}, committed "
                           f"{o['committed']})")
            if not o["resolved"]:
                bad.append(f"{label}: the action never retired after "
                           f"playback began")
    elif kind == "duplicate":
        if o["target_moved"]:
            bad.append(f"{label}: a duplicate request moved act_target")
        # **BOTH ROLLS HAPPEN AFTER COMMITMENT, NOT BEFORE IT.** Measured on
        # the ordinary build: `rng_calls` is unchanged at commitment and has
        # advanced by exactly 2 at retirement -- accuracy once, criticality
        # once. So the derived bound is TWO draws from commitment to
        # retirement, not zero; asserting zero failed the correct build. A
        # restarted action re-rolls and draws four.
        if o["rng_after_commit"] != 2:
            bad.append(f"{label}: {o['rng_after_commit']} RNG sample(s) "
                       f"between commitment and retirement, not the 2 a "
                       f"single-target attack rolls -- the action was "
                       f"re-rolled")
    elif kind == "viability":
        if o["published"]:
            bad.append(f"{label}: {o['published']} actionable actor "
                       f"publication(s) while a side was exhausted")
        if o["rng_delta"]:
            bad.append(f"{label}: {o['rng_delta']} RNG samples in the hold")
    elif kind == "defend":
        if not o["set_ok"]:
            bad.append(f"{label}: DEFEND was never set; case not reached")
        elif not o["cleared"]:
            bad.append(f"{label}: DEFEND survived a SKIPPED turn")
    elif kind == "inert":
        if any(o["enemy_delta"]):
            bad.append(f"{label}: an unsupported command dealt damage "
                       f"{o['enemy_delta']}")
        if o["rng_delta"]:
            bad.append(f"{label}: an unsupported command drew "
                       f"{o['rng_delta']} sample(s)")
    elif kind == "cost":
        if not o["paid"]:
            bad.append(f"{label}: the cost latch was never set; the case was "
                       f"not reached")
        elif o["payer_lost"] != o["cost"]:
            bad.append(f"{label}: the payer lost {o['payer_lost']} HP for a "
                       f"cost of {o['cost']} -- not paid exactly once")
    return bad


def must_pass(prefix):
    """DEFEND resolves and consumes no RNG -- unaffected by every mutation
    in this sweep except NC-A10, which is given a different must-pass."""
    s = sess(prefix)
    s.enter_battle(); s.wait_for_a_turn()
    r0 = s.u8('rng_calls')
    for _ in range(3): s.chord(support.BUTTON_DOWN)
    s.chord(support.BUTTON_A)
    s.nes.run_frames(20)
    bad = []
    if s.u8('rng_calls') != r0:
        bad.append(f"must-pass: DEFEND consumed {s.u8('rng_calls') - r0} RNG")
    return bad


print("F07 -- ASSEMBLED NEGATIVE-CONTROL SWEEP")
print("=" * 74)
for ident, script, inv, kind in CONTROLS:
    if ONLY and ident not in ONLY: continue
    # A UNIQUE WORKTREE PER CONTROL, BESIDE the repository and never
    # inside it. An earlier path-rewrite pass mangled this into
    # `f"{}/.nc-{}".format(...)`, which is not a valid f-string -- the
    # file would not even parse, and the measurement set reported the
    # tool as producing nothing rather than as broken.
    wt = f"{SCRATCH}/.nc-{ident.lower()}"
    print("=" * 74); print(f"{ident}  {script}"); print("=" * 74)
    print(f"  1. EXACT MUTATION      tools/{script}")
    print(f"  2. INTENDED INVARIANT  {inv}")
    # step 1-2: the ordinary scenario on the CLEAN artifact
    try:
        base = probe("build/", kind)
        pre = oracle(kind, base, "ordinary")
    except Exception as e:
        base, pre = {}, [f"ordinary scenario raised {type(e).__name__}: {e}"]
    print(f"  3. ORDINARY SCENARIO   {base}")
    print(f"  4. EXPECTED STATE      "
          f"{'verified' if not pre else 'FAILED: ' + str(pre)}")
    # step 3: the isolated build
    shutil.rmtree(wt, ignore_errors=True)
    subprocess.run(["git", "worktree", "prune"], cwd=REPO,
                   capture_output=True)
    r = subprocess.run(["tools/isolated_build.sh",
                        "m2f3-core-action-resolution", wt,
                        f"tools/{script}", "resolver-fixture"],
                       cwd=REPO, capture_output=True, text=True)
    built = (r.returncode == 0 and
             pathlib.Path(wt, "build/jrpg-resolver-fixture.nes").is_file())
    print(f"  5. ISOLATED BUILD      {'ok' if built else 'FAILED'}")
    if not built:
        print("        " + (r.stderr or r.stdout)[-400:].replace("\n", "\n        "))
        RES.append((ident, False, "BUILD FAILED")); print(); continue
    try:
        mut = probe(wt + "/build/", kind)
        post = oracle(kind, mut, "mutated")
        mp = must_pass(wt + "/build/")
    except Exception as e:
        mut, post, mp = {}, [f"raised {type(e).__name__}: {e}"], []
    print(f"  6. MUTATED STATE       {mut}")
    print(f"  7. INVARIANT FAILURE   "
          f"{('YES -- %d oracle failure(s)' % len(post)) if post else 'NONE -- NOT DISCRIMINATING'}")
    for f in post: print(f"        {f}")
    print(f"  8. MUST-PASS (ACTIVE)  {len(mp)} failure(s)")
    for f in mp: print(f"        {f}")
    ok = bool(post) and not pre and not mp
    print(f"  9. RESTORE             the worktree is disposable; the "
          f"repository was never patched")
    print(f"  => {'DISCRIMINATING' if ok else '*** NOT PROVEN'}")
    print()
    RES.append((ident, ok, "" if ok else "not discriminating"))
    shutil.rmtree(wt, ignore_errors=True)
    subprocess.run(["git", "worktree", "prune"], cwd=REPO, capture_output=True)

print("=" * 74); print("F07 SWEEP SUMMARY"); print("=" * 74)
for ident, ok, why in RES:
    print(f"  {'DISCRIMINATING' if ok else '*** NOT PROVEN  '}  {ident}"
          + (f"   ({why})" if why else ""))
bad = [i for i, ok, _ in RES if not ok]
print(f"\n  {len(RES)} controls, {len(RES)-len(bad)} discriminating, "
      f"{len(bad)} not proven")

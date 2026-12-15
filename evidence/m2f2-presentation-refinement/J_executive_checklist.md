# Proposed Executive validation checklist — M2-F.2 presentation refinement

**PREPARED ONLY. Executive validation is NOT initiated** — 022-E.7 §15
requires Headquarters technical acceptance first.

| | |
|---|---|
| ROM | `release-m2f2-candidate-r3/jrpg-engine-demo.nes` |
| **SHA-256** | `a2bb55d30ff5a2fdf7ab83d89e368ee8b8a7a334a6fa4ce6ce559a9f89e5838b` |
| production-source revision | `9b676ceef677ae5cc3882f68fd3fe2f0bbfb0147` |

**One thing changed, and it is a removal.** The acting party member no longer
steps forward while choosing. Everything else about the battle — the schedule,
the turns, the animation, the diagnostics, the exit — is the build you already
validated 13/13.

| # | what to do | what correct looks like |
|---:|---|---|
| 1 | Enter a battle and look at the party before touching anything | All four members stand in their authored positions. One member's **name is highlighted in yellow** — that is the only cue for whose turn it is |
| 2 | Watch as you confirm an action and the turn passes | The highlight moves to another member and **nobody steps forward or back**. No member shifts position at any point between turns |
| 3 | Enter the ability list, then back out with **B**, repeatedly | The same member keeps the turn and stays exactly where it is. Cancelling moves nobody |
| 4 | Choose a target with the d-pad, on enemies and on allies | The pointer behaves as before. Ally targeting now leaves a consistent small gap from every member, including the acting one |
| 5 | Confirm an action and watch the animation through | **Unchanged** — the acting member still lunges toward the enemies and returns. This is the one motion that remains, and it should look exactly as it did |
| 6 | Look at the party immediately after the animation ends | Everyone is back at the authored positions, including the member that just acted |
| 7 | Play several rounds | Still one turn each per round, the order still varies between battles, and nothing drifts out of position |
| 8 | Press **SELECT**, then **B held + SELECT** | The environment and the formation change as before; a formation change starts a fresh round and still moves nobody |
| 9 | Press **START** from the command list, then walk around | Exploration returns as you left it |

**If a member steps forward while merely choosing, that is the finding** — the
displacement is what this revision removed.

**Still absent, as before:** damage, healing, HP changes, functional enemy AI,
victory, defeat, rewards, drops, and any status effect doing anything. Enemy
turns pass in 1–4 frames with no creature action.

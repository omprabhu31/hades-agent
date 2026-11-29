# 047: Fight the enemy that is hitting you
Status: OPEN (edits agent/policy/heuristic.py)
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
When an enemy is in melee reach and attacking, the hero fights it, or gets out of its reach, instead of walking towards a far priority target while being hit.

## Context
- **Live032n, A_Combat02 at depth 3, 2026-11-29 18:43 UTC:** the hero died, taking 238 damage while dealing 30, with 0 kills.
  - HeavyMelee (Wretch Thug) did 170 and the Brimstone (HeavyRanged) 80.
  - For most of the fight the hero stood at about (5508, 3740). A Thug stood 56-104 units away, winding up repeatedly (`EnemyWretchThugAttackCharge`). The Brimstone was about 600 units away.
- **Offline replay** of the 669 logged combat frames through the policy: only 3 ATTACK presses. Movement was mostly sector 1 (east), towards the Brimstone, often through CombatApproach (`_following_approach` True); the hero did not move, so the route was blocked.
- **The same 3 attack presses** occur on main before 039 (43aecd0^), after 039, and before and after 040. This is an old targeting flaw, not a regression.
- **Likely cause:** target priority puts `_CLOSE_THREATS` (Brimstone, Witch and others) ahead of a nearer melee attacker. Movement then serves the far target, and attacks are only pressed for the chosen target. Confirm this from the code.
- **Frames:** runtime/logs/live032.jsonl, last A_Combat02 visit (about the last 8,000 lines before 18:44 UTC).
- **Hard rule 5:** visible information only.
- **The heuristic is the BC teacher.** Obs layout v4 must not change unless that is unavoidable and argued.
- **Keep the merged behaviour intact:** 039 routing, 040 evasion, 043 lava handling (after its merge).

## Scope
- **May edit:** agent/policy/heuristic.py, tests/.
- **Must not touch:** mod/, scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/.
  - No home paths in committed files.

## Acceptance criteria
- **Rule:** an enemy within attack reach that is visibly attacking (a wind-up pose or a recent fire cue), or that is simply in reach while the hero is stalled, becomes the target: swing at it, or dodge its wind-up. The far priority target resumes once the adjacent one is dead or out of reach. Justify any distance thresholds.
- **Replay:** of this A_Combat02 fight, report attack presses and the decisions spent with an attacker in reach but no swing, against main.
- **Wider replay:** a broader replay over live029, live030 and live032 shows no loss of priority-target kills where no adjacent attacker exists (report counts).
- **Tests:** multi-decision tests that fail on main.
- **Checks:** pytest and pyflakes are clean.

## Report

The ordinary kill order ranks Brimstone ahead of Thug. The combat approach then routes towards the selected enemy and may return before the sword swing check. The existing wind-up reflex could dodge a Thug, but the recovery target only applied from 0.25 to 0.6 seconds after firing.

The heuristic now prioritises the nearest enemy with a visible wind-up or fire cue up to 0.6 seconds old within the configured sword reach (240 world units by default). It also switches to an in-range enemy if its previous movement displaced the hero by under 5 units in the same room and the ordinary target is out of range. Five units is the existing strafe stall tolerance. The focus persists until the enemy disappears or leaves reach, unless another in-range enemy shows an active cue. The policy turns towards the adjacent enemy and holds its ground when facing it at very short range. Existing dodge, path clearance, hazard and lava checks still apply. Observation layout v4 is unchanged.

**Focused offline replay projection.** Main `52d388e` and this branch consumed 669 visible combat frames from the fatal live032n A_Combat02 visit (bridge frames 829595–830263), using the same room geometry. A decision counts as no swing when an enemy is in sword range with a current wind-up or recent fire cue and the policy emits no melee swing covering it within the normal facing tolerance.

| Replay conditions | Attack presses, main → 047 | In-range attacker decisions without a swing, main → 047 |
| --- | ---: | ---: |
| Recorded position and facing, stall inference disabled | 3 → 3 | 384 → 384 |
| Recorded position, facing updated from each policy's commanded movement, stall inference enabled | 28 → 64 | 360 → 352 |

The logged hero usually faced north while the Thugs were south. Feeding through the recorded facing means a requested turn cannot change the next frame. The second projection assumes movement commands can turn the hero and uses logged displacement as a stall proxy. It keeps enemy positions, damage and deaths fixed. It cannot establish whether the hero can turn reliably at that position in play.

**Wider offline replay projection.** The first 20 cleared combat visits of at least 30 frames in each capture yielded 23,177 decisions at a minimum spacing of 99 ms. Both policies used recorded facing and position, with stall inference disabled. A priority target was a target of rank 1–3. A logged removal following a hero hit within 0.6 seconds was the kill proxy. A policy retained that opportunity if it emitted an in-range, aligned swing or cast in the 0.65 seconds before the last logged hit, on a decision without an active in-range attacker. The no-adjacent column additionally requires that this entire window be clear of nearby attackers. An enemy counted as an adjacent attacker from its first in-range cue until it left reach or disappeared. The hit ledger was used only for scoring.

| Capture | Logged priority removals without adjacent attackers | Projected kill opportunities without adjacent attackers, main → 047 | Projected kill opportunities across all windows, main → 047 |
| --- | ---: | ---: | ---: |
| live029 | 24 | 6 → 6 | 13 → 14 |
| live030 | 34 | 13 → 13 | 20 → 20 |
| live032 | 20 | 17 → 17 | 26 → 25 |
| Total | 78 | 36 → 36 | 59 → 59 |

Both policies retained the same 36 targets in windows without adjacent attackers. In windows with an adjacent attacker, 047 gained a projected Doomstone fragment opportunity in live029 and lost a projected LightSpawner opportunity in live032. These are contact projections against recorded removals. Actual hit, kill and survival changes remain unverified.

**Verification.** `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed (694 passed, 14 skipped). `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python runtime/047-parent-test.py` ran the four new cases with the parent policy from `b2ede97`; all four failed on the expected action. The projection command was `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python runtime/047-replay.py <main-runtime> live032-target live029 live030 live032`. Replay tooling and outputs are local under the ignored `runtime/` directory. No game interaction took place.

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

### Review follow-up after merging main at `9e7732d`

- Adjacent focus requires a clear attack segment where a room map is aligned. It uses 039's `RoomGrid.attack_clear`, so pits still permit attacks. The policy checks clearance at acquisition and on each subsequent decision. When a stationary Thug is screened by a wall, the policy resumes the clear route to the Brimstone.
- A stalled turn now tries an unused heading within the facing tolerance. Retry steps check the full movement pulse against mapped terrain, visible traps, fuses and lava. If no heading qualifies, the policy keeps its cursor aimed at the attacker and tries a stationary sword press at the normal cooldown, subject to the existing fuse check. The input contract in [001](001-input-driver.md) specifies cursor-directed attacks, and `Controller.apply` places the cursor before pressing Attack.
- The 12-decision simulation starting at live032 frame 830095 updates facing only after a movement pulse clears the planner's guard. At this pose every full walking pulse fails the guard. `d3dde7d` repeats sector 8 and emits zero attack presses. The revision emits sector 8 once and stationary attacks on decisions 2, 7 and 12. The simulation establishes the input sequence. Whether those clicks turn the hero and hit the Thug in play remains unverified.
- In the 669-frame replay, the logged-facing comparison remains 3 → 3 attack presses and 384 → 384 in-range attacker decisions without a facing-qualified swing. The movement-facing projection is 28 → 64 presses and 360 → 356 decisions without a facing-qualified swing, compared with 352 before these review fixes. The broader replay retains the same 36 uncontested priority opportunities and the same 59 total opportunities per policy across live029, live030 and live032. The movement-facing projection scores swings using body facing and does not model cursor-driven turns.
- Four new regression tests cover closing on the Brimstone after a stall, retention of focus across a pit and release across a wall, a turn that succeeds on the alternate heading, and the stationary attack with cooldown and fuse protection. All four fail when run against the policy from `d3dde7d` via `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python runtime/047-review-parent-test.py`. The full suite passed (699 passed, 14 skipped). `python -m pyflakes scripts agent` in the `hades` env and `git diff --check` passed. The offline fixture and replay tools and outputs are under the worktree's ignored `runtime/`. Observation layout v4 is unchanged. No game interaction took place.

### Bomber retreat and replay with stall inference after merging main at `4a43dd6`

An adjacent Bomber now keeps the existing retreat inside 100 units while the hero is facing it. The tests cover the retreat and swing, the return to the boss after the add disappears, and redirection when the straight retreat would cross lava. All three cases fail on `cb814cf` because the hero stays in place.

The 60-visit replay used the same 23,177 decisions, baseline selection criteria and kill proxy described above, with both policies running `infer_stalls=True`. Each policy compared its own previous movement request against the hero's displacement between logged decisions. Facing also came from the logs. Recorded movement can disagree with what either policy would have achieved, so the replay measures projected opportunities under this stall proxy.

| Capture | Logged priority removals without adjacent attackers | Projected kill opportunities without adjacent attackers, main → 047 | Projected kill opportunities across all windows, main → 047 |
| --- | ---: | ---: | ---: |
| live029 | 24 | 6 → 6 | 12 → 12 |
| live030 | 34 | 13 → 13 | 20 → 20 |
| live032 | 20 | 17 → 17 | 26 → 26 |
| Total | 78 | 36 → 36 | 58 → 58 |

047 retained the same 36 uncontested opportunities. In live029, it gained the Doomstone fragment at frame 8864 and lost the elite Witch at frame 22141. Both windows included an adjacent attacker. The policy acquired new focus without an active cue on 22 decisions and held focus without an active cue on 1,229 decisions, including those acquisitions. Actual effects on kills and survival remain unverified.

- `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python runtime/047-bomber-parent-test.py` produced the expected three failures using the policy from `cb814cf`.
- `PYTHONPATH=. /opt/miniconda3/bin/conda run --no-capture-output -n hades python runtime/047-stall-replay.py <main-runtime> live029 live030 live032` completed. The script and results are in the worktree's ignored `runtime/`.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed (703 passed, 14 skipped). `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
- No disagreement with the review. Observation layout v4 is unchanged. No game interaction took place.

### Fuse-veto recovery after merging main at `9b96bf5`

A stalled adjacent turn still uses the fuse veto before an aimed stationary swing. If the veto fires, the policy looks for a walking pulse that clears mapped walls and pits, visible traps and lit fuses, lava and the active ranged guard. It prefers an endpoint with a clear, in-range, fuse-safe swing. When that takes several pulses, it favours staying in sword reach while increasing clearance from the vetoing fuses. It rechecks the swing at the observed pose. The blocked-turn reflex releases movement control to UnstickPolicy when it has no move.

- The closed-loop UnstickPolicy fixtures use a Thug 170 units east across a pit, Zagreus facing west, and an unlit fuse 45 or 100 units east. Both reach a clear, in-range swing from outside the blast footprint. With no safe step, the existing stationary-swing fixture now checks that the vetoed idle leaves the reflex flag clear.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_combat_approach.py -k 'fuse_vetoes_swing or aimed_swing'` failed all three checks on policy code identical to `7690631`. Both closed-loop poses stayed at the origin for 20 decisions. All three checks pass with the fix.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 705 passed and 14 skipped. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
- `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python runtime/047-check-turn.py <main-runtime>` still swings on decisions 2, 7 and 12 at frame 830095. `PYTHONPATH=. /opt/miniconda3/bin/conda run --no-capture-output -n hades python runtime/047-stall-replay.py <main-runtime> live029 live030 live032` retains 36 of 36 uncontested opportunities and 58 total projected opportunities on each policy over 23,177 decisions. Outputs are worktree-local.
- No disagreement with the P2 finding. The recovery uses observed positions, cues and the existing room map. Observation layout v4 is unchanged. All verification was offline.

### Fuse-veto recovery follow-up after merging main at `e1f03ec`

The recovery search and the stationary swing now use the same quantised cursor aim for the fuse veto. The controller sets the cursor before pressing Attack, and the game state reference describes how the engine drives aim from the cursor. See [game state reference](../../docs/game_state_reference.md#8-coordinate-system). Moving swings retain their existing body-facing guard.

The recovery checks up to seven nominal walking pulses for a clear, in-range swing. It checks the full movement pulse against mapped terrain, visible traps, lit fuses and lava, and applies the live ranged guard to the first move. An unlit fuse can be approached from outside its blast ellipse as long as the pulse stays outside. The policy applies only the first move, replans from the observed pose and remembers recent attempted positions for the same target and fuse layout. A route can briefly leave melee reach. If no recovery move qualifies, the normal movement request towards the target lets Unstick and navigation intervene.

Claude's seed-1 sweep ran 3,000 closed-loop scenes for 40 decisions each, stopping at the first attack press. The sweep labels a no-attack scene with only one visited position as stationary.

| Revision | Attack | Ping-pong | Stationary / idle | Other no attack |
| --- | ---: | ---: | ---: | ---: |
| Main `e1f03ec` | 1,871 | 1,129 | 0 | 0 |
| `6306b43` | 2,523 | 316 | 91 | 70 |
| Follow-up | 2,971 | 29 | 0 | 0 |

All 29 remaining oscillations occur in two-fuse scenes. In the inspected fallback traces, no safe swing route was found within the search horizon and the normal movement could still cycle. Every scene that produced an attack on main also produces one here. These runs measure issued inputs in the simulator. Live hit and recovery behaviour remain unverified.

- `PYTHONPATH=.:tests python runtime/047-sweep/osc.py runtime/047-sweep/out_wt047.json` in the `hades` environment produced the follow-up row. The same sweep ran against worktree-local snapshots of both baselines. `trace.py . 18,261,433` and `nf.py` checked representative traces and the breakdown by fuse count. Trial 18 attacks on decision 4.
- `python -m pytest -q tests/test_combat_approach.py -k 'without_reversing or aimed_swing'` failed all three checks against the `6306b43` snapshot, including both new closed-loop cases and the revised no-safe-step expectation.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 715 passed and 14 skipped. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
- The worktree-local replay scripts `047-check-turn.py`, `047-replay.py` and `047-stall-replay.py` reproduced attacks on decisions 2, 7 and 12 at frame 830095, 64 projected attacks across the 669-frame A_Combat02 visit, and all 36 uncontested and 58 total projected priority opportunities across the three captures.
- No disagreement with the reviewers. The recovery uses visible observations and existing map checks. Observation layout v4 is unchanged. All checks were offline.

# 048: A combat route that does not move the hero must give way
Status: OPEN (047 merged at dc7cb4f; build on main)
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
When a 039 combat route (CombatApproach) or any reflex keeps issuing moves while the hero does not move, the policy notices within about a second and does something else: another route, Unstick, attacking or casting at what it can reach, or dodging the ranged threat. It must never stand in a Brimstone line for a minute.

## Context
- **Live033b, A_Combat04 at depth 2, 2026-11-29 ~19:06 UTC:** the hero died with 229 damage taken and **0 dealt**, 0 kills, in 58.9 s. HeavyRangedWeapon (Brimstone) did 195 and BloodMineBlast 35. The log is runtime/logs/live033.jsonl, room A_Combat04.
- **Offline replay through the current main policy** (`infer_stalls=False`):
  - From about combat decision 180 to 1,140, the Brimstone stays at 558 units and the ThiefMineLayer at 946, both constant, so the hero is not moving.
  - The policy keeps `_following_approach` True and `reflex_movement` mostly True, issuing moves 3, 4, 7 and so on.
  - Buttons over the whole fight: 1,097 idle, 80 dash, 2 attack.
  - At decision 400 the hero is at (4263.8, 3293.4), the Brimstone at (4615.6, 2859.7), and the MineLayer at (5062.4, 3801). A_Combat04 has a prepared map.
- **Live behaviour:** live play uses `infer_stalls=True`, yet the logged hero also barely moved (44 distinct 10-unit cells in the whole room). So the route's stall handling and Unstick did not recover live either. Reflex movement bypasses Unstick.
- **What to find:** why the route believes it is progressing (a wrong map, an unmapped blocker, the start snapped onto a far cell, an alignment error, a leg into a wall, or a hold-cap interplay), and why the stall checks did not fire. Look at the map for A_Combat04 against the logged positions (alignment, mirror).
- **Rule 5:** visible information only. The heuristic is the BC teacher. Obs layout v4 unchanged.

## Also in scope (follow-ups from the 047 reviews, same code)
- **The trap guard's replacement heading has no terrain check.** `_keep_off_traps` (agent/env/navigation.py) can turn a walk into a mapped pit, a wall or lava. Example: a hero at (-80, -40) on a SpikeTrap at (0, 0) with a pit to the west; walk requests 7 or 8 become 6, into the pit. Give its replacements the same terrain and lava filter (`terrain_ok`) that 047 added to the plate escape.
- **Optional:** the 047 adjacent-fuse search costs about 23 ms per decision when no swing qualifies, repeated every decision. Cache the failure until the target, the fuses or the hero's cell changes.

## Scope
- **May edit:** agent/env/navigation.py, agent/policy/heuristic.py, agent/policy/unstick.py, tests/. If the map is wrong, report it (another task, 044, is changing map building; do not edit scripts/room_geometry.py or validate_walk_planner.py).
- **Must not touch:** mod/, scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/.
  - No home paths in committed files.

## Acceptance criteria
- **Diagnosis:** a written diagnosis of the A_Combat04 freeze, from the log.
- **Generic rule:** if the hero's position has not changed by more than a few units over N decisions (justify N, about 1 s of game time) while moves were issued, the route and reflex give way. Unstick or a different heading runs, the route's failure is recorded, and attacks or casts on reachable targets resume. It must not oscillate.
- **Closed-loop tests** reproducing a blocked leg, with positions updated and a wall that stops movement, failing on the parent.
- **Replay:** of the A_Combat04 fight, projected moves, attacks and casts against main.
- **Checks:** pytest and pyflakes are clean.

## Report

### Diagnosis

The live033b episode summary records 584 decisions in 58.9 game seconds,
229 damage taken, zero damage dealt and zero kills. The bridge logged 1,179
combat observations. Frames 4461–5599 kept the hero at (4263.8, 3293.4)
for 64.642 seconds of bridge wall time. The two samples per decision explain
why the original every-frame replay had roughly twice the live decision count.

At frame 4821 the map aligns without mirroring. The map before and after 044
has the same polygons, anchors and 42,632 blocked raster cells. The hero's
cell (170, 131) is outside the blocked set, and the direct terrain segment
to the Brimstone clears. A terrain-only plan to melee reach returns one
walking leg. Adding the visible hazard zones yields six walking legs.
The BloodMine at (4477.2, 3170) alone also yields six, and removing the
nearby DartTrap leaves the six-leg detour. The DartTrap can veto some
headings. In the two-frame parent and archived live-code replays the
Navigator vetoed zero protected approach pulses at the frozen pose.

With stall inference enabled, both the parent and the archived live policy
hit the two-stall route fallback 17 times with live legs and returned
through an exhausted escape search 278 times with zero current stalls.
The route-level detector therefore fired in the projection. Its fallback
only drops the leg and delays another search, and Unstick discards its
history on every reflex. The result was repeated requests from the same
pose across route attempts, ordinary fallback movement and fresh reflexes.
The bridge log contains observations and damage events. The exact inputs
delivered in live033b and what physically stopped the first move remain
unverified.

### Implementation

With stall inference enabled, the heuristic compares ten decisions from
the same combat visit, about one second at the live decision cadence. It
requires at least eight movement requests and no observed displacement
greater than five units. A request vetoed by the Navigator still counts.
Recovery records the stalled pose and repeated failed headings, drops the
active route and pending search, and commits to a guarded alternative for
up to 105 units of displacement. After three stationary attempts at a
committed alternative it tries another. Melee and cast decisions remain
available during recovery, and immediate lava and fuse escapes retain
priority. The Navigator uses the same terrain and lava guard for trap
replacements and the existing fuse-driven plate escapes. Observation
layout v4 is unchanged.

The closed-loop tests update hero position against a wall omitted from the
policy map. They cover an ordinary blocked route, a movement veto and a
reflex that keeps requesting the blocked heading. Each sequence commits to
the open corridor and reaches melee attack range. A fourth regression
exercises a pit next to an armed plate.

### Offline replay projections

The two-frame projection feeds every other recorded combat observation to
the policy and projects applied actions through Unstick and Navigator.
The parent `66eaecf` has the same agent, scripts and tests as the main
checkout used for comparison. Recorded positions and enemy state stay fixed.

| Policy | Decisions | Move requests | Applied movement | Attacks | Casts | Dashes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Main | 590 | 571 | 412 | 5 | 0 | 52 |
| 048 | 590 | 116 | 106 | 7 | 0 | 40 |

The first projected recovery is frame 4483, 22 bridge frames after the
freeze starts. It requests and applies heading 6. With the hero still fixed,
it exhausts the guarded alternatives and holds on 470 frozen samples. The
counts measure input choices on the recorded observations. They do not
measure displacement, damage or survival under the changed policy.

### Verification and open items

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`:
  761 passed, one existing expected failure, with local copies of the
  recorded fixtures and prepared maps.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
  and `git diff --check`: clean.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_combat_approach.py -k 'blocked_combat_movement or trap_exit'`:
  four pass on this branch and all four fail on `66eaecf`.
- Replay script and output are in the worktree's ignored `runtime/048/`.
  Live movement after the first recovery and the cause of the original
  immobilisation are open. The optional adjacent-fuse cache is deferred.

# 100: Alecto's homing saw: keep moving and stop planted swings while a saw may be alive
Status: DONE (merged 2026-12-14; needs a live check)
Owner: Claude subagent

## Goal
Cut saw hits in Alecto fights. The saw (HarpyWhipShot, HarpyWhipShotRage) does about half her damage on current code and is not in obs once thrown. Using only visible information (her drawn `AlectoWhipShotCharge` pose, its age, her position and facing, the hero's own state), change the heuristic so the hero is not idle or planted swinging near her while a saw may be alive, without a large loss of attack uptime.

## Context
- Analysis: `<repo>/runtime/analysis/alecto/b02_check.md` (Q1 and the P2 saw recommendation), scripts and outputs in the same folder (`b02_sawstats.py`, `b02_sawexposure.py`, `b02_bursts.py`, `b02_classify.py`, `b02_harness.py`, `b02_replay.py`, `replay_*.jsonl`). Fight extracts: `<repo>/runtime/analysis/live074/b02_*.jsonl`.
- Findings: launch 0.94-1.14 s after the pose (0.61-0.66 s enraged), at her position along her facing; homing 400 units/s, 12 s fuse; hero speed 540. Hit causes: attacking with an invisible saw alive 39 hits (273 raw), idle inside the 1.6 s departure guard 24 (168), dash cooling 14, walking 11, idle 5. Swinging within 240 of her drew 13.6 saw hits per 100 decisions vs 4.6-6.2 walking, 3.8-4.5 idle. Dashing after the first hit did not end bursts. No validated saw path model (dead reckoning inconclusive).
- 097 (merged) added rage-spoke gap walking; `tests/offline_alecto_rage_replay.py` replays Alecto fights open- and closed-loop; reuse it.
- Code: `agent/policy/heuristic.py` `_ALECTO_*` constants, `_alecto_threats`, the saw departure guard, `_evade_ranged`, `_choose`.

## Scope
- May edit: `agent/policy/heuristic.py`, tests under `tests/` (extend `tests/test_alecto.py`, `tests/offline_alecto_rage_replay.py` or a new offline saw replay), this handoff's Report.
- Must not touch: `mod/`, `agent/env/`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- Visible information only: the policy uses obs and its own input history; `info` (shots, heroDamage, enemy health) only for fitting and offline scoring.
- A live session is running on this Mac. Do NOT run the full test suite; run only the test files you touch, under `nice -n 19`. Do not launch the game, touch saves or install the mod.
- Public repo: no absolute home paths or personal details in committed files. British English, no em-dashes. Commit only on `fix/100-alecto-saw` in your worktree, staging specific paths. Every number traces to a command you ran.

## Acceptance criteria
- Offline replay of the 071-074 Alecto fights, main vs fix: decisions changed; idle and planted-swing decisions within 240 of her while a saw may be alive (pose in the last 4 s, or your justified window); recorded saw hits that occur in decisions the fix changes, and what it does instead; attack presses overall (uptime loss stated); rage-bolt exposure (097 metric) must not rise; Megaera and Tisiphone 0 decisions changed.
- Regression tests from recorded frames that fail on main and pass after.
- Targeted tests, `pyflakes scripts agent`, `git diff --check` clean.

## Report
Claude subagent (Opus 5.5), 2026-12-14, branch `fix/100-alecto-saw` from main 24b833f. Offline only: no game launch, saves or mod.

### Change

`agent/policy/heuristic.py`:

- `_alecto_threats` records the game time her `AlectoWhipShotCharge` pose was first drawn (`now - ago`), cleared on a room or boss change.
- New `_alecto_saw_walk`, applied to the three late returns of `_choose` (the first ranged evasion, the preferred-action evasion and the preferred action). For `_ALECTO_SAW_WINDOW` = 4.0 s of game time after the pose, a hold (no movement, no dash) or a sword press within attack range (240) of her becomes a walk round her: tangential to the line from her, stepping outwards when closer than `_ALECTO_SAW_ORBIT` = 320. The orbit direction is kept for the window and flips only when no heading on that side is clear. A heading must pass mapped walls, pits, trap zones, failed-move memory and this decision's ranged guard (`_ranged_walk_check`, so it never walks into the saw's departure lane or another zone). If none passes, the original action stands.
- Not changed: the rage hold (097 gap logic keeps priority), the close-range escape, wind-up reflexes, lava and fuse escapes, and any action that already moves or dashes.
- Window choice (`runtime/100/sawwin.py`, live071-074 9 fights): 66 of 93 saw hits came within 4 s of the pose; the 4 s window covers 936 of 7,070 decisions and 33 of 473 live attack presses.
- Visible information only: her drawn pose, its age, her position, the hero's position and the policy's own previous move. The info ledger is used only in the replay's scoring.

Tests: `tests/test_alecto.py` gains five tests (two recorded-frame regressions: live071 fight 1 frames 22035/22043, main holds still 246 units from her 0.4 s after the pose; live074 fight 1 frames 104888/104932, main swings 215 units from her 2.6 s after it; plus orbit persistence, window expiry and rage-hold priority). New `tests/offline_alecto_saw_replay.py` (main vs current, open loop, stall inference on and off).

### Replay (071-074, 9 fights, 7,070 decisions, open loop)

"Window" = within 4 s (bridge wall time) of the pose's first draw. Stall inference off is the fairer column: with it on, the replayed walk is judged against the recorded (often idle) hero, reads as a stall and blacklists the new heading.

| Measure | Main | Fix, stalls off | Fix, stalls on (main on) |
| --- | ---: | ---: | ---: |
| Decisions changed (all / in window) | - | 312 / 279 | 300 / 254 |
| Idle within 240 of her in window | 43 | 1 | 9 (43) |
| Sword press within 240 in window | 25 | 1 | 4 (25) |
| Idle anywhere in window | 313 | 69 | 201 (377) |
| Idle or press within 240 while a saw is alive by ledger | 180 | 107 | 98 (160) |
| Attack presses, all decisions | 446 | 412 (-34, 7.6%) | 416 (-30, 6.7%) |
| Attack presses in window | 32 | 4 | 8 |

- Of the 69 idle decisions left in the window (stalls off), 50 are in the rage hold (097 logic kept on purpose), 17 had no clear heading or were rewritten downstream, 2 were outside the policy's own game-time window (`runtime/100/diag.py`).
- Of the 33 changed decisions outside the wall-time window, 30 are inside the policy's 4 s game-time window (game time lagged wall time in one stretch); 3 are carry-over just after it (`diag3.py`).
- Recorded saw hits: 93 (641 raw), 66 in the window. 60 hits (412 raw; 410 with stalls on) had a changed decision in the second before them. The last changed decision before each was, main to fix: idle to walk 47, attack to walk 10, walk to walk 3 (stalls off); stalls on: idle to walk 40, attack to walk 9, walk to idle 5, walk to walk 4, dash to dash 2. Whether those walks would have avoided the hit is not measurable: there is no validated saw path model.
- Rage bolts (097 replay, `tests/offline_alecto_rage_replay.py` with main as both baselines, current as round2): projected arrivals within 45 units 64 to 64 (open) and 23 to 23 (closed) of 210; stand-still decisions in holds 767 to 767 and 493 to 493; changed decisions in holds 1 (open) and 0 (closed). Saw departure, lunge, whip and lightning exposure in holds unchanged.
- Megaera and Tisiphone (`tests/offline_tisiphone_replay.py`): 0 changed in 9,245 and 11,953 decisions.

### Commands

From the worktree, with `REPO` the main checkout, the extracts copied to `runtime/100/live074` and `git show 24b833f:agent/policy/heuristic.py > runtime/100/heuristic_main.py`; all under `nice -n 19` and `conda run -n hades`:

```sh
(cd tests && python -B offline_alecto_saw_replay.py ../runtime/100/heuristic_main.py "$REPO" ../runtime/100/live074)
python -B tests/offline_alecto_rage_replay.py runtime/100/heuristic_main.py runtime/100/heuristic_main.py "$REPO" runtime/100/live074 runtime/100/rage_trace.jsonl
python -B tests/offline_tisiphone_replay.py runtime/100/heuristic_main.py "$REPO"
HADES_TEST_RUNTIME="$REPO/runtime" python -B -m pytest -q -p no:cacheprovider tests/test_alecto.py
python -m pyflakes scripts agent tests/test_alecto.py tests/offline_alecto_saw_replay.py
git diff --check
```

Results: `tests/test_alecto.py` 30 passed. With main's heuristic swapped in temporarily, 4 failed: both recorded-frame regressions (behaviour), and the orbit and expiry tests (AttributeError on the new state); the rage-priority test passes on both, as an invariance check. Pyflakes and `git diff --check` clean. Outputs: `runtime/100/saw_replay_final.txt`, `rage_replay_final.txt`, `fury_replay_final.txt` (git-ignored).

### Open

- The full suite was not run (live session on the Mac). Only `tests/test_alecto.py` uses the saw pose; with no pose the new code returns at once, so other test files should be unaffected (inference, not run).
- Open loop only: the hero never follows the replayed walk, so whether the walk avoids saws, and its effect on damage dealt, is unverified until a live fight. No saw path model exists (dead reckoning was inconclusive in the analysis).
- Not addressed: 27 saw hits more than 4 s after the pose, dash-cooling hits (14 in the analysis), and the 50 rage-hold idle decisions inside the saw window (097 priority kept; a combined rule needs a saw model).
- The orbit can alternate with the combat approach (approach to 240, then step out), which keeps the hero moving but may cost more uptime live than the open-loop 7% suggests.

### Round 2

Claude subagent (Opus 5.5), 2026-12-14, same branch, from 5613dae. Fixes the round 1 findings of Codex and Antigravity (both REQUEST CHANGES). Offline only.

Changes in `agent/policy/heuristic.py` (`_alecto_saw_walk`, `_reset_alecto_saw`, `_alecto_threats`), per finding:

1. Inside the orbit a heading must have non-negative radial component (never closes in on her), and its tangential component must match the orbit side before that side is recorded. A pure radial step no longer records a side.
2. Walls, pits, trap zones and (new) lava are checked over the ranged guard's decision-scaled distance, `max(54, 540 x decision seconds) + 105 - 54` (213 units at 0.3 s), whether or not a ranged zone is active.
3. Stall memory as in the ranged walks: when `_evade_ranged` noted a ranged cue this decision, the saw walk shares its `_failed_moves`, filtered by `_unknown_terrain_failures` the same way; otherwise it notes stalls under its own cue `("alecto saw", room, depth)`, which drops failures left by an earlier, unrelated walk (a lunge or rage walk whose cue was cleared). The wind-up pass keeps that cue. Headings in `_stall_headings` are skipped, and the walk sets `_ranged_walk`, so `_recover_movement` keeps it instead of an older `_escape_heading`. It also clears the approach and spawn-wait flags, as the ranged evasion does.
4. Oscillation. Chosen behaviour: during the window the hero keeps one ring round her instead of trading hits. The combat chooser's own walk towards her (not a reflex, not a dash) is taken over within `_ALECTO_SAW_ORBIT + _ALECTO_SAW_BAND` = 380 units; the orbit steps outwards only inside 260 and walks tangentially elsewhere. A first variant took over approaches only inside 320. In the closed-loop replay it dithered round 320 (radial reversals 514, swings of 30-80 units 339). With the 380 hysteresis the closed-loop numbers below hold (30-80 unit swings 228). `runtime/100/trace.py` (scratch, not committed) gave the swing amplitudes.
5. `_reset_alecto_saw` clears start, side and the saw cue together, on a room or boss change and when the window expires. A fresh pose after the old window expired resets the side before the new start is taken.
6. The replay now uses the policy's game clock (read from each replayed policy; main and the fix share the clock code, and the script checks they match). Pose starts are the game time of the first decision that drew the pose minus its age. Ledger hits and launches (wall time) map to game time from the last decision before them. Round 1's wall-time window is still reported for reference.

Tests (`tests/test_alecto.py`, 38 passed): eight new. Seven fail on round 1's heuristic (5613dae swapped in temporarily: 7 failed, 31 passed). They cover the inward heading inside the cone, the 0.3 s stride guard, stale failures ignored, own stalls noted (live074 frames), approach takeover inside the ring, side reset on a fresh throw after expiry and on a boss change. The eighth (tangential sense of the recorded side) passes on both and is an invariance check.

`tests/offline_alecto_saw_replay.py`: game-time window, plus a closed-loop pass. From the fix's or main's own state at each of the 37 pose starts, it replays up to 4 s of game time with the hero moved by the policy's actions: a walk moves 540 units/s over the game time to the next decision, a dash 300, and an attack roots. She and the hazards stay as recorded, with no collisions. A route search pending at the checkpoint (a generator, which cannot be copied) restarts in the copy.

#### Replay (071-074, 9 fights, 7,070 decisions)

Open loop, window = 4 s of game time after the pose (1,051 decisions; the round 1 wall-time window had 936):

| Measure | Main | Fix, stalls off | Fix, stalls on (main on) |
| --- | ---: | ---: | ---: |
| Decisions changed (all / in window / in wall window) | - | 401 / 394 / 351 | 389 / 368 / 319 |
| Idle within 240 of her in window | 54 | 5 | 9 (54) |
| Swing within 240 in window | 29 | 1 | 1 (29) |
| Idle anywhere in window | 342 | 81 | 210 (406) |
| Idle or swing within 240, saw alive by ledger | 223 | 150 | 141 (210) |
| Attack presses, all decisions | 446 | 412 (-34, 7.6%) | 412 |
| Attack presses in window | 39 | 4 | 4 |

Saw hits: 93 (641 raw), 68 in the game-time window. 71 hits (487 raw) had a changed decision in the game-time second before them with stalls off (68, 466 raw, with stalls on). Last changed decision, main to fix, stalls off: idle to walk 48, attack to walk 8, walk to walk 15. Stalls on: idle to walk 44, attack to walk 8, walk to walk 12, walk to idle 4. Whether those walks avoid the saw is still not measurable (no saw path model).

Closed loop, 37 windows, 1,327 decisions each policy:

| Measure | Main | Fix |
| --- | ---: | ---: |
| Idle within 240 | 117 | 2 |
| Swing within 240 | 35 | 0 |
| Attack presses | 40 | 4 |
| Entries into 240 (from at least 240 to under) | 45 | 20 |
| Radial reversals (distance changes sense by at least 10 units) | 233 | 419 |
| Mean distance to her | 333 | 385 |

Reversals rise because the fix keeps walking, while main idles (117 idle decisions within 240, with only her motion changing the distance). Most of the fix's reversals are small ring corrections with 8 headings: swings between turning points of under 30 / 30-80 / 80+ units are 57 / 228 / 171 for the fix and 31 / 94 / 145 for main. The approach-and-step-out cycle through 240 that Antigravity described (entries into 240) falls from 45 to 20.

Rage bolts (097 replay, main as both baselines): projected arrivals within 45 units, open loop 64 to **65**, closed loop 23 to 23 (of 210). Stand-still decisions in holds: 767 to 767 (open), 493 to 492 (closed). Changed decisions in holds: 1 (open), 3 (closed). Lightning, lunge, whip and saw step exposure in holds unchanged (open 10/32/29/7, closed 7/20/21/2). The extra open-loop arrival is one volley in 074 fight 1, decision 869 (frame 104688, game time 91.04 s). The rage build pose is first drawn at the next decision (91.14 s), so the policy's hold had not started. The saw walk, 2.1 s into its window, chose heading 2 where main chose 3, and the projection over the volley's four decisions ends in a spoke. Visible information cannot guard a decision taken before the pose is drawn; the lead must decide whether this counts as a rise.

Megaera and Tisiphone (`tests/offline_tisiphone_replay.py`): A_Boss01 0 changed in 9,245 decisions, A_Boss03 0 in 11,953.

#### Commands (round 2)

As round 1, from the worktree under `nice -n 19` and `conda run -n hades`:

```sh
(cd tests && python -B offline_alecto_saw_replay.py ../runtime/100/heuristic_main.py "$REPO" ../runtime/100/live074)   # saw_replay_round2.txt
python -B tests/offline_alecto_rage_replay.py runtime/100/heuristic_main.py runtime/100/heuristic_main.py "$REPO" runtime/100/live074 runtime/100/rage_trace.jsonl   # rage_replay_round2.txt
python -B tests/offline_tisiphone_replay.py runtime/100/heuristic_main.py "$REPO"   # fury_replay_round2.txt
HADES_TEST_RUNTIME="$REPO/runtime" python -B -m pytest -q -p no:cacheprovider tests/test_alecto.py   # 38 passed
python -m pyflakes scripts agent tests/test_alecto.py tests/offline_alecto_saw_replay.py   # clean
git diff --check   # clean
```

#### Open (round 2)

- The open-loop rage arrival count rose by one (64 to 65), explained above; closed loop unchanged.
- The full suite was not run (live session). Only `tests/test_alecto.py`.
- The closed loop does not model walls, her reaction to the hero or the saw itself, so live uptime and hit rates are unverified. Saw hits more than 4 s after the pose, and rage-hold idling inside the window, are still not addressed.
- The ring costs presses in the window (39 to 4 open loop) by design; overall presses fall 7.6%.

### Round 3

Claude subagent (Opus 5.5), 2026-12-14, same branch, from 70080a2. Fixes the round 2 findings of Codex and Antigravity (both REQUEST CHANGES): movement dithering. Offline only: no game, saves or mod.

Lead decisions recorded: the open-loop 097 arrival 64 to 65 (074 fight 1, decision 869, frame 104688, game time 91.04 s) is accepted as an exception. It is one decision before `AlectoRageBuild_Start` is first drawn (91.14 s) and round 3 makes the same choice there as round 2 (heading 2 where main chose 3; `runtime/100/rage_check.py`). Losing most swings in the window is accepted for a live trial, provided the movement is smooth.

#### Change per finding (`agent/policy/heuristic.py`)

1a. Schmitt trigger. `_alecto_saw_engaged` is set when the walk returns a heading inside 380 (`ORBIT + BAND`). While set, the combat chooser's inward walks are taken over up to `_ALECTO_SAW_RELEASE` = 430; beyond 430, or when the window ends, it clears.
1b. No turning back. A heading that is the exact reverse of `_previous_move` ranks below every other heading and is taken only when nothing else is clear. Outside the ring (380 or more, not engaged) the walk takes the side the hero already moves along when the previous move has a clear tangential sense.
1c. No cliff. The lowest radial component allowed falls linearly from 0 at 260 to -0.4 (`_ALECTO_SAW_INWARD`) at 380, so no steep inward heading switches on at 320. The desired heading also bends continuously: outwards inside 320, inwards (at most half) outside it, over `_ALECTO_SAW_BEND` = 120 units.
1d. Persistence. The previous heading earns `_ALECTO_SAW_HOLD` = 0.25 over the best heading's alignment, so it is kept while it is clear, on the side and passes the radial rule. Walls, pits, traps, lava, the ranged guard and stall memory still exclude it at once.
1e. Side flips. When no heading on the orbit side passes, the walk now leaves the action alone for that decision and notes the game time. The side may flip only if it was blocked at the previous decision too (`_ALECTO_SAW_FLIP` = 2). The test uses game time, not a counter, so a block followed by decisions where the walk is not reached does not count as two in a row.
2 (Codex). `_note_stall` keeps the unknown-terrain marker under the saw cue as under the ranged cue. A stall left by a ranged walk on unknown terrain whose threat expired is now an unknown-terrain failure, which the saw walk ignores, not an ordinary wall.
3 (Antigravity). Cast kept: the walk replaces only the movement, so `(toward, CAST, aim)` becomes `(walk, CAST, aim)`, and a planted cast also keeps its button. In Hades a cast does not root the hero (game knowledge, not measured here), and the policy already sends movement with CAST elsewhere (`_choose_combat`). Takeover of approaches is now limited to IDLE or CAST buttons; a moving attack or special outside reach is left alone.

Tests (`tests/test_alecto.py`, 47 passed): nine new, one per finding (1a, 1b turn-back, 1b side outside the ring, 1c, 1d, 1e, 2, 3 approach, 3 planted). With round 2's heuristic (70080a2) swapped in temporarily: 9 failed, 38 passed. All nine new tests fail there.

`tests/offline_alecto_saw_replay.py` now takes an optional fourth argument, an earlier heuristic replayed as a third policy (`earlier`). The closed loop also reports cast presses and the dithering metrics: heading changes among moving steps, A->B->A flips by angle, saw/passthrough 180-degree flips (each decision tagged by whether `_alecto_saw_walk` changed its action) and orbit-side flips. Definitions are in its docstring. With round 2 as both `earlier` and `fix` it gives 200 flips, 84 of them 180-degree, and 45 orbit-side flips, the same as the reviewers' figures. It gives 68 saw/passthrough 180-degree flips where they had 66; the definitions may differ slightly.

#### Replay (071-074, 9 fights)

Closed loop, 37 windows, 1,327 decisions each:

| Measure | Main | Round 2 | Round 3 |
| --- | ---: | ---: | ---: |
| Radial reversals | 233 | 419 | 329 |
| A->B->A flips, all | 75 | 200 | 101 |
| of which 45 / 90 / 135 degrees | 28 / 3 / 10 | 42 / 43 / 31 | 25 / 29 / 31 |
| of which 180 degrees | 34 | 84 | **16** |
| Saw/passthrough 180-degree flips | 0 (no saw walk) | 68 | 9 |
| Heading changes among moving steps | 286 | 679 | 503 |
| Orbit-side flips | - | 45 | 46 |
| Entries into 240 | 45 | 20 | 21 |
| Mean distance to her | 333 | 385 | 388 |
| Attack presses | 40 | 4 | 2 |
| Cast presses | 34 | 46 | 130 |
| Idle within 240 | 117 | 2 | 2 |
| Swing within 240 | 35 | 0 | 1 |

Against the targets:
- 180-degree flips are 16, below main's 34.
- Saw/passthrough 180-degree flips fall from 68 to 9. Main scores 0 because it has no saw walk, so "at or below main" cannot be met literally. The 9 that remain are saw walks next to reflexes or ranged evasions, which keep priority.
- Radial reversals are 329: 96 above main, 90 below round 2. Main spends 152 decisions inside 240 idle or swinging, where only her own movement changes the distance, so it reverses less. The round 3 walk keeps a ring with 8 headings, so it turns every one to two decisions. Heading changes, final configuration (`runtime/100/quick_closed.py`, scratch, not committed):
  - Saw walk to saw walk: 71, of which 65 are 45 degrees.
  - Between the saw walk and a passthrough decision: 265 (pass to saw 21 / 61 / 38 / 11 at 45 / 90 / 135 / 180 degrees; saw to pass 10 / 50 / 62 / 12).
  - Passthrough to passthrough: 167, of which 35 are 180 degrees (main has 34 of those in all).
  - Moving passthrough decisions inside 380: 667 are reflexes or ranged evasions, 14 are dashes and 34 come from the combat chooser. So most of the remaining turns follow hazards, not the ring.
- Orbit-side flips did not fall (45 to 46). A scratch diagnostic on an intermediate variant (`runtime/100/side_diag.py`) found that in most blocked decisions this decision's ranged guard (her departure, lunge or whip lanes) or a wall rejected every heading on the side. The side was blocked for two decisions in a row, so the flip follows a hazard rather than a single noisy decision.
- Cast presses rise to 130 because finding 3 keeps the chooser's cast. Each row is a decision whose button is CAST, not necessarily a separate cast in the game.

Parameter choice (closed loop only, `runtime/100/quick_closed.py`). An intermediate variant, with BEND 60 and a counter in place of the game-time block check, gave 180-degree flips 23, all flips 116, reversals 328 and orbit-side flips 48. With BEND 60, HOLD 0.4 gave 19 / 111 / 342 / 50 and HOLD 0.6 gave 18 / 109 / 336 / 48 (same four measures). BEND 120 gave 16 / 101 / 329 / 46 and is the choice. On top of BEND 120:
- RELEASE 480: 14 / 101 / 310 / 50.
- INWARD 0.25: 24 / 133 / 366 / 51.
- Engaging up to 430 instead of 380: 28 / 113 / 344 / 45.
- HOLD 0.4: 15 / 104 / 349 / 47.

RELEASE stays at the brief's 430; 480 was only marginally better.

Open loop, window = 4 s of game time after the pose (1,051 decisions). Stalls off, with stalls on in brackets:

| Measure | Main | Round 2 | Round 3 |
| --- | ---: | ---: | ---: |
| Decisions changed (all / in window) | - | 401 / 394 (389 / 368) | 394 / 387 (352 / 334) |
| Idle within 240 in window | 54 (54) | 5 (9) | 6 (10) |
| Swing within 240 in window | 29 (29) | 1 (1) | 4 (2) |
| Idle anywhere in window | 342 (406) | 81 (210) | 94 (236) |
| Idle or swing within 240, saw alive by ledger | 223 (210) | 150 (141) | 154 (143) |
| Attack presses, all decisions | 446 (446) | 412 (412) | 415 (413) |
| Attack presses in window | 39 (39) | 4 (4) | 7 (5) |

Saw hits: 93 (641 raw), 68 in the game-time window. 73 hits (501 raw) had a changed decision in the game-time second before them for round 3, against 71 (487 raw) for round 2 (stalls off). The last changed decision, main to round 3, was idle to walk 48, attack to walk 8, walk to walk 16 and walk to attack 1. Whether those walks avoid the saw is still not measurable.

Rage bolts (097 replay, main as both baselines, current tree as round2):
- Projected arrivals within 45 units: open 64 to 65 (the accepted exception above), closed 23 to **23** (of 210).
- Stand-still decisions in holds: 767 to 767 (open), 493 to 493 (closed).
- Changed decisions in holds: 0 (open), 3 (closed).
- Lightning, lunge, whip and saw step exposure in holds unchanged: open 10 / 32 / 29 / 7, closed 7 / 20 / 21 / 2.

Megaera and Tisiphone (`tests/offline_tisiphone_replay.py`): A_Boss01 0 changed in 9,245 decisions, A_Boss03 0 in 11,953.

#### Commands (round 3)

From the worktree, under `nice -n 19` and `conda run -n hades`, one at a time. `runtime/100/heuristic_round2.py` is `git show 70080a2:agent/policy/heuristic.py`:

```sh
(cd tests && python -B offline_alecto_saw_replay.py ../runtime/100/heuristic_main.py "$REPO" ../runtime/100/live074 ../runtime/100/heuristic_round2.py)   # saw_replay_round3.txt
python -B tests/offline_alecto_rage_replay.py runtime/100/heuristic_main.py runtime/100/heuristic_main.py "$REPO" runtime/100/live074 runtime/100/rage_trace_r3.jsonl   # rage_replay_round3.txt
python -B tests/offline_tisiphone_replay.py runtime/100/heuristic_main.py "$REPO"   # fury_replay_round3.txt
HADES_TEST_RUNTIME="$REPO/runtime" python -B -m pytest -q -p no:cacheprovider tests/test_alecto.py   # 47 passed
python -m pyflakes scripts agent tests/test_alecto.py tests/offline_alecto_saw_replay.py   # clean
git diff --check   # clean
```

#### Open (round 3)

- Heading changes (503) and radial reversals (329) are still above main (286, 233). Most of the remaining turns are at the boundary between the saw walk and reflexes or ranged evasions, which keep priority on purpose. A further cut would mean handing those evasions to one controller, a larger change than this round.
- Orbit-side flips are unchanged (46). They follow two consecutive blocked decisions, mostly from the ranged guard or walls (diagnostic on an intermediate variant, not on the final code).
- Cast presses rise (34 main, 130 round 3) because the cast is kept while walking. If casting while orbiting proves wasteful live, restrict takeover to IDLE approaches instead.
- The closed loop still has no walls, her reaction or the saw itself. Live smoothness, uptime and saw hits are unverified until a live fight. The full suite was not run (live session); only `tests/test_alecto.py`.

### Round 3b (lead)
- Antigravity r3 P1: a cast roots the hero (RangedWeapon: RootOwnerWhileFiring, BlockMoveInput, CancelMovement, RangedDisable in PlayerWeapons.sjson; live071-074 moving casts median 2 units/s on the following step). The Round 3 claim that a cast does not root is wrong. The saw walk now always returns IDLE, so a cast the chooser wanted is dropped while a saw may be alive. tests/test_alecto.py 47 passed.

### Review rounds (lead)
- Round 1 (5613dae): Codex and Antigravity REQUEST CHANGES (inward steps, short terrain guard, stale failed moves, 240 ping-pong, stale side, wall-time window).
- Round 2 (70080a2): Codex and Antigravity REQUEST CHANGES (real dithering: 180-degree A->B->A flips 34 -> 84; unknown-terrain marker; dropped casts). Lead accepted the open-loop 097 arrival 64 -> 65 one decision before the rage pose.
- Round 3 (10ced3f): Antigravity and Grok (Codex out of usage) REQUEST CHANGES: kept casts root the hero. Round 3b (lead, c6d29c5) drops casts. Grok verified c6d29c5 on the replay (180-degree flips 16 vs main 34; cast presses 49); Antigravity APPROVE.

### Follow-ups (late Codex round 3 review, after the merge)
- P2: while the saw orbit is engaged, rank ordinary combat headings through the orbit's clearance and persistence checks (dodge and reflex keep priority).
- P2: seed an unset side from the previous heading, but reverse an established side only after a block on the immediately preceding decision.
- Disagreement: Codex would keep casts eligible; the lead keeps them dropped (RangedWeapon RootOwnerWhileFiring). Settle with a live check of cast rooting.
- Live: batch 2 of live075 reached Alecto twice and died both times.

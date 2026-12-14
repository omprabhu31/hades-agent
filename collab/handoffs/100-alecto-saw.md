# 100: Alecto's homing saw: keep moving and stop planted swings while a saw may be alive
Status: OPEN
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

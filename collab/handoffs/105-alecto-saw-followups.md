# 105: Alecto saw orbit follow-ups (combat moves through the orbit checks, side seeding)
Status: DONE (merged 8aca010, 2026-12-14; needs a live check)
Owner: Codex

## Goal
Close the two P2 findings from the late Codex review of 100, so that while the saw orbit is engaged the hero's ordinary combat moves cannot undo the orbit, and the orbit side is chosen and reversed for the right reasons. Keep the 100 behaviour otherwise.

## Context
- Read `collab/handoffs/100-alecto-saw.md` in full (rounds 1-3, the replay tables and the follow-ups at the end).
- Code: `agent/policy/heuristic.py`, `_alecto_saw_walk`, `_reset_alecto_saw`, `_alecto_threats`, the `_ALECTO_SAW_*` constants, and the three call sites near the end of `_choose`.
- Findings to fix:
  1. P2: while the saw orbit is engaged (`_alecto_saw_engaged`), ordinary combat headings (the chooser's own walks, not only IDLE/CAST approaches) bypass the orbit's clearance and persistence checks, so they can break the ring. Rank them through the same checks (walls, pits, traps, lava, ranged guard, stall memory, radial rule, persistence). Dodges, wind-up reflexes and the 097 rage hold keep priority and are not rewritten.
  2. P2: the side rule. Seed an unset side from the previous heading's tangential sense; reverse an established side only after a block on the immediately preceding decision (check that the current two-block rule cannot be bypassed, e.g. by a block, an unreached decision, then a block).
- Lead decision on casts: casts stay as merged main has them (100 round 3b: an orbit walk drops CAST to IDLE, because a cast roots the hero). Do not change this. (Corrected by the lead after the brief was sent; the first version wrongly said the button was kept.)
- Tools: `tests/offline_alecto_saw_replay.py` (open and closed loop, optional earlier heuristic as a third policy), `tests/offline_alecto_rage_replay.py`, `tests/offline_tisiphone_replay.py`. Fight extracts in the main checkout under `runtime/analysis/live074/` (copy to your worktree's `runtime/`, which is git-ignored).

## Scope
- May edit: `agent/policy/heuristic.py`, `tests/test_alecto.py`, `tests/offline_alecto_saw_replay.py`, this handoff's Report section.
- Must not touch: `mod/`, `agent/env/`, `scripts/`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- Visible information only: the policy uses obs and its own input history; `info` only for offline scoring.
- The user is using the Mac. Do not launch the game, touch saves or install the mod. Run everything under `nice -n 19`; keep to one process at a time.
- Public repo: no absolute home paths or personal details in committed files. British English, no em-dashes. Commit only on branch `fix/105-alecto-saw-followups` in your worktree, staging specific paths. Every number in the report traces to a command you ran.

## Acceptance criteria
- Regression tests in `tests/test_alecto.py`, one per finding (plus the bypass case for 2), that fail on main and pass after. Say how you checked they fail on main.
- Saw replay (open and closed loop, main as baseline, main also as `earlier` or omitted): report the same closed-loop table as 100 round 3 (radial reversals, A->B->A flips by angle, 180-degree flips, saw/passthrough flips, orbit-side flips, entries into 240, mean distance, attack and cast presses, idle and swing within 240). Orbit-side flips (46 on main) should fall; 180-degree flips must not rise above main's.
- Rage replay: projected arrivals and hold stand-stills no worse than main. Megaera and Tisiphone: 0 decisions changed.
- `nice -n 19 conda run -n hades python -m pytest -q tests` (full suite) and `python -m pyflakes scripts agent` clean; `git diff --check` clean.

## Report
Implemented offline on `fix/105-alecto-saw-followups` from main `0bc1fae`.

- `agent/policy/heuristic.py` ranks ordinary combat walks, including planner walks, through the engaged orbit's existing checks. If no heading passes, it holds the movement and prevents generic stall recovery from substituting a walk. Dodge, wind-up and rage priorities stay in place.
- The previous heading seeds an unset side. An established side can flip only after the immediately preceding decision was blocked and the current side still fails independently of the current ranged guard. The first trial with the two-decision check alone produced 54 orbit-side flips and 22 reversals of 180 degrees. Letting the ranged guard veto individual walks without steering the orbit side brought both measures below main.
- The Context's cast note describes round 3 before the lead's round 3b change. This patch preserves the merged round 3b rule: when the orbit substitutes a walk, it uses IDLE to keep the cast from rooting the hero.
- `tests/test_alecto.py` covers ordinary and planner walk takeover, side seeding and retention, a skipped orbit decision between blocks, and the temporary ranged guard. The replay documentation now describes saw/passthrough tags for either baseline.

### Closed-loop saw replay

Nine fights from live071 to live074, 37 windows and 1,327 decisions per policy.

| Measure | Main | Fix |
| --- | ---: | ---: |
| Radial reversals | 329 | 286 |
| A->B->A flips, all | 101 | 76 |
| A->B->A flips, 45 / 90 / 135 degrees | 25 / 29 / 31 | 27 / 24 / 14 |
| A->B->A flips, 180 degrees | 16 | 11 |
| Saw/passthrough 180-degree flips | 9 | 1 |
| Heading changes among moving steps | 503 | 424 |
| Orbit-side flips | 46 | 26 |
| Entries into 240 | 21 | 10 |
| Mean distance to her | 388 | 395 |
| Attack presses | 2 | 2 |
| Cast presses | 49 | 48 |
| Idle within 240 | 2 | 2 |
| Swing within 240 | 1 | 0 |

### Open-loop saw replay

7,070 decisions. The policy sees the recorded hero positions in both runs.

| Measure | Main, stalls off | Fix, stalls off | Main, stalls on | Fix, stalls on |
| --- | ---: | ---: | ---: | ---: |
| Decisions changed vs main, all / in window | 0 / 0 | 97 / 92 | 0 / 0 | 119 / 85 |
| Idle within 240 in window | 6 | 7 | 10 | 11 |
| Swing within 240 in window | 4 | 5 | 2 | 1 |
| Idle anywhere in window | 94 | 128 | 236 | 263 |
| Idle or swing within 240 while saw alive by ledger | 154 | 156 | 143 | 143 |
| Attack presses | 415 | 416 | 413 | 412 |

Rage replay: projected arrivals within 45 units stayed at 65 open loop and 23 closed loop out of 210 volleys. Stand-stills in holds stayed at 767 open loop and 493 closed loop, with zero changed decisions in the holds. Cross-Fury replay: Megaera 0 of 9,245 decisions changed, Tisiphone 0 of 11,953.

### Verification

`REPO` was the main checkout. Copied the nine fight extracts to `runtime/105/live074` and saved the main policy with `git show 0bc1fae:agent/policy/heuristic.py`. Ran each Python command below under `nice -n 19 /opt/miniconda3/bin/conda run -n hades`, sequentially, with `PYTHONPATH=.:tests` and `HADES_TEST_RUNTIME="$REPO/runtime"`.

```sh
python -B tests/offline_alecto_saw_replay.py runtime/105/heuristic_main.py "$REPO" runtime/105/live074
python -B tests/offline_alecto_rage_replay.py runtime/105/heuristic_main.py runtime/105/heuristic_main.py "$REPO" runtime/105/live074 runtime/105/rage_trace.jsonl
python -B tests/offline_tisiphone_replay.py runtime/105/heuristic_main.py "$REPO"
python -m pytest -q tests/test_alecto.py
python -m pytest -q tests
python -m pyflakes scripts agent tests/test_alecto.py tests/offline_alecto_saw_replay.py
git diff --check
```

All replays completed. Alecto tests passed (51). Full suite passed (1,655 passed, 16 skipped). Pyflakes and diff checks were clean. To check the regressions on main, loaded the saved main heuristic with `offline_tisiphone_replay.load_policy`, assigned it to `agent.policy.HeuristicPolicy` before test collection, and ran `pytest -q tests/test_alecto.py -k 'engaged_saw_orbit or seeds_an_unset or intervening_reflex or only_the_ranged_guard'`. All five selected cases failed at their behavioural assertions on main. Logs are under `runtime/105/` (git-ignored).

### Open

The replay projects movement with recorded boss and hazards. It cannot measure saw hits avoided, collision outcomes or live attack uptime. Open-loop idle decisions increased as blocked orbit walks held their position.

### Round 2

Implemented and verified offline on `fix/105-alecto-saw-followups`, following the reviews of `d7e9ae1`.

- `agent/policy/heuristic.py` takes a clear opposite-side step when the ranged guard alone blocks the intended side, keeping the stored orbit direction. If an established orbit would send the hero directly backwards, it first tries the smallest turn that passes the clearance checks and the radial limit. A radial detour leaves the stored side alone. The initial opposite-side fallback without this turn check reduced still decisions to 163 but raised 180-degree flips to 38. The turn check brought those flips back to 16.
- When both sides fail, the policy passes through the original movement and keeps normal recovery available. It strips planted casts and swings within reach, including a moving fallback cast if later movement checks stop the walk. It uses `approach_pulse` to distinguish actual planner steps from other reflex walks.
- `tests/test_alecto.py` exercises repeated ranged vetoes, the fallback buttons and veto cleanup, the downstream trap filter, radial detours and reflex passthrough through `policy.act`. `tests/offline_alecto_saw_replay.py` counts decisions with no movement input and non-rage streaks of at least three such decisions. The streak count includes every run, including separate runs within the same window.

#### Closed-loop saw replay

Nine fights from live071 to live074, 37 windows and 1,327 decisions per policy.

| Measure | Main | Round 1 | Round 2 |
| --- | ---: | ---: | ---: |
| Still decisions | 197 | 300 | 163 |
| Non-rage still streaks of 3+ decisions | 9 | 25 | 9 |
| Windows with a non-rage still streak of 3+ decisions | 9 | 22 | 9 |
| Radial reversals | 329 | 286 | 346 |
| A->B->A flips, all | 101 | 76 | 106 |
| A->B->A flips, 45 / 90 / 135 degrees | 25 / 29 / 31 | 27 / 24 / 14 | 26 / 22 / 42 |
| A->B->A flips, 180 degrees | 16 | 11 | 16 |
| Saw/passthrough 180-degree flips | 9 | 1 | 0 |
| Heading changes among moving steps | 503 | 424 | 560 |
| Orbit-side flips | 46 | 26 | 16 |
| Entries into 240 | 21 | 10 | 11 |
| Mean distance to her | 388 | 395 | 390 |
| Attack presses | 2 | 2 | 0 |
| Cast presses | 49 | 48 | 49 |
| Idle within 240 | 2 | 2 | 5 |
| Swing within 240 | 1 | 0 | 0 |

#### Open-loop saw replay

7,070 decisions. The policy sees the recorded hero positions.

| Measure | Main, stalls off | Round 2, stalls off | Main, stalls on | Round 2, stalls on |
| --- | ---: | ---: | ---: | ---: |
| Decisions changed vs main, all / in window | 0 / 0 | 75 / 73 | 0 / 0 | 79 / 71 |
| Idle within 240 in window | 6 | 6 | 10 | 9 |
| Swing within 240 in window | 4 | 0 | 2 | 0 |
| Idle anywhere in window | 94 | 89 | 236 | 236 |
| Attack presses | 415 | 412 | 413 | 411 |

Rage projected arrivals within 45 units stayed at 65 open loop and 23 closed loop out of 210 volleys. Hold stand-stills stayed at 767 open loop and 493 closed loop. No decisions changed in either rage hold replay. Megaera had 0 changed decisions out of 9,245 and Tisiphone had 0 out of 11,953.

#### Verification

Used the main heuristic at `0bc1fae`, the round 1 heuristic from `git show d7e9ae1:agent/policy/heuristic.py`, and the same extracts as round 1. Ran the commands sequentially under `nice -n 19 /opt/miniconda3/bin/conda run -n hades` with `PYTHONPATH=.:tests` and `HADES_TEST_RUNTIME="$REPO/runtime"`.

```sh
python -B tests/offline_alecto_saw_replay.py runtime/105/heuristic_main.py "$REPO" runtime/105/live074 runtime/105/round2/heuristic_round1.py
python -B tests/offline_alecto_rage_replay.py runtime/105/heuristic_main.py runtime/105/round2/heuristic_round1.py "$REPO" runtime/105/live074 runtime/105/round2/rage_trace.jsonl
python -B tests/offline_tisiphone_replay.py runtime/105/heuristic_main.py "$REPO"
python -m pytest -q tests/test_alecto.py
python -m pytest -q tests
python -m pyflakes scripts agent tests/test_alecto.py tests/offline_alecto_saw_replay.py
git diff --check
```

The replays completed. The Alecto file had 58 passing tests. The full suite had 1,662 passing tests and 16 skips. Pyflakes and diff checks were clean. Substituting each saved baseline via `load_policy` before pytest collection gave four behavioural failures on main (`engaged_saw_orbit or seeds_an_unset or intervening_reflex`) and eight on round 1 (`temporary_ranged_block or falls_back_without_planting or non_planner_reflex or trap_filter_stops or radial_step`). Logs are under `runtime/105/round2/` (git-ignored).

#### Open

Round 2 increases radial reversals and heading changes against main, even as it reduces still decisions and orbit-side flips. Closed-loop attack presses fall to zero over the sampled windows. Live saw damage, collisions and attack uptime remain unverified.

### Round 3

Fixed the departure-lane detour on `fix/105-alecto-saw-followups` after the review of `fe195dd`. In `agent/policy/heuristic.py`, the 180-degree branch now ranks the original reverse and all otherwise clear detours by whether they strictly improve clearance from each occupied ranged zone, considering the most exposed zone first. It uses the same nominal endpoint as the ranged walk guard. Turn size breaks ties, so a radial detour remains available at equal hazard progress. This keeps the existing clearance and radial checks and prevents a centreline step that only ties the ranged guard from beating a step that exits the lane.

`tests/test_alecto.py` builds the departure lane from Alecto's visible saw pose and uses the actual ranged guard. The guard accepts both east and south, but the previous policy picked east (move 1) along the centreline. The corrected policy picks south (move 7) to gain clearance. The radial detour case without an occupied lane still passes.

#### Closed-loop saw replay

Nine fights from live071 to live074, 37 windows and 1,327 decisions per policy.

| Measure | Main | Round 2 | Round 3 |
| --- | ---: | ---: | ---: |
| Still decisions | 197 | 163 | 163 |
| Non-rage still streaks of 3+ decisions | 9 | 9 | 9 |
| Windows with a non-rage still streak of 3+ decisions | 9 | 9 | 9 |
| Radial reversals | 329 | 346 | 346 |
| A->B->A flips, all | 101 | 106 | 106 |
| A->B->A flips, 45 / 90 / 135 degrees | 25 / 29 / 31 | 26 / 22 / 42 | 26 / 22 / 42 |
| A->B->A flips, 180 degrees | 16 | 16 | 16 |
| Saw/passthrough 180-degree flips | 9 | 0 | 0 |
| Heading changes among moving steps | 503 | 560 | 560 |
| Orbit-side flips | 46 | 16 | 16 |
| Entries into 240 | 21 | 11 | 11 |
| Mean distance to her | 388 | 390 | 390 |
| Attack presses | 2 | 0 | 0 |
| Cast presses | 49 | 49 | 49 |
| Idle within 240 | 2 | 5 | 5 |
| Swing within 240 | 1 | 0 | 0 |

Across the 7,070 open-loop decisions, round 3 matched round 2's totals. Against main, 75 decisions changed with stalls off (73 in the saw window) and 79 with stalls on (71 in the window). Swings within 240 in the saw window stayed at zero in both modes.

Rage projected arrivals within 45 units remained at 65 open loop and 23 closed loop out of 210 volleys. Hold stand-stills remained at 767 open loop and 493 closed loop. No decisions changed in the rage holds. Megaera had 0 changed decisions out of 9,245 and Tisiphone had 0 out of 11,953.

#### Verification

Ran each Python command sequentially under `nice -n 19 /opt/miniconda3/bin/conda run -n hades` with `PYTHONPATH=.:tests` and `HADES_TEST_RUNTIME="$REPO/runtime"` for the replays and full suite. Used the same main heuristic and extracts as earlier rounds and saved the round 2 heuristic with `git show fe195dd:agent/policy/heuristic.py`.

```sh
python -m pytest -q tests/test_alecto.py -k detour_leaves_the_departure_lane
python -m pytest -q tests/test_alecto.py
python -B tests/offline_alecto_saw_replay.py runtime/105/heuristic_main.py "$REPO" runtime/105/live074 runtime/105/round3/heuristic_round2.py
python -B tests/offline_alecto_rage_replay.py runtime/105/heuristic_main.py runtime/105/round3/heuristic_round2.py "$REPO" runtime/105/live074 runtime/105/round3/rage_trace.jsonl
python -B tests/offline_tisiphone_replay.py runtime/105/heuristic_main.py "$REPO"
python -m pytest -q tests
python -m pyflakes scripts agent tests/test_alecto.py tests/offline_alecto_saw_replay.py
git diff --check
```

Ran the new regression against the unchanged round 2 policy first. It failed on the chosen heading. With the fix, all 59 Alecto tests passed. All replays completed and the full suite returned 1,663 passed and 16 skipped. Pyflakes and diff checks were clean. Logs are under `runtime/105/round3/` (git-ignored).

#### Open

The regression directly exercises the centreline tie. The fight replays retain round 2's aggregate results. Live saw damage, collisions and attack uptime remain unverified.

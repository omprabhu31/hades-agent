# 097: Alecto rage bolts: stand in a spoke gap, not on a spoke
Status: DONE (merged 2026-12-13; needs a live check)
Owner: Codex

## Goal
During Alecto's rage build (HarpyBuildRageBlast), the hero should stand or move in a gap between bolt spokes instead of standing still on a spoke. Recorded rage-bolt volleys that land on a hero the policy leaves on a spoke should fall clearly, without raising saw, lunge or lightning exposure or cutting attack uptime much outside the rage hold.

## Context
- **Analysis:** `runtime/analysis/alecto/b02_check.md` in the main checkout (git-ignored; read it from `<repo>/runtime/analysis/alecto/`, where `<repo>` is the main checkout path you are given). Scripts there: `b02_spokegap.py`, `b02_harness.py`, `b02_holdtrace.py`, `b02_ragefacing.py`, `b02_bolttiming.py`, `b02_boltmodel.py`, `b02_replay.py`, `b02_classify.py`. Fight extracts (A_Boss02 bridge rows): `<repo>/runtime/analysis/live074/b02_*.jsonl` (live070b, 071b f0-f3, 072 f0, 073 f0-f1, 074 f0-f1). Copy what you need into your worktree's `runtime/097/` (git-ignored).
- **Findings (lead re-ran b02_spokegap.py and got the same numbers):**
  - Ten bolt spokes, 36 degrees apart, anchored on her facing (`boss["angle"]` in obs), which stays fixed through a build. Five volleys 0.75 s apart (`_ALECTO_RAGE_HOLD = 3.4`).
  - On the 071-074 fights, 210 volleys: hit 75 of 102 when the hero was within 45 units sideways of a spoke, 5 of 108 when 45 or more. By angular offset from the nearest spoke: 0-6 deg 56/72, 6-12 deg 19/77, 12-18 deg 5/61.
  - 48 hits (189 raw) were on a hero standing still 250-460 units out while the hold was active. The report traces the standing still to the second `_evade_ranged(..., preferred)` call in `_choose` (around heuristic.py line 3728), which turns approach and casts into "stand still" while the 235-unit spacing zone is urgent. Verify this.
  - The 235-unit escape (`_ALECTO_RAGE_ESCAPE`) works: 4 hits inside it. Builds starting within 95 units cost 68 raw (P3, out of scope unless the fix covers it cheaply).
  - Mid-gap bearings are her facing + 18 + 36k degrees (check the sign and anchor against the data before relying on it).
- **Code:** `agent/policy/heuristic.py`: `_ALECTO_*` constants (around line 195), `_alecto_threats` (around line 1877), `_alecto_close_escape`, `_evade_ranged`, and the `_choose` flow. `_RangedZone` supports lanes (`(sin, cos)` normals, `forward_reach`); 095/096 built Tisiphone ring lanes in `_tisiphone_ring_lanes` and may be a useful pattern.
- Game data for the bolts: `HarpyBuildRageBlast` in `EnemyWeapons.sjson` / `EnemyProjectiles.sjson` / `WeaponData.lua` under `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/` (projectile speed, spread, count, collision size). Use it to ground lane width.

## Scope
- **May edit:** `agent/policy/heuristic.py`, tests under `tests/` (a new `tests/test_alecto.py` and, if worth it, `tests/offline_alecto_replay.py` modelled on `tests/offline_tisiphone_replay.py`), and this handoff's Report section.
- **Must not touch:** `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `mod/`, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- **Visible information only.** The policy uses `obs` and its own input history. Hidden values (`info`, including `info.heroDamage` and `info.shots`) are for fitting, logging and offline evaluation only, never policy input.
- Do not launch the game, touch saves or install the mod.
- The repo is public: no absolute home paths, secrets or personal details in committed files. British English, no em-dashes in docs and comments.
- Commit only on your worktree branch `fix/097-alecto-rage-gaps`. Stage specific paths.
- Every number in the report must trace to a command you ran.

## Acceptance criteria
- Evidence for the spoke geometry used (game data and/or the recorded volleys), and for the cause of standing still.
- Offline replay of the 071-074 Alecto fights (and 070b if useful), main against the fix:
  - decisions changed;
  - rage volleys with the hero within 45 units sideways of a spoke at arrival (as the policy would place it; a replay holds the recorded hero position, so also report the policy's chosen heading/target per decision during holds and whether it heads to a gap);
  - stand-still decisions during rage holds;
  - attack presses during and outside holds;
  - exposure to the saw departure lane and lunge zone during holds (must not rise).
  - Megaera and Tisiphone fights: 0 changed decisions (use `tests/offline_tisiphone_replay.py` and an equivalent check for Megaera).
- Tests built from recorded frames that fail on main and pass after the fix (at least: hero standing on a spoke during a hold moves to a gap; hero already in a gap is not pushed onto a spoke).
- Clean: `HADES_TEST_RUNTIME=<repo>/runtime /opt/miniconda3/bin/conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`, `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, `git diff --check`.

## Report

The policy projects the rage spokes from Alecto's visible build position and facing, and keeps that geometry through the existing hold. Outside the 235-unit escape, it vetoes a walk into a spoke and uses the wall-, trap- and fuse-checked walk that gains the most clearance when the hero is exposed. Wind-up reflexes, close escape and overlapping ranged zones take priority. Failed gap walks are scoped to the gap-walking cue so they do not rule out a subsequent saw or lunge dodge. The change uses the visible observation and input history.

- **Geometry.** Local `EnemyWeapons.sjson` specifies 10 projectiles with 36-degree increments and zero spread for `HarpyBuildRageBlast`. `HarpyBeamAlecto` inherits `HarpyBeam`'s projectile geometry, with a lateral half-width of 14, speed of 800 and range of 2,000. `WeaponData.lua` specifies 5 volleys with a 0.75 s cooldown. The replay used the existing 3.4 s hold for decisions. Re-running `b02_spokegap.py` with anticlockwise world bearings, measured as `atan2(-dy, dx)`, gave 75 hit volleys among 102 arrivals within 45 units and 5 among 108 farther away. This supports the facing anchor, the mid-gap bearings at facing + 18 + 36k degrees, and the 45-unit clearance including the hero. `b02_ragefacing.py` showed that the facing is fixed during the visible build and can change once Alecto resumes other attacks.
- **Standing still.** The comparison replay instrumented main's second `_evade_ranged` call. Outside 235 units during the hold, it vetoed 887 movement preferences and 76 cast preferences to idle on decisions that ended idle. For example, at live074 fight 0 frame 10738, main stands 30.7 units off the spoke and the fix walks down-left to a projected lateral clearance of 81.1. At frame 11144, main's leftward approach reduces clearance from 58.8 to 43.7, and the fix holds position.

Open-loop replay of live071 to live074 against main `9b28a37` changed 275 of 7,070 decisions, including 267 of 1,362 hold decisions. Travel is projected from recorded positions using nominal strides, without wall collision, attack locks or dash invulnerability. The hold hazard counts use each decision's recorded pose and include the retained departure or release zone.

| Measure | Main | Fix |
| --- | ---: | ---: |
| Projected volley arrivals within 45 units of a spoke, out of 210 | 92 | 76 |
| Stand-still decisions during holds, including stationary presses | 983 | 832 |
| Stand-still decisions on a spoke outside 235 during holds | 413 | 241 |
| Steps outside 235 that improve clearance from a spoke | 53 | 255 |
| Steps outside 235 that reach a gap from a spoke | 27 | 186 |
| Steps outside 235 that end on a spoke from a gap | 34 | 17 |
| Attack presses during holds | 7 | 6 |
| Attack presses outside holds | 441 | 441 |
| Saw departure exposure, intersecting steps / endpoints | 7 / 6 | 7 / 6 |
| Lunge exposure, intersecting steps / endpoints | 32 / 21 | 32 / 21 |
| Whip arc exposure, intersecting steps / endpoints | 29 / 17 | 29 / 17 |
| Drawn lightning exposure, intersecting steps / endpoints | 10 / 8 | 10 / 7 |

The existing Fury replay reported 0 changed decisions across 9,245 Megaera and 11,953 Tisiphone decisions. The two recorded-frame regression tests fail with main's heuristic and pass with the fix. The missing-facing test checks the spacing fallback.

Reproduce from the worktree after setting `REPO` to the main checkout and copying the extracts to `runtime/097/live074`. The Alecto replay writes each hold decision's heading, button, aim, projected endpoint and gap status to the ignored trace.

```sh
git show 9b28a37:agent/policy/heuristic.py > runtime/097/heuristic_main.py
python -B runtime/097/alecto/b02_spokegap.py runtime/097/live074/b02_{live071b*,live072*,live073*,074*}.jsonl
python -B tests/offline_alecto_rage_replay.py runtime/097/heuristic_main.py "$REPO" runtime/097/live074 runtime/097/directions.jsonl
python -B tests/offline_tisiphone_replay.py runtime/097/heuristic_main.py "$REPO"
```

Verification with `HADES_TEST_RUNTIME="$REPO/runtime"`: `python -B -m pytest -q -p no:cacheprovider tests` passed 1,567 tests with 16 skipped in the `hades` environment. `python -m pyflakes scripts agent`, pyflakes on both changed test files and `git diff --check` all passed.

The replay measures modelled exposure. Point-blank build starts and homing saws after the departure guard remain open, and volleys after an interrupted build may use a different origin or facing. Live damage and fight outcomes remain unverified.

### Round 2

The spoke guard now rebuilds the lanes at each decision during the hold from Alecto's visible position and facing. `EnemyAI.lua` fires each tick from the enemy unit within the loop, so the origin and facing at the build cue can go stale before later volleys. A missing facing sample retains the last complete anchor, and hold expiry clears it. The preferred-action pass reuses the first ranged pass's stall evidence. A failed gap walk therefore cannot be recorded against a fresh lunge or saw cue by the second pass. When movement is refused from a safe gap, the policy keeps a stationary attack. If it has no approved walk and terrain is unknown, it can retry previously failed headings through the same guards.

The upgraded replay reads three policies and traces each open-loop hold decision against its own spoke zone. Main has no spoke zone, so its trace uses the current visibly anchored spokes as a reference. The volley score uses the recorded fire-time anchor for all three policies. Open-loop decisions use the recorded hero positions throughout. Closed-loop rollouts start independently at the decision nearest each volley fire, restore the policy's prior state from a replay with stall inference disabled, and feed each projected hero position into the next decision while keeping the boss and hazards recorded. Closed-loop action counts cover only those short flight windows and may count a decision in more than one window.

The round-one commands above correspond to the script at `758d4af`. For the three-way replay, use the current script with the same extracts, environment and `REPO`:

```sh
git show 9b28a37:agent/policy/heuristic.py > runtime/097/heuristic_main.py
git show 758d4af:agent/policy/heuristic.py > runtime/097/heuristic_round1.py
python -B tests/offline_alecto_rage_replay.py runtime/097/heuristic_main.py runtime/097/heuristic_round1.py "$REPO" runtime/097/live074 runtime/097/round2_directions_final.jsonl
python -B tests/offline_tisiphone_replay.py runtime/097/heuristic_main.py "$REPO"
```

| Replay and measure | Main | Round 1 | Round 2 |
| --- | ---: | ---: | ---: |
| Open-loop projected arrivals within 45 units, out of 210 | 92 | 76 | 64 |
| Open-loop stand-still decisions in holds | 983 | 832 | 767 |
| Open-loop attack presses in / outside holds | 7 / 441 | 6 / 441 | 4 / 442 |
| Open-loop saw departure exposure, steps / endpoints | 7 / 6 | 7 / 6 | 7 / 6 |
| Open-loop lunge exposure, steps / endpoints | 32 / 21 | 32 / 21 | 32 / 21 |
| Open-loop whip arc exposure, steps / endpoints | 29 / 17 | 29 / 17 | 29 / 17 |
| Open-loop lightning exposure, steps / endpoints | 10 / 8 | 10 / 7 | 10 / 7 |
| Closed-loop projected arrivals within 45 units, out of 210 | 91 | 44 | 23 |
| Closed-loop stand-still decisions in holds | 520 | 511 | 493 |
| Closed-loop attack presses in / outside holds | 6 / 2 | 6 / 2 | 5 / 2 |
| Closed-loop saw departure exposure, steps / endpoints | 2 / 1 | 2 / 1 | 2 / 1 |
| Closed-loop lunge exposure, steps / endpoints | 20 / 14 | 19 / 12 | 20 / 14 |
| Closed-loop whip arc exposure, steps / endpoints | 21 / 13 | 21 / 13 | 21 / 13 |
| Closed-loop lightning exposure, steps / endpoints | 7 / 5 | 5 / 3 | 7 / 5 |

| Action pairs compared | Open loop, total / in holds | Closed loop, total / in holds |
| --- | ---: | ---: |
| Main vs round 1 | 275 / 267 | 175 / 174 |
| Main vs round 2 | 355 / 345 | 197 / 195 |
| Round 1 vs round 2 | 215 / 203 | 112 / 109 |

The open loop covers 7,070 decisions with 1,362 in holds. The closed loop covers 859 decisions with 822 in holds. The independent replay reproduces the review's direction of change, with 64 open-loop exposures and 23 closed-loop exposures for round 2 compared with the review's 63 and 22. Closed-loop lunge and lightning exposures return to main's levels after falling in round 1. Both replay modes use nominal movement without wall collisions, attack locks or invulnerability. Live performance remains unverified.

The existing Fury control replay found 0 changed decisions across 9,245 Megaera and 11,953 Tisiphone decisions. All five new regression tests failed on round 1 and passed on round 2. The full suite with the main checkout's runtime passed 1,572 tests with 16 skipped. Pyflakes passed for `scripts agent` and both changed test files, and `git diff --check` passed.

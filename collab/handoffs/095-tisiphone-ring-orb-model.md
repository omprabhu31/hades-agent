# 095: Fix the Tisiphone ring orb model
Status: DONE (merged 2026-12-12; needs a live check)
Owner: Codex

## Goal
The policy's model of Tisiphone's ring (HarpySlowBeam360) must predict where the orbs are well enough that the hero is not hit while standing still in a spot the model calls safe. Success means fewer modelled-safe ring hits on recorded fights, with no extra whip or side-beam contacts and no new idling.

## Context
- **Source:** live session 073, Tisiphone episode 102. It was lost with her 19 HP from death, and idle ring hits cost 56 raw. Analysis: `runtime/analysis/live073/b03_check.md` in the main checkout (git-ignored, read only), section 2 "Ring hits on an idle hero" and follow-up P1. Scripts and outputs sit beside it.
- **Key findings:**
  - Of 32 live073 ring hits, 24 came with the hero idle at the last decision. On 29 of 32 the nearest modelled orb was more than 40 units away.
  - The typical hit: idle 490 to 550 units from her, 12 to 32 degrees anticlockwise of her ring facing, 1.2 to 1.3 s after the first orb.
  - `b03_ringsense.py` (`ringsense.txt`) refits against 56 ring hits from live073, live072 and live071 episode 57, with the first-orb time free by up to 0.1 s. Anticlockwise spokes (+10 degrees, the sign of `ProjectileAngleOffset = 10` in `EnemyWeapons.sjson`) put the nearest orb within 60 units on 47 hits, against 22 for the policy's clockwise spokes (medians 36 and 82 units).
  - Some rings fit only clockwise (episode 102, 81.99 to 83.99 s). The fit does not depend on her facing (`ringsense_byring.txt`).
  - On a stationary hero (`ringidle.txt`), neither sense fits well. Anticlockwise explains 18 of 33 hits and predicts 42 contact events, 14 with a hit. Clockwise explains 9 and predicts 17, 6 with a hit.
  - So the sense, the first-orb direction, the timing or the per-tick start angle may all be off. Find out which with evidence before changing anything.
- **Code:** `agent/policy/heuristic.py`.
  - Constants: `_TISIPHONE_RING_*`, around lines 268 to 288. The comment says the fit was to eight live070b hits.
  - Ring start: `_tisiphone_threats`, around line 2004.
  - Lanes: `_tisiphone_ring_lanes`, around line 2211.
  - State: `self._tisiphone_ring`.
- **Game data:** `HarpySlowBeam360` in the game's `EnemyWeapons.sjson`, `WeaponData.lua` and `EnemyData.lua`. The scripts are under `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/`. Read them; quote only short excerpts in committed files.
- **Recorded data, in the main checkout's `runtime/`:**
  - Bridge logs: `runtime/logs/live073.jsonl`, `live072.jsonl`, `live071b.jsonl` and the 070b/070c logs. These are 0.5 to 1.1 GB, so stream them.
  - Per-fight extracts: `runtime/analysis/live073/b03_073_fight*.jsonl` and `runtime/analysis/live072/b03_07*_fight*.jsonl`.
  - Hidden `info` holds the hit ledger (`heroDamage`) and possibly the shot positions (`info.shots`). These are fine for fitting offline; check whether they include the orb positions.
- **Replay:** `tests/offline_tisiphone_replay.py` covers live070b, live070c and live071b. Add the live072 and live073 fights if you can. `runtime/analysis/live073/b03_replay.py` and `b03_ringgeom.py` rebuild the orbs from replayed state.
- **Related P2, out of scope unless your fix needs it:** the policy barely attacks while a ring is tracked (0.011 against 0.045 presses per decision in episode 102). If the corrected model ends rings sooner for the hero, say so with numbers.

## Scope
- **May edit:** `agent/policy/heuristic.py`, tests under `tests/`, `tests/offline_tisiphone_replay.py`, and this handoff's Report section. Fitting scripts go under the main checkout's `runtime/analysis/live073/` (git-ignored) or your worktree's `runtime/`.
- **Must not touch:** `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, other handoffs, `mod/`, `docs/blog-draft.md` and `docs/meg-fights.png`.
- Keep the change narrow: the ring model, and its timing or margin if the evidence says so. If no single model fits the data, a conservative union of both senses near her facing is acceptable, but show what it costs in idling or attack uptime.

## Hard rules
- **Visible information only.** The policy uses `obs` (what is on screen) and its own input history. Hidden values (`info`) may be used only for fitting, logging and offline evaluation, never as policy input. If the orbs themselves are in `obs` as visible projectiles, say so; using what is drawn is allowed.
- Do not launch the game, touch saves or install the mod.
- The repo is public: no absolute home paths, secrets or personal details in committed files. British English, and no em-dashes in docs and comments.
- Commit only on your worktree branch `fix/095-tisiphone-ring-model`. Stage specific paths.
- Every number in the report must trace to a command you ran.

## Acceptance criteria
- Show the fit over every recorded ring hit, from 070b to 073:
  - nearest-orb distance for the current model against the new one;
  - how many hits the model calls safe (more than the margin away);
  - how many contact events it predicts with no hit.
- Add tests that pin the new geometry, at least one built from a recorded live073 hit the current model calls safe. They must fail on main and pass after the fix.
- Run the replay on the Tisiphone fights (070b, 070c, 071b, plus 072 and 073 if added). Report:
  - decisions changed;
  - modelled contacts with the recorded ring orbs, before and after;
  - whip and side-beam modelled contacts, before and after;
  - idle decisions and attack presses during rings, before and after.
- Megaera and Alecto fights: 0 changed decisions.
- These must be clean: `HADES_TEST_RUNTIME=<repo>/runtime /opt/miniconda3/bin/conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`, `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, and `git diff --check`.

## Report
Implementation commit `6df0335` on `fix/095-tisiphone-ring-model`. The policy builds anticlockwise spokes and also covers the clockwise timing within 60 degrees either side of Tisiphone's facing. The replay covers live072 and live073 alongside the earlier sessions and prints the distance for every recorded ring hit. The tests exercise both timings using visible samples from live073 episode 102 and check the single timing outside that sector.

### Why this geometry

`EnemyWeapons.sjson` and `WeaponData.lua` give the positive 10-degree offset, 0.025 s spoke interval and 0.9 s between ticks. `EnemyAI.lua` passes the target to the firing call. I checked the shooter's pose and also tested target-relative axes because the call leaves that possibility open. The shot ledger records the shooter at each tick. The recorded facing was the same as on the last charge sample or the preceding tick throughout the 183 launch comparisons. The 61 first ticks were within -0.01 to +0.03 s of the charge-based prediction on the 0.05 s frame approximation. Consecutive shot ages in the same observation gave intervals of 0.90 to 0.91 s over 122 tick pairs. These are firing-time and shooter-pose measurements. The logs have no individual orb angles or positions. `obs` exposes the boss's pose and firing cue, and the policy uses the visible charge, position and facing with its existing clock. The hit and shot ledgers were used offline.

In the variant replay the anticlockwise-only model missed 40 of 66 hits at the 40-unit margin, versus 51 on the old clockwise model. It also added 13 idle decisions. Retaining the clockwise timing out to 30 degrees left 35 misses, against 32 at 60 degrees. Expanding to 90 degrees still missed 32 and increased unpaired contact events from 70 to 77. A free fit with a shifted first spoke and a longer spoke interval missed 29, but produced 141 unpaired contact events and 215 projected ring contacts, compared with 70 and 188 for the chosen model. The recorded timings support keeping the existing clock and spoke interval.

### Fit on the recorded path

The replay measures instantaneous orb-centre distance at the ledger hit frame. A safe call here means a distance greater than the existing 40-unit margin. Stationary means the recorded hero moved at most 3 units since the previous bridge row. Predicted contact frames up to 3 rows apart count as one event. An event is unpaired when no ring hit falls within its span plus 2 rows on either side.

| Log | Ring hits | Median nearest orb, before to after | Safe calls at hits | Unpaired events |
| --- | ---: | ---: | ---: | ---: |
| live070b | 10 | 43.9 to 36.3 | 5 to 4 | 2 to 4 |
| live070c | 0 | N/A | 0 to 0 | 0 to 0 |
| live071b | 13 | 140.5 to 40.2 | 12 to 7 | 12 to 23 |
| live072 | 11 | 45.5 to 38.1 | 6 to 5 | 5 to 6 |
| live073 | 32 | 134.2 to 41.1 | 28 to 16 | 23 to 37 |
| All | 66 | 102.3 to 38.4 | 51 to 32 | 42 to 70 |

The total number of predicted events went from 64 to 111. On 36 stationary hits, safe calls went from 25 to 15. At the episode 102 fixture hit on frame 114567, nearest-orb distance went from 184.8 to 17.2 units.

### Replay of policy decisions

The projected contact counts use the same hazards for both policies. Recorded launch poses and ages anchor the ring reconstruction, with both timings near the facing. Side beams use their recorded launch origins. Whip contacts use the recorded swing and burst with the weapon-data geometry. Each pulse starts at the recorded hero position, projecting the action for 0.1 s. The projections omit dash invulnerability, wall collisions and later movement.

| Log | Changed decisions | Ring contacts | Whip contacts | Side-beam contacts | Idle with ring tracked | Attack or special with ring tracked |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| live070b | 16 / 616 | 25 to 25 | 14 to 14 | 12 to 12 | 51 to 50 | 6 to 6 |
| live070c | 0 / 226 | 0 to 0 | 12 to 12 | 2 to 2 | 0 to 0 | 0 to 0 |
| live071b | 108 / 3,686 | 57 to 45 | 85 to 85 | 9 to 9 | 357 to 350 | 9 to 9 |
| live072 | 44 / 1,472 | 35 to 29 | 5 to 5 | 4 to 4 | 142 to 140 | 5 to 5 |
| live073 | 295 / 5,953 | 127 to 89 | 50 to 50 | 10 to 10 | 1,009 to 992 | 30 to 30 |
| All | 463 / 11,953 | 244 to 188 | 166 to 166 | 37 to 37 | 1,559 to 1,532 | 50 to 50 |

Both policies tracked rings for 3,988 decisions. Across whole fights, idle decisions went from 2,989 to 2,962, with no net increase in any fight. Individually, 75 decisions became idle and 102 became active. The longest idle sequence grew by one decision in live072 and in the first live073 fight. In episode 102 the number of idle sequences lasting at least 10 decisions fell from 24 to 19 and the longest stayed at 49. Megaera changed 0 of 9,245 decisions and Alecto changed 0 of 5,426.

### Verification and limits

- Full offline test suite with `HADES_TEST_RUNTIME` pointing at the main checkout's runtime, using `python -B -m pytest -q -p no:cacheprovider tests` in the hades environment. **1,561 passed, 16 skipped.**
- `python -m pyflakes scripts agent` in the hades environment and `git diff --check` passed.
- Substituting the baseline policy from `d806209` made the episode 102 false-safe test and the outside-sector test fail. Removing the clockwise lanes from the new policy made the alternate-timing test fail.
- Replay command: `python -B tests/offline_tisiphone_replay.py BASELINE_HEURISTIC.py MAIN_CHECKOUT` in the hades environment, with the heuristic extracted from `d806209`. The local output is `runtime/095/replay.txt`. The working scripts `runtime/095/tick_evidence.py`, `runtime/095/variants.py` and `runtime/095/idle_runs.py` produced the timing, variant and idle sequence checks.
- The extra unpaired contact events and remaining safe calls need live validation. The trajectory comparison depends on inferred orb paths and reuses the fights that informed the geometry. This work was offline. The game, saves and mod were untouched.

# 262: the way over the lava when the route search has given up
Status: IN PROGRESS
Owner: Codex (implementation), Claude (lead)
## Goal
In Asphodel he always finds the way to an enemy on another island when the room's map has one, also after minutes of dodging.
## Finding (lead)
live116, third run, B_Combat05 at depth 22: entered on 32 HP, at 100 again after 25 s, then lost it all to elite Wave-Makers in 185 s. For most of the last 100 s the only one left stood 800 to 1,400 units west of him on the next island (for the last 44 s with a third of its health left); he paced to and fro on his own (x 4680 to 5040, y 7400 to 7960) and died.
- Open-loop replay (`PYTHONPATH=. python runtime/analysis/203/rep2.py live116 B_Combat05 22`): the approach's 170 ordinary slices were spent after 100 s. After that `no_route` holds in most decisions, wider searches come and go (126 to 169 slices spent), and nearly every decision is a reflex.
- The way was simple and it found it once: walk to (4647, 7837), dash left, land at (4347, 7837). The enemy moved and a dodge came, and it was dropped again.
- live107, live108 and live113 (307 s, 61 hits) had long stands in the same kind of rooms (handoffs 203, 206, 207, 239).
## Idea (a better one is welcome, with evidence)
Which islands a dash joins, and from where, does not change during a visit: it depends on the map only. `agent/policy/pits.py` (261) already plans such a crossing without any state or budget: banks, takeoffs from which every likely landing (280 to 350 units) is safe, and a search over his real 54-unit steps to one of them, decided anew each decision, so that a dodge costs nothing. Do the same for lava islands (`RoomGrid.dry_ground` gives them), over more than one crossing where needed, as a fallback when the ordinary approach has no route and nothing has been hurt for some seconds. Casts and enemies in reach on his own island come first.
## Hard limits
- Never plan a landing or a walk in lava or in a hazard on screen (splashes, waves he can see); keep the clearances of `agent/env/navigation.py` for lava. A dash into lava is worse than a few seconds of waiting.
- Only what is on the screen: an enemy out of the picture counts at its last seen place, as the policy's rows already do.
- Ordinary play where the approach has a route must not change.
- The time for a decision stays under 20 ms at the 95th percentile (cache per map).
## Scope
`agent/policy/pits.py` or a new module beside it, `agent/policy/heuristic.py`, new tests, this file. Not: `agent/env/navigation.py` search budgets, the mod, scripts, other records.
## Acceptance
1. From recorded poses of him and the enemy (live116 B_Combat05 depth 22, 100 s to the end) the closed-loop model reaches the enemy's island in nearly all runs; compare with the base in `runtime/analysis/203/sim.py` (read its options in handoff 207: `MOVE=1 LAG=.15 CROSS=1 SPENT=1`), also on live107 B_Combat07, live108 B_Combat05 and B_Combat07. No dash or step into lava in any run. The landings of the model must vary between 278 and 353 units.
2. All of Asphodel's room maps: every pair of islands that a dash joins is found; list the pairs of large islands without a way.
3. Tests for each rule; the suite passes (`bash runtime/analysis/219/part.sh K 3` for K = 0, 1, 2 one after another) and pyflakes is clean.
4. Decisions changed on two recorded sessions, counted and looked at: only in stands without progress.
## Live check
Proposed by the author: a limit to pass and one to revert.
## Report

### Change

- `agent/policy/lava_ways.py` caches directed dash links between the map's dry banks. It looks for broad crossings first, then samples between raster rows using the planner's fine spacing. A walk is planned from the hero's current pose, with the ordinary and short pulse guards. Every dispatch checks the current pose, the full certified landing span and the visible hazards again.
- `agent/policy/heuristic.py` tries the fallback after the ordinary approach reports failure and combat has stalled. Safe casts and enemies in melee range on the current bank take priority. It retains eligibility through a search refund until it observes progress. In the model, the wide guard kept the hero short of a takeoff. The fallback now uses the existing narrower guard once it has observed three short taps in the intended direction, and restores the ordinary guard for the next decision.
- `tests/test_lava_ways.py` covers mirrored multi-bank movement, both endpoints of the requested landing range, changed hazards, wet starts, the ordinary route and combat priorities, and the evidence required for narrow taps.

### Closed-loop comparison

Adapted the handoff 207 model with `MOVE=1 LAG=.15 CROSS=1 SPENT=1`. The comparison started from logged poses and seeded exhausted ordinary and wider search budgets after the first decision in each run. Both versions used the same seeds and sampled dash distances uniformly from the requested 278 to 353 units. Success means the hero reached the enemy's current dry bank within the 120 s model window. The live116 poses came from the requested final stretch. One seed from that visit was excluded by the model's dry, different-bank start condition.

| Recorded visit | Base reached | Fallback reached | Median seconds among successful runs, base → fallback |
|---|---:|---:|---:|
| live116 B_Combat05, depth 22 | 7/7 | 7/7 | 11.2 → 5.7 |
| live107 B_Combat07, depth 17 | 8/8 | 8/8 | 98.0 → 12.6 |
| live108 B_Combat05, depth 17 | 0/8 | 8/8 | No finish → 37.4 |
| live108 B_Combat07, depth 18 | 6/8 | 8/8 | 90.4 → 6.9 |

In the candidate runs the hero moved off his starting bank in 29 of the 31 successes. In the other two, both from live116, the moving target came onto the hero's bank. The model executed 37 fallback dashes whose actual displacements ranged from 278.03 to 349.70 units. Both versions logged zero attempted wet walks and zero wet dash landings. The highest per-visit candidate decision p95 was 18.23 ms in the model. The highest per-visit fallback p95 was 9.58 ms. The model replayed logged target and hazard motion and simulated the wave hits. Live crossing and wave avoidance remain to be checked.

### Map audit

Scanned all 25 Asphodel maps. The 24 with mapped lava yielded 96 directed links between non-exterior dry banks. Repeating the scan at half the fine-spacing step found the same 96 pairs on the same maps. Treating a bank as large when it has at least 100 dry cells, the only large pair without a way in either direction was in B_Story01: the 176-cell bank beginning at raster cell (325, 377) and the 2,161-cell bank beginning at (293, 386). Across maps, the highest scan-slice p95 was 4.13 ms and the slowest individual slice was 119.93 ms. The graph audit measures sampled geometry at both resolutions.

### Fixed-pose replay

Replayed recorded combat decision frames in live116 and live108 using their visible observations and recorded applied inputs. All 394 changes across the 3,024 frames were direct fallback choices after a stalled route. The revisit after restoring ordinary failed-target bookkeeping found no follow-on decisions changed outside the fallback.

| Recorded visit | Frames | Changed | Whole-decision p95, base → fallback | Fallback call p95 |
|---|---:|---:|---:|---:|
| live116 B_Combat05, depth 22 | 1,052 | 89 | 64.53 → 61.26 ms | 9.54 ms |
| live108 B_Combat05, depth 17 | 801 | 189 | 10.35 → 13.41 ms | 5.44 ms |
| live108 B_Combat07, depth 18 | 1,171 | 116 | 81.14 → 75.15 ms | 9.43 ms |

The whole-decision p95 ceiling remains unmet on two visits. In those candidate replays, the ordinary approach alone took at least 20 ms in 77 of 81 and 111 of 115 decisions that exceeded the ceiling. Ordinary search budgets are outside the brief's scope. These fixed poses verify decisions, while the closed-loop model tests motion.

### Proposed live gate

Pass when a stalled cross-island pursuit resumes via a dry crossing after visible hazards clear, and decision p95 stays below the brief's 20 ms ceiling. Revert on a fallback walk or dash landing in lava or a visible hazard, or on a measured decision p95 at or above that ceiling.

### Verification commands

- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q -p no:cacheprovider tests/test_lava_ways.py` passed all 11 tests. An early run exposed a fixture assigning a read-only property. The corrected fixture uses the policy's normal readiness state.
- `bash -o pipefail runtime/analysis/219/part.sh K 3` passed for every part, run individually. Part 0 had 1,255 passes. Part 1 had 1,822 passes, 10 skips and one expected failure. Part 2 had 1,845 passes. `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` and `git diff --cached --check` were clean.
- The paired model, confirmed candidate model, two map audits and fixed-pose replay are in `runtime/analysis/262/`. The output prefixes are `final-` and `confirmed-` for the model, `audit-final.log` and `audit-dense.log` for the two scan resolutions, and `replay-confirmed.log` for the fixed-pose results.

# 200: Rows for the Dracons' darts, and the Hydra dart's dodge for them
Status: IN PROGRESS (in review)
Owner: Claude (lead)
## Goal
Fewer hits by Asphodel's Dracons (`RangedBurrower` and its elite): 516 HP in live101 to live106, about an eighth of all HP lost in Asphodel. 121 of 167 darts whose end was logged hit him (72%). The policy had no sign of them.
## Context
- The dart follows the hero: 550 units/s, 90 degrees/s, 2.9 s, as the Hydra's (`EnemyProjectiles.sjson`). A plain Dracon fires one each 3.4 s, an elite three, 0.3 s apart. Both use one projectile and one magenta sprite, so nothing on screen or in a row tells them apart.
- The user allows calculated positions for a weapon that passes the live check, clip check included, behind the six gates of 163 section 3.
## The check
- **Logs** (`runtime/analysis/200/fit2.py`; live096, 097, 098, 101, 102, 104, 105): 103 plain and 64 elite darts, median error 6 and 7 units (limit 40), p90 14 and 12 (limit 80). The turn rate shows on flights over 2 s: elites, median 7 at the documented rate, 129 at half and 17 at one and a half times it; plain 66, 508 and 350 (only 10 darts, the worst fit of all). `shot_probe_report.py` had p90 317 for the elites, because live104 has two attempts whose game clocks overlap and it joined the hero's paths of both. `fit2.py` splits the log where the clock goes back; the report itself is not changed.
- **Clips** (`runtime/analysis/200/clip.py`; live098, live104): the crops centred on the calculated point show the magenta tip there, plain and elite. By eye on three sheets (of eight fights), not counted.
- **Contact** (`contact.py`): 121 hits at 23 to 61 units from him; the dodge reckons with 45 + 18.
## Changes
- `agent/env/shot_view.py`: `BURROWERS`, kind `bone_dart`, in the allow-list. All gates unchanged.
- `agent/policy/heuristic.py`: `_see_hydra_darts` takes the kind too. From there the dash across and the sidestep of 196 apply, with all their guards (walls, gaps, lava).
- `scripts/shot_rows_replay.py --burrowers`.
- `tests/test_bone_dart_rows.py`; `tests/test_shot_view.py` had this weapon in its list of unchecked ones.
## Replay
90 of 120 hits have a row 0.3 s or more before; no row after a dart's death.
## Model (`runtime/analysis/200/sim.py`)
Two Dracons that move after each attack, open floor, no other attacks, 40 seeds. A plain model of play, not evidence about it.

| | Hits before | Hits after | Of launches | Seconds |
| --- | ---: | ---: | ---: | ---: |
| plain, 0.1 s decisions | 8.4 | 5.7 | 97 to 60% | 18.2 to 19.8 |
| plain, 0.25 s | 20.8 | 13.6 | 94 to 58% | 42.9 to 45.6 |
| elite, 0.1 s | 20.8 | 14.8 | 97 to 58% | 18.0 to 20.3 |
| elite, 0.25 s | 50.1 | 34.5 | 95 to 52% | 40.6 to 50.3 |
## Live check
After 40 darts: pass at 50% or less hit (72% before), revert at 70% or more, or at more lava entries a minute in rooms with Dracons.

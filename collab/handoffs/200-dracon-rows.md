# 200: Rows for the Dracons' darts, and the Hydra dart's dodge for them
Status: DONE (merged 2026-12-25; not yet live)
Owner: Claude (lead)
## Goal
Fewer hits by Asphodel's Dracons (`RangedBurrower` and its elite): 516 HP in live101 to live106, about an eighth of all HP lost in Asphodel. 155 of 216 darts whose end was logged hit him (72%). The policy had no sign of them.
## Context
- The dart follows the hero: 550 units/s, 90 degrees/s, 2.9 s, as the Hydra's (`EnemyProjectiles.sjson`). A plain Dracon fires one each 3.4 s, an elite three, 0.3 s apart. Both use one projectile and one magenta sprite, so nothing on screen or in a row tells them apart.
- The user allows calculated positions for a weapon that passes the live check, clip check included, behind the six gates of 163 section 3.
## The check
- **Logs** (`runtime/analysis/200/fit2.py`; live096 to live102, live104, live105): gate 5 asks for 50 deaths, 20 of them not on the hero, median at most 40 and p90 at most 80. Plain: 117 and 32, median 6, p90 17. Elite: 99 and 29, median 7, p90 15. The turn rate shows on flights over 2 s: elites, median 8 at the documented rate, 129 at half and 17 at one and a half times it; plain 29, 385 and 313. The tail is there too: p90 101 (elite) and 249 (plain) over 2 s, cause unknown, hence the 2 s limit below. `shot_probe_report.py` had p90 317 for the elites, because live104 has two attempts whose game clocks overlap and it joined the hero's paths of both. `fit2.py` splits the log where the clock goes back; the report itself is not changed.
- **Clips** (`runtime/analysis/200/clip.py`; live098, live104), counted crop by crop by Antigravity, the magenta tip within 16 px (40 units) of the calculated point: plain 26 of 32, 22 of 32, 12 of 12 and 29 of 31; elite 24 of 32 and 19 of 27. Most others are hidden by a skull, a flash or smoke, or belong to deflected darts; a few are 20 to 50 px off. Two more sheets show none, because the clip's clock was matched wrongly; with the clock of the session's other clips, 81% of 354 crops (elite) and 26 of 27 (plain) have it.
- **Contact** (`contact.py`): 155 hits, nearly all at 23 to 61 units from him; the dodge reckons with 45 + 18.
## Changes
- `agent/env/shot_view.py`: `BURROWERS`, kind `bone_dart`, in the allow-list. All gates unchanged. The row ends 2 s into the flight (`trusted`): the longer ones were up to 537 units off.
- `agent/policy/heuristic.py`: `_see_hydra_darts` takes the kind too. From there the dash across and the sidestep of 196 apply, with all their guards (walls, gaps, lava), and now none that enters a Wave-Maker's lane, a Brimstone beam, a plate, a mine or a lit bomb.
- `scripts/shot_rows_replay.py --burrowers`.
- `tests/test_bone_dart_rows.py`; `tests/test_shot_view.py` had this weapon in its list of unchecked ones.
## Replay
114 of 152 hits have a row 0.3 s or more before; no row after a dart's death.
## Model (`runtime/analysis/200/sim.py`)
Two Dracons that move after each attack, open floor, no other attacks, 40 seeds. A plain model of play, not evidence about it.

| | Hits before | Hits after | Of launches | Seconds |
| --- | ---: | ---: | ---: | ---: |
| plain, 0.1 s decisions | 8.4 | 6.4 | 97 to 68% | 18.2 to 19.4 |
| plain, 0.25 s | 20.8 | 14.8 | 94 to 63% | 42.9 to 45.6 |
| elite, 0.1 s | 20.8 | 16.8 | 97 to 69% | 18.0 to 19.9 |
| elite, 0.25 s | 50.1 | 37.7 | 95 to 59% | 40.6 to 48.0 |

With the 2 s limit. Without it the last column but one ended at 60, 58, 58 and 52%.
## Live check
After 40 darts: pass at 50% or less hit (72% before), revert at 70% or more, at more lava entries a minute in rooms with Dracons, or if fights with them get longer by a quarter.

## Reviews
**Codex (`e8b10b7`): merge after fixes.** Taken: no row after 2 s of flight (in live096 one was 536 units off at the end; the 90 warnings stay); no dart dodge into a Wave-Maker's lane, and in such a lane the escape from the wave decides; tests for the wall, inset, rounding, a sibling's death and a deflection. Its variant with a melee enemy beside him, aimed swings and no protection after an attack (12 seeds, 0.25 s): the dodge still lowers total damage, but melee hits rise from 0 to 1.1 (plain) and 0.1 to 2.0 (elite), and the elite fight takes 60 s instead of 48; so fight length joined the live check. Not taken: comparing the sidestep with the planned attack rather than with standing; the live check decides. Its colour count: 893 of 1,690 crops on the point against 145 beside it; two of the eight sheets (5 of 176 and 6 of 354) fail, and those are ones whose clip clock was unsure (best offset 0.80 and 0.76 against 0.62 and 0.73 for the next).

**Antigravity (`e8b10b7`): merge after fixes.** It found the wave lane too. Also taken: no dodge into a Brimstone beam, and no sidestep on to plates, mines or lit bombs; the elites had 19 darts not on the hero, one short of gate 5, so live099 and live100 were added (29 now); the clip counts above. Left: the two kinds of dart are not told apart when a row replaces a followed one (Dracons and the Hydra never meet); in the model the sidestep adds little at 0.1 s decisions; the live limit of 50% is stricter than the model's result.
The guards added after the reviews are tested, not reviewed again.

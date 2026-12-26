# 232: the sword Shades' second swing
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Goal
Fewer hits by sword Shades, the costliest enemy in Elysium in live110 to live112 (407 HP, 39 hits). In live112 their second swing alone took 220 HP in 22 hits.
## Context
- **Measured** (`runtime/analysis/232`: `geo.py`, `pose.py`; live101, 107, 110, 112): the wind-up `ShadeSword_PreAttack` is followed by the first swing 0.42 to 0.54 s after its start in 45 of 45, and that by a second 0.35 s later without a new aim. The Shade steps about 58 forward with each.
- 61 pairs, 17 second swings hit. In 14 of the 17 he had dashed on the wind-up, 0.6 to 0.87 s before the hit: the first swing missed, the pose was gone, and he went back in with the dash not quite recharged.
- Hits came where he stood up to 326 to the side of the Shade; 15 of 17 within 0.02 s of the launch.
- **Not covered** (`nopose.py`): about 60% of all hits by the second swing come after no drawn wind-up. A launch without one is a second swing's herald in only 49 of 253 cases, so there is nothing to go by.
## The change (`agent/policy/heuristic.py`)
- `_blade_zones`: from the first swing until 0.04 s after the second, a circle of 340 around the place the Shade will have stepped to is a threat like the others: he walks out or stays out, and dashes only if he can no longer walk out in time.
- With three or more sword Shades in view the rule rests: he would stay out for longer than it saves.
- The reflex for the wind-up itself is unchanged.
- Hard rule 5: pose, launch, place and facing only while in view; out of view the pair runs on at the last seen place, and whether the Shade still has a row is not asked.
## Checks
- **Model** (`232/sim.py`; open floor, not evidence; its baseline is hit far more often than the game's): one Shade: second swings that hit 0.95 to 0.00, HP a fight 35 to 2, 9 to 10 s; two: 0.92 to 0.01, HP 151 to 8, 22 to 35 s; three (the rule rests until one is dead): 392 to 321, 41 to 47 s.
- **Replay** (`232/rep.py`, live101 and live112): his own moves from the first swing on take him out of reach in 9 of 36 recorded hits, before in 1. The rest are mostly those with no wind-up, or in rooms with three of them.
- Tests: `tests/test_sword_shades.py`. Suite in three parts, with 233: 1,495 passed; 1,382 passed, 10 skipped, 1 xfailed; 1,209 passed; pyflakes clean.
## Review (Antigravity; Claude for Codex: both merge after fixes)
Taken and tested, not re-reviewed: Shades kept from the room before; a second swing taken for the first after a gap in view; a wind-up seen from its middle; one broken off left a zone for a moment; the step comes within 0.12 s of the swing, not gradually; the dash's window (0.02 to 0.17 s before the blow, up to 0.24 with slow decisions); no zones against three or more.
## Live check (`232/geo.py LIVE`)
Base: 17 of 61 pairs hit. Over 40 pairs: pass at 0.12 or less; revert at 0.28 or more, or if fights with sword Shades get longer by a quarter without fewer HP lost.

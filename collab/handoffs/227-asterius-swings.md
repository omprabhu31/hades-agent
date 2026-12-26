# 227: Asterius' axe swings
Status: IN PROGRESS (two rounds of review taken; third, with 229, to come)
Owner: Claude (lead)
## Goal
Fewer hits by Asterius' axe combos. The agent has reached the last fight of Elysium four times (live086, 101, 107, 112) and lost each time; it cannot beat the game without winning it. In live112 the fight took 530 HP in 84 s, with Asterius at 15% and Theseus at 99%.
## Context
- **Measured** (`runtime/analysis/227`: `bull.py`, `chain.py`, `reach.py`; four C_Boss01 fights, two of C_MiniBoss01, about 320 s): 71 of 101 swings hit, for 13 to 18 HP each.
- His three combos all start with the same pair of swings: the wind-up `MinotaurAttackSwings_PreAttack`, the first swing 0.81 s after it starts, the second 0.51 s later. The five-swing combo has a second pair after one leap, 0.36 and 0.76 s after its wind-up starts. All launches were within 0.03 s of these times. Hits came 0 to 0.2 s after the launch, half of them within 0.05 s.
- Exactly one leap since the last pair told the short wind-up from the long one 51 times of 51 (`kind.py`).
- From the game's files: an arc of 350 units over 210 degrees, the unit lunges with each swing (about 205 units measured), and the second swing does not turn to the hero (`SkipAngleTowardTarget`).
- **Faults of the old rule (140):** the swing was a lane 145 to each side, though the arc is far wider; the dash came from 0.45 s of the pose on, so its protection ended before the swing; nothing was known of the second swing; and none of it, the leap included, was used in C_MiniBoss01.
## The change (`agent/policy/heuristic.py`)
- `_bull_swings` follows each pair from its pose to 0.2 s after the second swing. The first swing seen corrects which pair it is.
- Near him (220) with the dash back in time he fights on until 0.4 s before the swing, starts nothing more that would hold him, and dashes 0.15 to -0.05 s before it. The zone is a strip ahead of Asterius as wide as his reach and as long as his lunges, so the dash that clears it goes through him. Further off, or without a dash, he walks out to 560 from the start of the pose.
- After the first swing the strip keeps its line.
- `_stadium_bull_lane` now holds only the leap. Both rules also serve C_MiniBoss01.
- Hard rule 5: only the drawn pose, the launch and the place he was last seen at; out of view nothing is updated (`lost_sight`), whether he still has a row or not.
## Checks
- **Model** (`sim.py`: open floor, Asterius alone, not evidence; 20 fights of up to 80 s): hits a fight 30 before (12 to 16 fights), 1.6 now, with as many swings of his own; first swings hit 0.81 to 0.04, second 0.98 to 0.04; in C_MiniBoss01 27.8 to 1.6, leaps there 1.00 to 0.03. With slow decisions (0.15 s, 0.08 s late) 31.1 to 2.6. A sweep before the rework was flat over `_BULL_CLOSE` 180 to 300, `_BULL_CLEAR` 500 to 620, the lunge 205 to 260 and the reach 390 to 430.
- **Replay** (`replay.py`, his recorded places and dashes): before the 37 recorded hits by a first swing he now dashes in time 21 times and mostly walks 15 (the recorded dash was not back); before, 2 dashes in time, 15 too early.
- Tests: `tests/test_asterius_swings.py`. 13 of the first 14 fail on the old code.
## Review 1 (Codex, Antigravity): both merge after fixes
Taken:
- Theseus' spin held him still beside it while a swing came: the dash for a swing now goes before the reflexes for single wind-ups, with the spin's circle among the threats (`_bull_dash`).
- Having walked out to 560 he spent the dash as well, because the zone changed to the strip: now the strip is only for the dash through him and for the second swing.
- A first launch that was missed: the launch seen is matched to all four times, and a wind-up drawn for longer than the short one rules the short pair out. The count of leaps follows the correction.
- He left a zone behind when he fell: `_fell`, as for the other enemies. A wind-up first seen half-way has no known start.
- Steps to and fro in the last 0.4 s; an attack in the mini-boss room while walking out; the dash's recharge by the game's clock; one wind-up counted twice when the clocks drift.
Not taken:
- Exporting `leaping` in C_MiniBoss01 too. A leap lands 0.26 to 0.27 s after its launch, and the lane without that field lasts 0.4 s after it and 0.5 s after the pose. It would need the mod installed anew.
- "A row the bridge omitted off screen gives the full age of a pose": the bridge sends every living enemy, so that does not happen.
- A dash more than 0.05 s after the launch: it would protect him only when most hits are over, and be missing for the second swing.
## Review 2 (Codex: not as it is; Antigravity: merge after fixes)
- Taken: a launch soon after a wind-up came into view half-way is his first swing now, and the second is expected 0.45 s after it (0.40 or 0.51); after more than 0.3 s out of view a leap may have been missed, so for 6 s a new wind-up is met by walking out until its age tells the pair; a lunge of 205 out of the picture is no longer a fall; tests for the launches.
- Not taken: holding the plan to dash through him when a walk across Theseus' spear takes the hero past 220 units. In the model limits of 260, 300 and 340 changed nothing (6.0 to 6.1 hits a fight, 6.0 at 220). `_bull_dash` may still answer with a walk when no dash is free: it leaves all the zones at once, the reflex for one wind-up does not.
## Live check (`227/bull.py LIVE`, then `reach.py`)
Base: 71 of 101 swings hit (first 36 of 51, second 35 of 50). Over 60 swings in C_Boss01 and C_MiniBoss01: pass at 0.25 or less, revert at 0.50, in between 60 more and then revert above 0.35. Look at each room by itself, at first and second swings, at leaps (0 hits in live112), and at his damage to Asterius (live112: 0.61 of the bar a minute).

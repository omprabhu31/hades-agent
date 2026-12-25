# 199: Rows for Elysium's ballista bolts
Status: DONE (merged 2026-12-25; not yet live)
Owner: Claude (lead)
## Goal
Fewer hits by the ballistas (`ArcherTrap`): 20 HP a hit, 13 hits in live096, live100 and live101, mostly from statues out of the picture.
## Context
- Every statue fires every 5.0 s along a fixed line, at 500 units a second. 141 follows a bolt only if its statue's wind-up was seen. Most hits came from statues 1,000 to 3,000 units away.
- The user allows calculated positions for a weapon that passes the live check, clip check included, behind the six gates of 163 section 3.
## The check
- **Logs** (`scripts/shot_probe_report.py`, Elysium rows of live096, live100, live101, live105): 219 launches, all 219 deaths joined, 213 scored; median error 13.8 units (limit 40), p90 43.1 (limit 80). The report first said "fail" because it joined deaths only up to 6 s after the launch, and these bolts fly for up to 7.75 s. The window is now the weapon's own flight time if that is longer. No limit was changed.
- **Clips** (`runtime/analysis/199/clip.py`, `mask.py`): crops centred on the calculated tip. By eye the arrowhead is there in 63 of 64 crops of two fights (live100, live101); in the last a shield covers it. By colour, in five fights with 81 to 1,140 samples: in 42 to 88% of samples at the point, 0 to 1% at points 60 px (150 units) away. The colour test misses pale arrows: in 41 crops that failed it a reviewer found the arrow in all. A sixth clip has only 9 samples; all fail the colour test, and the three on its sheet show the arrow.
## Changes
- `agent/env/shot_view.py`: `TRAPS`, kind `ballista` (it has its own picture), in the allow-list. All gates unchanged; dropped after 8 s.
- `agent/policy/heuristic.py`: `_shot_zone` takes the row as a lane: 500 units/s, 32 to each side, 192 long behind the tip. In the 13 hits he was at most 62 beside the line and 216 behind the tip; of the passes with no hit the nearest was 78 beside it, apart from one at 2 (probably a dash).
- `scripts/shot_rows_replay.py --traps`.
## Replay
- 11 of the 13 hits have a row 0.45 to 2.4 s before; no row after a death. The other two (C_Combat14) end at the first mapped wall (gate 4, which stays).
- Open loop, 10 of those 11: he steps or dashes aside, or stops short of the lane. In the last (55 beside the line, behind the tip) he was outside the lane until 0.15 s before and walked in; with rows he stands. It shows what he would press, not what he would lose.
## Live check
Hits per visit to a room with ballistas that fire: 13 in 7 visits in these logs, 1.9 a visit. After 10 such visits pass at 0.9 or less; revert if he loses more HP a minute there than before.
## Later
He could keep off a line he has seen a bolt fly along, as a player would.

## Reviews
**Claude (fresh session, `2780292`): merge.** Six minor findings, taken: tests for the speed and for a log that ends during a long flight; the clip counts, the last hit and the base rate above corrected; a comment. Left: the dash is allowed up to 14% early, since the arrival uses the Witch's 570 units/s (the safe side). Its simple closed loop (one harmless enemy, no walls, 24 set-ups of 20 s): 46 and 54 hits without rows with one and two lanes, 0 with them, about as much time near the enemy.

**Codex (`2780292`): merge after fixes. All six taken:** the rounded direction now widens the lane behind the tip too; arrival at the bolt's own speed; a bolt followed from its statue gives way to its row, so that the two cannot disagree; a walk to a spawn keeps the shot guard whenever a lane is near; no walk back through a shot on slow decisions; the longer join window only for flights that need it. The two guards apply to every drawn shot.
Its closed loop (real policy, one or two melee enemies, two statues, no walls), before the fixes: bolt hits 58 to 0 and 36 to 0 in 192 fights each, HP lost 46.0 to 40.2 and 43.4 to 40.3, fights 0.2 s longer. After them, 64 fights: 46.5 to 39.4 HP, no fight with more bolt hits, 4 with more HP lost.

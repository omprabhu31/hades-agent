# 225: walk off a Numbskull's line in Tartarus
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Goal
Fewer hits by the Numbskulls' lunges (`Swarmer`, `SwarmerElite`) in Tartarus: 592 HP in live107 to live111, the second most there after Alecto.
## Context
- Measured (`runtime/analysis/225/lane.py`, `geo.py`, `again.py`; live107 to live111): 1,179 wind-ups, 234 hits. It does not turn in the pose, fires 0.5 s after it starts, and 221 hits came 0.59 to 0.75 s after it started (p10 to p90). Of 504 lunges with him within 90 of the line 210 hit, of 570 further off 3. Two poses of one start at least 0.71 s apart (1% under 1.45 s).
- The old reflex stepped or dashed once at the first sight of the pose; he then walked back on to the line.
## The change (`agent/policy/heuristic.py`)
- The Louts' lanes (handoff 201) now take their measures from a table, `_LUNGES`, with a second entry for the Numbskulls: 45 to each side, 40 behind to 580 ahead, from the pose to 0.33 s after it fires. He walks off the line, does not walk back on, and dashes only if a walk is too late.
- He starts a swing on a Numbskull's line only while enough time is left to walk off it afterwards (`_SWING_ROOTS` 0.25 s). Louts as before.
- Tartarus only. In Asphodel a lunge costs 3 HP, the lava more, and a hero after a spawner takes them on purpose (`_SKULL_LUNGE`); nothing changes there.
- **Hard rule 5, also for the Louts (found in the reviews of 224):** a lane whose unit left the picture was dropped as soon as its row went, so he "knew" that it had died out of sight. A lane now stands until its time is over, unless the unit vanished well inside the picture (`_fell`, handoff 220; from its lunge on, only if further inside than it can lunge).
- Beside a Brimstone beam (`_brimstone_step_clear`) a step that starts inside another threat may leave it. Before, he stood in the beam if he stood on a lunge's line as well (also with the Louts, noted in 201).
## Reviews (Codex and Antigravity, of `e90f5bca`; both: merge after fixes)
- Fixed: a second pose within 0.9 s of the first kept the old line (now 0.6 s; the shortest gap is 0.71 s); one that lunged out of the picture lost its lane; standing in a Brimstone beam because of a lane; a swing on the line of one first seen in its pose; rows without an id shared a lane (they keep the old reflex; the bridge always sends ids).
- Not changed: a unit whose row vanishes out of view and comes back would get another age for its pose. A living unit's row never vanishes (the bridge exports all of them). An id used again within 0.6 s keeps the old lane for that long.
## Checks
- Model (`runtime/analysis/225/sim.py`: the real policy, open floor, no other enemies; not evidence about play), hits a fight before and after, 40 fights: 3 Numbskulls 0.68 to 0.00, 6 Numbskulls 1.48 to 0.05; decisions every 0.2 s: 0.55 to 0.00 (3), 1.88 to 0.00 (6). Fights take about as long.
- Replay (`225/replay.py`, his moves as recorded): in the 0.6 s before the 51 hits of live108 he mostly walks off the line in 44, before in 31. Decisions with a swing 452, before 454. In live110 (45 hits; run before the review fixes) 30, before 32, but he goes along or across the line in 3, before 9; swings 350, before 359.
- Suite in two halves: 2,111 passed, 10 skipped, 1 xfailed and 1,830 passed before the last fix (the swing) and its test; the whole suite again on the merge. pyflakes clean. The review fixes were not reviewed again.
- Tests: `tests/test_numbskull_lane.py`; two new in `tests/test_lout_lane.py`; `tests/test_spawner_approach.py`: the reflex without a pursuit is now tested in Asphodel, the walk in Tartarus.
## Live check
Share of wind-ups that hit in Tartarus (`225/lane.py`, `geo.py`): base 188 of 1,035 (0.18; Tartarus only, live107 to live111). Over 300 wind-ups: pass at 0.09 or less, revert at 0.18.

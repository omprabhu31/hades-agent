# 220: walk across a bow Shade's line while it shoots
Status: IN PROGRESS (reworked after the first reviews; in re-check)
Owner: Claude (lead)
## Goal
Fewer hits by the arrows of Elysium's bow Shades. There was no rule for them. `ShadeBowRangedRapidFire` (the elite) and `ShadeBowRanged` cost 348 HP in 37 hits in six sessions, 8.8% of the damage in Elysium.
## Context
- **The game** (`WeaponData.lua:3444` and `3697`, `EnemyAI.lua:2262`, `EnemyProjectiles.sjson`): the bow is drawn for 1.1 to 1.8 s (`ShadeBowStart`) and follows him, then 0.5 s of hold (the elite 0.35 s), then an arrow at 3,000 a second that comes off 0.1 s after the shot. The elite shoots three, 0.45 s apart, each aimed anew. Measured in five sessions: from the last frame of the pose to the first arrow 0.52 s (elite 0.38 s), then 0.46 s. About a third of the plain Shade's shots and some of the elite's come at once when the pose ends, without the hold (`early.py`): those he sees only as they leave.
- The aim follows him until the shot, so the line cannot be left beforehand. What counts is moving across it from the shot until the arrow is past: of 26 arrows during which he moved 80 or more across, none hit; of the other 191, 36 did (`runtime/analysis/220/side.py`). He mostly stood and swung.
- **Off screen.** Most of the recorded hits came from Shades just out of view. But while a Shade aims at him the game draws a marker **on him** (`ShadeBowTargetMarker`, attached to his unit), and the mod has always passed it (`hero.targeted`). 34 of 36 hits came 0.4 to 1.75 s after a marker ended (`mark.py`).
## The change (`_bow_lines`, `_cross_bow_lines`, only in rooms `C_`)
- For each Shade in view the time of its arrows, from the end of the drawn pose (earliest and latest, as he looks about every 0.1 s), corrected by each shot he sees. If the shot he should have seen does not come within 0.2 s, the volley is over (stagger).
- A Shade that leaves the view after letting down shoots on from where he last saw it. One that leaves while it still aims is left to the marker: if the marker on him ends without a bow let down (or a Shade felled) in view, an unseen Shade shoots, from its last seen place if exactly one he has seen is now out of view, else from an unknown direction. Not in the Stadium, where Theseus' spear has the same marker.
- Whether a Shade out of view still has a row in the data is not used (hard rule 5). A volley ends by its own clock.
- While an arrow is let go or flies he walks across its line, one way during each arrow, and presses nothing (between two arrows he may turn: each is aimed anew). Within 0.3 s before an arrow he starts no swing, special or cast, which would root him. From an unknown direction he just keeps going one way. The crossing counts as a reflex, so Unstick and the navigator leave it alone.
- A heading that was really sent twice in a row and did not move him is left out until the volley is over (walls the map does not have).
- Emergencies, dashes and dodges that are already on stay as they are; so does the fight with a Shade within 200, which his swings stagger. The spear, splitter, ledge, stone gaze and touchdown guards come after it and have the last word.
## Checks
- **Simulation** (`sim.py`, `open.py`: the real policy, a Shade on screen, an enemy beside him that he fights; 60 fights of 9 s): arrows that hit, before / now: plain 120 of 120 / 3 of 119, elite 357 of 360 / 2 of 279. Between walls the map does not have, one or two Shades: 0.99 to 1.00 / 0.18 to 0.23; with no enemy beside him, so that he walks at the Shade, 0.89 to 0.92 / 0.41 to 0.49. The simulation is harsher than the game (17% hit there) and has no shots without the hold.
- **Cost:** swings in such a fight 16.4 before, 14.3 (plain) and 11.2 (elite) now; with two elites and walls 16.4 / 9.5.
- **Replay** (live100, live101, live107, live110; his moves and buttons as recorded, fed back to the policy): of 36 recorded hits he now crosses the line throughout the arrow's flight in 21, for a part of it in 7, not in 8 (mostly another dodge or an emergency goes first). First version: 13, 10 and 13. The rule acts in 513 of 6,731 decisions (first version 709).
## Live check
Hits an arrow: 0.17 before (36 of 217). Pass at 0.08 or less over 100 arrows; revert at 0.17 or more over 100, or if damage a second in Elysium drops by a quarter without fewer hits.
## Report
- Changed: `agent/policy/heuristic.py`, `tests/test_bow_shades.py` (19 tests). Suite in two halves: 1,687 passed, 10 skipped, 1 xfailed and 2,179 passed; pyflakes clean.
- **First reviews** of `0a04590e` (Codex: do not merge; Antigravity: merge after fixes). Taken: the unseen Shade's row, phantom volleys (left the view, fell, broken off), the stall memory, the reflex flag, the range edge, blocked headings kept between arrows, a volley first seen by its shot, the late resync, the clock after a long step, the gap veto, the stronger test.
- Not taken: a shot of a Shade that leaves the view and comes back within one decision (0.1 s) keeps its true time (Codex). `CueView` treats every enemy so (162), and the arrow is on screen by then. Two unseen Shades whose markers end one after the other share one record.
- Open: two Shades far apart can leave no heading that crosses both lines well.

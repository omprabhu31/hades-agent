# 220: walk across a bow Shade's line while it shoots
Status: IN PROGRESS (built; in review)
Owner: Claude (lead)
## Goal
Fewer hits by the arrows of Elysium's bow Shades. There was no rule for them. `ShadeBowRangedRapidFire` (the elite) and `ShadeBowRanged` cost 348 HP in 37 hits in six sessions, 8.8% of the damage in Elysium.
## Context
- **The game** (`WeaponData.lua:3444` and `3697`, `EnemyAI.lua:2262`, `EnemyProjectiles.sjson`): the bow is drawn for 1.1 to 1.8 s (`ShadeBowStart`) and follows him, then 0.5 s of hold (the elite 0.35 s), then an arrow at 3,000 a second that comes off 0.1 s after the shot. The elite shoots three, 0.45 s apart, each aimed anew. Measured in five sessions: from the last frame of the pose to the first arrow 0.52 s (elite 0.38 s), then 0.46 s.
- The aim follows him until the shot, so the line cannot be left beforehand. What counts is moving across it from the shot until the arrow is past: of 26 arrows during which he moved 80 or more across, none hit; of the other 191, 36 did (`runtime/analysis/220/side.py`). He mostly stood and swung.
- **Off screen.** Most of the recorded hits came from Shades just out of view. But while a Shade aims at him the game draws a marker **on him** (`ShadeBowTargetMarker`, attached to his unit), and the mod has always passed it (`hero.targeted`). 34 of 36 hits came 0.4 to 1.75 s after a marker ended (`mark.py`).
## The change (`_bow_lines`, `_cross_bow_lines`, only in rooms `C_`)
- For each Shade in view the time of its arrows, from the end of the drawn pose (earliest and latest, as he looks about every 0.1 s), corrected by each shot he sees. A Shade that leaves the screen shoots from where he last saw it.
- If the marker on him ends without a bow let down in view, an unseen Shade shoots: from its last seen place if he has seen exactly one that is now out of view, else from an unknown direction. Not in the Stadium, where Theseus' spear has the same marker.
- While an arrow is let go or flies he walks across its line, always the same way, and presses nothing (between two arrows he may turn: each is aimed anew). Within 0.3 s before an arrow he starts no swing, special or cast, which would root him. From an unknown direction he just keeps going one way.
- A heading that has not moved him for two decisions is left out until the volley is over (walls the map does not have).
- Emergencies, dashes and dodges that are already on stay as they are; so does the fight with a Shade within 200, which his swings stagger. The spear, splitter, ledge, stone gaze and touchdown guards come after it and have the last word.
- All of it is on screen: drawn poses, the marker, shots as they leave, last seen places.
## Checks
- **Simulation** (`sim.py`, `open.py`: the real policy, a Shade on screen, an enemy beside him that he fights; 60 fights of 9 s): arrows that hit, before / now: plain 120 of 120 / 3 of 119, elite 357 of 360 / 2 of 279. Between walls he does not know of, one or two Shades: 0.99 to 1.00 / 0.13 to 0.22; with no enemy beside him, so that he walks at the Shade, 0.89 to 0.92 / 0.32 to 0.42. The simulation is harsher than the game (17% hit there).
- **Cost:** swings in such a fight 16.4 before, 14.3 (plain) and 11.2 (elite) now; with two elites and walls 16.4 / 9.4.
- **Replay** (live101, live107, live110, his moves as logged): in 7 of the 12 recorded hits he now crosses the line throughout the arrow's flight, in 3 for a part of it. The rule acts in 208 of 4,469 decisions.
## Live check
Hits an arrow: 0.17 before (36 of 217). Pass at 0.08 or less over 100 arrows; revert at 0.17 or more over 100, or if damage a second in Elysium drops by a quarter without fewer hits.
## Report
- Changed: `agent/policy/heuristic.py`, `tests/test_bow_shades.py` (10 tests). Suite in two halves: 1,687 passed, 10 skipped, 1 xfailed and 2,170 passed; pyflakes clean.
- Open: a wall costs him about two decisions; two Shades far apart can leave no heading that crosses both lines well.

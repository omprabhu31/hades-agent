# 320: he stands in a beam because the map has a wall there
Status: DONE, merged 2026-12-29 (reviewed twice; the live check is open)
Owner: Claude (lead)

## Goal
Fewer HP lost to the forked beams of the Snakestones (`HeavyRangedForked`, `HeavyRangedForkedElite`), the costliest enemy of the Temple of Styx outside its boss room: 1,169 HP in seven sessions (live118 to live121, live123 to live125).

## Finding (`runtime/analysis/320/`)
- live125, D_Combat02, game time 2310.1 to 2311.6: he stood on one spot for 1.4 s and lost 64 HP to a beam. He had seen the launch and followed the fan rightly. By the room's map a wall lay between, so standing cost nothing by his reckoning, and `_out_of_fans` (267) kept him there although he was losing health all the time. 60 HP more in the same way at 2344.
- `walls2.py`, the policy replayed over the seven sessions, HP lost to these beams by what he knew at that moment:

| | HP |
|---|---|
| a known fan lies on him, way clear | 546 |
| a known fan lies on him, a wall of the map between | 365 (184 of them in live125) |
| no fan known | 165 |
| a fan known, but elsewhere | 89 |

- The map is right more often than not. Decisions with a known burning beam on his place behind a wall: 598 without a loss, 85 with one. Without a wall between: 242 and 117. So walls go on counting.

- Which walls are none (Claude's review, `review-b/`, 333 HP it could trace): 148 HP came through a `StyxDestructiblePillar` that had already dropped its rubble (its last stage has `StopsProjectiles = false`, `ObstacleData.lua`), 135 through outlines attached to another object (arches, gables, a statue), 15 through outlines our own map marks as letting shots through, 18 by the rounding of the bearing. All other walls held in 529 of 536 decisions.

## Change
- `agent/macro/planner.py`, `RoomGrid.beam_stopped`, used by `_fan_wall` alone: these three kinds stop no beam of a Snakestone. The pillars count as no cover even when whole, because the bridge does not say how worn one is. Shots of others are judged as before (`shot_stopped`).
- What is left for a wrong wall: `Fans.pierced` (`agent/policy/snakestones.py`). He loses a little health where only a wall keeps a burning beam he knows off him: that fan stops at nothing from then on, of two the nearer; not one that lay on him at the decision before and did nothing.
- `agent/policy/heuristic.py`, `_feel_fan`: asks it at a loss of 1 to 12 HP in a fight in the Temple, within 0.35 s, not to 0. While he is poisoned or on lying poison the loss must be 3 or more, because poison takes one at a time. Only if it says no does a loss count towards the two running of 299, whose conditions are as they were.
- Information used: his own health as drawn, fans whose launch he saw, the room's fixed map (hard rule 5).

## Replay (`walls2.py`, `dodge.py`, open loop, seven sessions)

| | before | after |
|---|---|---|
| HP lost to a known fan that a wall should have stopped | 365 | 4 |
| decisions behind a wall, unhurt and hurt | 598 and 85 | 467 and 2 |
| decisions with the way clear, unhurt and hurt | 242 and 117 | 381 and 221 |

`pierced` speaks five times. How many HP this saves cannot be told from a replay, because he then stands elsewhere; the 365 are the most.

## Live check
`runtime/analysis/320/walls2.py LIVE`: HP lost to a known fan behind a wall of the map, base 365 HP in seven sessions, 184 in live125. Over three sessions with the Temple: pass if no stand of over 0.4 s is left in it (at most 12 HP a fan); revert if more HP are lost to these beams a visit than the base of 267 (67).

## Reviews
Antigravity, of 82dd8f18: merge after fixes. Fixed: an explained loss still counted towards 299's two running; a loss while poisoned was left out, so the second stand of live125 was missed; two fans were opened at once by one loss; tests for these. The root cause came from the second review. Not done: a general cap on standing still while losing health (299's guessed fans behind a wall, 28 HP in live123, would need it).

Claude, of 82dd8f18: merge after fixes. Found the kinds of walls above; the rule could open a fan behind a real wall and so silence 299 (live121, D_Mini03). Both done. The fixes are the lead's, tested, not re-reviewed.

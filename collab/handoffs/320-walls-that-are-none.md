# 320: he stands in a beam because the map has a wall there
Status: IN REVIEW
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

## Change
- `agent/policy/snakestones.py`, `Fans.pierced`: he loses a little health where only a wall of the map keeps a burning beam he knows off him: that fan stops at nothing from then on (`Fan.pierces`). The next fan of the same crystal is stopped by walls again.
- `agent/policy/heuristic.py`, `_feel_fan`: asks it at the first such loss, under all conditions of 299 (a fight in the Temple, not poisoned before or after, off lying poison, 1 to 12 HP, within 0.35 s, not to 0). Only if it says no does a second loss running count for a fan he did not see fired.
- The same as `Beam.pierces` has done for Brimstones (their wall estimate).
- Information used: his own health as drawn and fans whose launch he saw (hard rule 5).

## Replay (`dodge.py`, open loop)
The rule speaks 15 times in the seven sessions, each time in a real beam, never by mistake. In the 2 s after these moments the beams took 277 HP of him. That is the most the rule can save; how much of it it does cannot be told from a replay, because he then stands elsewhere.

## Live check
`runtime/analysis/320/walls2.py LIVE`: HP lost to a known fan behind a wall of the map, base 365 HP in seven sessions, 184 in live125. Over three sessions with the Temple: pass if no stand of over 0.4 s is left in it (at most 12 HP a fan); revert if more HP are lost to these beams a visit than the base of 267 (67).

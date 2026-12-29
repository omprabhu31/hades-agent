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
- `agent/policy/snakestones.py`, `Fans.pierced`: he loses a little health where only a wall of the map keeps a burning beam he knows off him: that fan stops at nothing from then on (`Fan.pierces`); of two such fans the nearer. The next fan of the same crystal is stopped by walls again.
- `agent/policy/heuristic.py`, `_feel_fan`: asks it at the first loss of 1 to 12 HP in a fight in the Temple, within 0.35 s, not to 0. While he is poisoned or on lying poison the loss must be 3 or more, because poison takes one at a time. Only if it says no does a loss count towards the two running of 299, whose conditions are as they were.
- The same as `Beam.pierces` does for Brimstones (their wall estimate).
- Information used: his own health as drawn and fans whose launch he saw (hard rule 5).

## Replay (`dodge.py`, open loop)
The rule speaks 19 times in the seven sessions. At 17 a forked beam had hurt him in the last quarter of a second; at two (live120, 3685.2 and 3687.6) only poison had, and beams took 12 and 6 HP in the 2 s after. In the 2 s after the 19 moments the beams took 371 HP of him. That is the most the rule can save; how much of it it does cannot be told from a replay, because he then stands elsewhere.

## Live check
`runtime/analysis/320/walls2.py LIVE`: HP lost to a known fan behind a wall of the map, base 365 HP in seven sessions, 184 in live125. Over three sessions with the Temple: pass if no stand of over 0.4 s is left in it (at most 12 HP a fan); revert if more HP are lost to these beams a visit than the base of 267 (67).

## Reviews
Antigravity, of 82dd8f18: merge after fixes. Fixed: an explained loss still counted towards 299's two running; a loss while poisoned was left out, so the second stand of live125 was missed; two fans were opened at once by one loss; tests for these. Not done: a general cap on standing still while losing health (299's guessed fans behind a wall, 28 HP in live123, would need it).

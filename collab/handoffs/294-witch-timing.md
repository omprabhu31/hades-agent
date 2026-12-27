# 294: The bolts of elite Witches as moving points
Status: IN REVIEW
Owner: Claude (lead)
## Goal
Fewer hits by elite Witches (`LightRangedWeaponElite`, three bolts of 5 HP): 205, 75 and 190 HP outside the Furies' rooms in live118 to live120, and all 95 HP lost in A_Combat14 of live121.
## Finding
- 15 of the 38 hits in live120 came while he stood without an order. The policy took each drawn charge and each bolt for a lane, whenever the bolt would be where. With two or more Witches every step enters some lane, `_evade_ranged` finds no way out and returns no order, and he stands in the crossfire.
- 124's "press" (after 1.5 s without a swing he ignores the bolts and closes in) was the plaster on that.
- Her bolts leave up to 10 degrees to either side of her facing (249), so their exact way cannot be known.
## Changes
- `agent/policy/witch_bolts.py` (new): each bolt is a point that moves (570 units a second from 55 in front of her, 1,200 far, the first 0.25 s after her charge is drawn, three 0.15 s apart), as five fainter ones over 16 degrees. `step` compares his own action with the eight ways walked for several times, standing still and a dash, and answers only when that saves clearly: 0.1 expected hits for a walk, 0.4 for a swing or while he dodges something else. The arithmetic is that of the Megagorgon's pellets (`pellet_timing.expected_hits`, now with a speed and a start).
- `agent/policy/heuristic.py`: `_witch_bolt_step` after all other steps but the Brimstones', and on the result of the two ranged dodges. Casts, dashes and Calls are kept. Walls, pits, lava, traps, bomb circles and failed headings shut a way.
- The press is gone. In the Furies' rooms (`A_Boss..`) the lanes and 145's volley step stay as they were, because the bosses' rules reckon with them. Ordinary Witches have rows of their own (168) and are not touched.
- Input: her row's place and facing, her drawn charge, and a release he sees. Nothing about a Witch without a row is used but what he saw before.
## Model
`runtime/analysis/294/model.py`: a sword against elite Witches (120 armour, 60 health, 2.4 to 3.3 s between volleys and 470 units a second, as logged in live120), the real policy, 24 fresh seeds. Main loses 117 HP a minute there and has no order in 10% of its decisions.

| Fight | HP main | HP 294 | s main | s 294 |
| --- | --- | --- | --- | --- |
| eight Witches, four at once | 192 (SE 11) | 72 (6) | 99 | 63 |
| four, two at once | 50 (6) | 18 (3) | 47 | 32 |
| six, three at once, every second an ordinary one | 59 (5) | 30 (4) | 53 | 36 |

## Recorded volleys
`runtime/analysis/249/onreal.py`: 64 volleys (186 bolts) of live110, live111 and live113 as recorded, his path chosen by the policy: 35 hits on main, 22 with 294 (27 in the sessions themselves), swings 78 and 117, dashes 22 and 20.
## Cost
In live120's A_Combat05 (607 decisions): median 0.4 to 1.8 ms, 95th percentile 2.0 to 3.2 ms, longest 11 and 12 ms.
## Tests
`tests/test_witch_bolts.py` is new; `tests/test_witch_press.py` is gone with the press. Older tests that use an elite Witch as a stand-in for any lane run as in a Fury's room.
## Live check
`runtime/analysis/294/check.py`: live118 to live120, 10 visits to rooms with elite Witches outside the Furies' rooms: 47 HP a visit, 79 HP a minute. After eight such visits pass at 45 HP a minute or less; revert at 79 or more.
## Reviews
Open.

# 206: take-offs between the planner's cells
Status: IN REVIEW
Owner: Claude (lead)

## Goal
In B_Combat05 he gets to the Wave-Maker on the south-west island.

## Cause
live108, B_Combat05 at depth 17: 240 s, about 230 of them alone with one Wave-Maker 750 to 1,250 units off, 375 HP lost, dead. This is not 203's fault: with 203 the model does not get across either. From all but the first two of about 80 recorded poses the route search found nothing, with or without the hazards.

The channel to that island is 187 units wide. A certified dash (landing range 0.75 to 1.4 of 300 units, 20 clear of lava) must therefore start in the last 16 units or so of the bank. The search takes off only at cell centres, 25 units apart, and there the strip lies between two of them. From the south-east bank, at a spacing of 5 units, 260 points pass the same check. So the map had a way off the island but none on to it. In six other sessions with this room he was never on it either.

## Change
`agent/macro/planner.py`:
- `_fine_dash_links(cell)`: from a dry bank cell, steps of 5 units (45 at most) along each heading towards the lava; the middle of the strip that passes `lava_dash_clear` (unchanged check) is the takeoff. Cached per cell.
- Only the room-wide stage of an escalated search (180) uses them, after the padded search has failed, at a price that puts every ordinary way first. That stage now also runs where the room box is no wider than the padded one. Never for bosses, as before.

`agent/env/navigation.py`, `agent/policy/heuristic.py`: lining up such a takeoff (`_fine_takeoff`: not at a cell centre), the taps along the bank are checked over 24 units instead of 48, from the second try on, unless one of the last taps went over 27 units (570 of 572 recorded ones did not). The walk check keeps another 10 units clear, so a tap has to go over 34 to touch lava. Without this the route is there but he cannot reach the strip. Other takeoffs keep their rule (30 units, after six misses).

## Evidence
- **Replay of the search**, 29 recorded poses with their hazards: a route from 23 (two dashes, back over the south-east island); before from none. The other 6 share one passing hazard (150 units) on the strip.
- **All `B_` rooms, 299 random pairs of poses:** the 294 routes found before are identical; 4 of the 5 failures now have one, all in B_Combat05. Slowest slice 211 ms against 142 (each cell is computed once).
- **Closed-loop model** (`runtime/analysis/203/sim.py`, one Wave-Maker that stands still, 12 runs of 120 s, searches spent at the start): wave hits 22.5 (2.3) to 6.4 (2.1); time until he is within 350 units 120 (never) to 54 (12) s. No dash into lava. Some runs start with that hazard, which the model keeps for ever. **A model, not live play.**
- **live070's stall** was at the same strip: from its last frame, with taps of 18 (2.5) units, he now takes the dash within 80 to 135 decisions in 8 of 8 runs (with the wider taps check 1 or 2 of 8), without touching lava.
- `test_live070_leaves_failed_island_search_pose` expected him to wander off, as there was no way; it now runs with the new links off.

## Live check
B_Combat05 with an enemy on the south-west island: he gets there. Revert at two dashes into lava from such takeoffs (takeoff not at a cell centre).

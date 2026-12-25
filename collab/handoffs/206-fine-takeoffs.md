# 206: take-offs between the planner's cells
Status: DONE (merged 2026-12-25, not yet live)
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

`agent/env/navigation.py`: lining up such a takeoff (`_fine_takeoff`: not at a cell centre), the existing narrow tap check (30 units along the bank instead of 48) comes from the second try on instead of after six misses. The proof is the same, the last three taps under 24 units, but walks may lie in between; it starts anew in each room. Without this the route is there but he cannot reach the strip.

## Evidence
- **Replay of the search**, 29 recorded poses with their hazards: a route from 23 (two dashes, back over the south-east island); before from none. The other 6 share one passing hazard (150 units) on the strip.
- **All `B_` rooms, 299 random pairs of poses:** the 294 routes found before are identical; 4 of the 5 failures now have one, all in B_Combat05. Slowest slice 211 ms against 142 (each cell is computed once).
- **Closed-loop model** (`runtime/analysis/203/sim.py`, one Wave-Maker that stands still, 12 runs of 120 s, searches spent at the start): wave hits 22.5 (2.3) to 6.8 (2.0); time until he is within 350 units 120 (never) to 55 (12) s. No dash into lava; the model does not count walks into it. Some runs start with that hazard, which the model keeps for ever. **A model, not live play.**
- **live070's stall** was at the same strip: from its last frame, with taps of 18 (2.5) units, he now takes the dash within 160 decisions in 7 of 8 runs (with the tap check as before 1 or 2 of 8), without touching lava.
- `test_live070_leaves_failed_island_search_pose` expected him to wander off, as there was no way; it now runs with the new links off.

## Reviews
Codex (of `7bf3214c`): merge after fixes. That version checked taps over 24 units without proof; at a corner a tap lengthened by a speed boon could reach lava, and the recovery after a long stall could shut the new check out. Both are gone with the present rule. Tests added for the mutations that survived.

Antigravity (of `7bf3214c`): merge after fixes. The same two faults of the tap check, and one more, taken: the takeoff keeps the 10 units a tap keeps from lava where the strip allows it. In its 16 variations of the model (tap length and spread, moving and several enemies, knocks) no dash or walk of his ended in lava; only knocks did. In 11,639 replayed decisions only live108's visit (92) and live097's (5) change, none for the worse. **Known:** the way can be nearly three times the straight line, and nothing weighs his health or a nearer enemy on his own bank before he sets out, as for all crossings. The fixes were tested, not re-reviewed.

## Live check
B_Combat05 with an enemy on the south-west island: he gets there. Revert at two dashes into lava from such takeoffs (takeoff not at a cell centre).

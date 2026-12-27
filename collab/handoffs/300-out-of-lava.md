# 300: Never left standing in lava between fights
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Goal
A walk between fights that ends in lava does not leave him burning there.
## Finding (live122, first attempt, B_Combat06, depth 19)
- The room was won and the boon taken; the exits waited for the character who joins some fights (`talk_to`). He had moved to the other bank, about 1,000 units away.
- The straight approach had a cap of 4 s. He came to rest at the edge of the river (2 units inside it on the map), burning.
- No route starts in lava (`grid.plan` gives none), so every later approach failed at once: all twelve were used up in seconds, and then the loop waited for its watchdog. He burnt from 35 HP through all three Death Defiances; the last health was gone 24 s after he had stopped.
- On the room's map: from his place no route; from the dry ground a step away a route of four legs with one dash across.
## Changes
- `Macro.leave_lava`: when the hero burns (`hero.lava`, the red edge of the screen), outside a fight and with no screen open, he walks to the nearest ground that is dry for a body's width, over clear terrain and past no trap, in one of eight directions. A strip too narrow to stand on comes last.
  The red edge lasts up to 0.8 s longer than the lava, so on ground the map calls dry he first waits a second; if he burns on, the map is off there and he goes at least 60 units, to the side with the most room. Without a map or a visible tile he does not guess.
- Every planned walk that fails while he burns ends with it (`_walk_geometry`; the old body is `_planned_walk`): doors, pickups, wells, boats and characters.
- `talk_to` calls it after a leg that did not arrive. The first, straight approach gets 1 s for each 150 units, at least the 4 s it had, within the caller's 12 s; leaving the lava may take up to 4 s more, on purpose.
- The run loop calls it whenever it finds him in lava outside a fight, and then goes on with its pass.
## Verification
`tests/test_leave_lava.py` (21 tests). Antigravity's sweep over the maps of Asphodel (`runtime/analysis/300-anti/check_asphodel_maps.py`: starts in the lava up to 240 units from a bank, the red edge lasting 0.8 s, 3 s each): 201 of 225 end dry and 198 can be planned from there. The others were still on their way at 3 s.
## Live check
No HP lost to `LavaTileWeapon` outside fights beyond a second at a time; the line "left standing in lava" in the agent's output shows when it was needed.
## Reviews
Both of `4a0a93c9`; the fixes are the lead's, tested, not re-reviewed.

Codex: merge after fixes. Fixed: traps on the way; a screen, a fight or a new room ends the walk; the other walks between fights; repeated calls could keep the loop from the door. The time beyond the caller's is meant.

Antigravity: merge after fixes. Fixed: the red edge that outlasts the lava sent him on from dry ground; circling where map and game disagree; ends too near the bank to plan from; the wrong figures in this file.
Left: with no way out within his time the next pass of the loop tries again.

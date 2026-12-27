# 300: Never left standing in lava between fights
Status: IN REVIEW
Owner: Claude (lead)
## Goal
A walk between fights that ends in lava does not leave him burning there.
## Finding (live122, first attempt, B_Combat06, depth 19)
- The room was won and the boon taken; the exits waited for the character who joins some fights (`talk_to`). He had moved to the other bank, about 1,000 units away.
- The straight approach had a cap of 4 s. It ran out while he was crossing: he stood in the river, 27 units from dry ground.
- No route starts in lava (`grid.plan` gives none), so every later approach failed at once: all twelve were used up in seconds, and then the loop waited for its watchdog. He burnt from 35 HP to 0 and through both Death Defiances left, about 16 s in all.
- On the room's map: from his place no route; from the point `leave_lava` takes him to (0.2 s, 27 units) a route of four legs with one dash across.
## Changes
- `Macro.leave_lava`: when the hero burns (`hero.lava`, drawn as the red vignette), outside a fight and with no screen open, he walks to the nearest dry ground in eight directions that he can reach over clear terrain; where the map calls his place dry, to the side with the most room.
- `talk_to` calls it after a leg that did not arrive. The first, straight approach gets 1 s for each 150 units, at least the 4 s it had; the caller's 12 s stay the limit.
- The run loop calls it whenever it finds him in lava outside a fight, before anything else it does there; if it does not work, the loop goes on as before.
## Verification
`tests/test_leave_lava.py` (11 tests); the map check above.
## Live check
No HP lost to `LavaTileWeapon` outside fights beyond a second at a time; the line "left standing in lava" in the agent's output shows when it was needed.
## Reviews
Open.

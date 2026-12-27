# 278: the open Well keeps its place on the agent's map
Status: DONE
Owner: Claude (lead)

## Goal
The agent sees an open Well of Charon for as long as a player does, so that 265 can buy there.

## Context
- live118 was the first session with 265. No Well was visited and `wells.jsonl` was never written.
- The mod exported three open Wells there for 0.8, 0.3 and 0.8 s and then dropped them, with him 570 to 780 units off and the camera's view known.
- The unlocking graphic `WellShopUnlocked` plays for 27 frames at 30 a second and chains to `WellShopUnlockedLoop` (`Fx.sjson:31625` and `:31654`). `GetAnimationName` then gives the loop's name, which the mod did not know.
- In the rooms after bosses no Well was ever exported. The clip of live118's `C_PostBoss01` shows the open Well beside his way, with 323 Obols in his purse.
- A Well stood in seven rooms and in the five rooms after bosses. In three of the twelve he had over 220 Obols, the least the rule opens a Well for (reserve 200 and 20): A_Combat14 (233), A_Combat13 (351) and C_PostBoss01 (323, reserve 250). The two A rooms' Wells were 1,158 and 1,396 units off when the door lit, too far to go. So only C_PostBoss01 would have been a visit.
- Found by the reviews: even with the graphic known nothing would have been bought. The macro asked the planner for a place within 45 units of the Well's centre, inside its body, got none and did not walk. After a boss the Well is 742 to 989 units off at the fountain, where the runner decides, outside the picture's box and beyond the 650 of 265.

## Change
- `mod/AgentBridge.lua`: a table of the Well's graphics. Locked and relocking are not ready; unlocked and its loop are. Read-only as before, and only what is drawn.
- `agent/macro/well.py`: he walks to within 120 units (then 80 if its prompt is not the one shown), straight if the planner has no way. A Well that is out of the picture for a moment does not end the walk. The Store's rows may take 2 s to appear.
- `seek_well`: after a boss, with enough money, he sets out for the stairs for at most 4 s until a Well is exported and near, then visits it. The map's two places for Wells are not used, since the map says more than the picture.

## Acceptance criteria
- `tests/test_well.py`: the visit on the real maps of all three rooms after bosses, with the Well on either place.
- `tests/test_bridge_mod.py` covers all four graphics and the purging pool's.
- Whole suite, pyflakes.
- Live: the row of 265 in `collab/STATUS.md`. This is also the first time that the visit itself runs in the game.

## Reviews
Claude and Grok: both merge after fixes (the walk, the distance after bosses, the dropped export, the Store's 0.8 s, the text above). Fixed; both then said merge. After that the lead added a row in `wells.jsonl` for a search after a boss that finds no Well (not re-reviewed).
Open: beside the purging pool, 240 units from the Well, the game may show both prompts at once (Grok) or one (Claude, from the scripts). With both, he does not press and goes on to the stairs. The first live visit will tell.

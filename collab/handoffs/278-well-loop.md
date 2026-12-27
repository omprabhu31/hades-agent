# 278: the open Well keeps its place on the agent's map
Status: IN REVIEW
Owner: Claude (lead)

## Goal
The agent sees an open Well of Charon for as long as a player does, so that 265 can buy there.

## Context
- live118 was the first session with 265. No Well was visited and `wells.jsonl` was never written.
- The mod exported three open Wells there for 0.8, 0.3 and 0.8 s and then dropped them, with him 570 to 780 units off and the camera's view known.
- The unlocking graphic `WellShopUnlocked` plays for 27 frames at 30 a second and chains to `WellShopUnlockedLoop` (`Fx.sjson:31625` and `:31654`). `GetAnimationName` then gives the loop's name, which the mod did not know.
- In the rooms after bosses the Well is unlocked before the view is known. None was ever exported there. The clip of live118's `C_PostBoss01` shows the open Well beside his way, with 323 Obols in his purse.
- A Well stood in seven rooms and in the five rooms after bosses. In three of the twelve he had over 220 Obols, the least the rule opens a Well for (reserve 200 and 20): A_Combat14 (233), A_Combat13 (351) and C_PostBoss01 (323, reserve 250). In the other nine he had 18 to 182 and would have gone past anyway.

## Change
`mod/AgentBridge.lua`: a table of the Well's graphics. Locked and relocking are not ready; unlocked and its loop are. Read-only as before, and only what is drawn.

## Acceptance criteria
- `tests/test_bridge_mod.py` covers all four graphics and the purging pool's.
- Whole suite, pyflakes.
- Live: the row of 265 in `collab/STATUS.md`. This is also the first time that the visit itself runs in the game.

## Report
`tests/test_bridge_mod.py`: 217 passed. The new assertion fails without the change to the mod.

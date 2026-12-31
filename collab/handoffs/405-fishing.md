# 405: fishing
Status: IN PROGRESS
Owner: Codex
## Goal
The agent buys the Fishing Rod, fishes where a fishing spot shows after a fight, and hands its catch to the House chef, without risk to the run. First piece of Stage B of `docs/plan.md` (the user's scope of 26 November: everything a player can do).
## Context
Game scripts (`Contents/Resources/Content/Scripts`, read only; quote short excerpts at most):
- The rod: `FishingUnlockItem`, House contractor, work orders page, 1 Diamond (`SuperGems`); offered and affordable in live148. `agent/macro/contractor.py` buys only `Gems` orders. Diamonds are otherwise for nothing we need now: the sword's aspect is at rank 5 (check `broker.py` and `sword_aspect`: the purchase must not starve them).
- The spot: obstacle `FishingPoint` (`ObstacleData.lua:2561`), about one room in ten, at least ten rooms apart; usable when no fight is on and he is not in lava (`Interactables.lua:441`); `RoomManager.lua:5726`, `4935`.
- The fishing: `FishingScripts.lua:1`. After the use 0.25 s, then a start of about 0.65 s and 1.5 s before an input counts; none to three false dips (`FishingBobberFakeDunkA`) 2 to 5 s apart; 1 to 2 s later the real one (`FishingBobberDunk`): 0.34 s "Perfect", 0.34 s "Good", then too late (`FishingBobberResurface`). The `Use` control pulls in; pressed too early the fish is lost. Without a press it ends 4 s after that by itself. Damage cancels it (`Combat.lua:1158`, `1451`).
- The chef: obstacle 423399 in the hall (`DeathLoopData.lua:2650`), use function `TurnInFish`, only there while he has fish. He is frozen while the fish are counted.
- The mod (`mod/AgentBridge.lua`) already observes `SetAnimation` (line 2361) and exports House objects with their prompts (`Sections.broker`, `Sections.contractor`, line 1398 on). Its tests: `tests/test_bridge_mod.py`.
- House walks and visits: `agent/macro/house_route.py`, `contractor.py`, `broker.py`, `house.py` or what calls them, handoffs 387, 388, 393. After a fight: the macro collects the reward and goes to a door (`agent/macro/driver.py`).
## Hard rules for this task
- **Visible information only.** `obs` may hold: the spot's place and prompt as drawn, and the bobber's animation as drawn (idle, false dip, real dip, back up) with its age. Never `FishingState`, the number of false dips to come, the wait times, `FishingPointChance`, whether a later room has a spot, or which fish it will be. Tell the false dip from the real one only by the animation drawn.
- **At a person's pace.** The press comes no sooner than 0.20 s after the real dip is drawn, and the agent never uses the fixed intervals above to foresee the dip.
- The mod stays read-only: no gameplay, RNG or difficulty change; new globals in `SaveIgnores`; reversible by `mod/uninstall.sh`.
- Never touch the game, the saves or the installed mod. All offline.
## Wanted
1. The rod: bought once, when affordable, after the present priorities, never at the cost of an aspect rank or a broker trade that needs the Diamond. The purchase logged as the others are.
2. The bridge rows, and their tests.
3. A macro step after the reward is collected and before the door: walk to the spot if one is drawn and there is a safe way (traps, lava, pits: use what the pick-up walks use), use it, wait for the real dip, press, wait until he can move. Its own time limit (about 30 s for the fishing, a short one for the walk); one try a room; any failure, hit, menu or lost bridge falls back to the ordinary way to the door. Not in boss rooms, not in a room with enemies, not in the Styx's timed or poisoned rooms unless clearly safe. It must not count as a stall and must not break clips, episodes, the STOP file or the pause on an interruption.
4. The chef: at a House visit with fish, walk there and use it, within the visit's time, after the contractor; "not reachable" gives up quietly.
5. Rows in the logs (`fishing` in `stalls.jsonl` or a file of its own; `house.jsonl` for rod and chef): spot seen, reached, dips seen, press age after the dip, result as shown on screen.
6. A switch to turn it off in `scripts/` as other macro options have, default on.
## Scope
`mod/AgentBridge.lua`, `agent/macro/`, the bridge's reader if needed, tests, this handoff's Report. Not `agent/policy/`, not the policy's encoder shape (new `obs` keys must not change it), not STATUS, LOG, README, AGENTS.
## Acceptance
Tests with a fake bridge: false dips not answered, the real one answered between 0.20 and 0.60 s after it is drawn at decision steps of 0.05 to 0.11 s, a hit, a menu, a STOP and a timeout in the middle; the purchase rules; the chef. The mod's tests for the rows, and that no hidden field is exported. pyflakes clean. State what only a live session can show, and what to look at there first.
## Report
(owner)

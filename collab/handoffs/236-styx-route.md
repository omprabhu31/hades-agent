# 236: through the Temple of Styx to Hades' door
Status: IN PROGRESS
Owner: Claude sub-agent; lead: Claude
## Goal
After Theseus the agent goes on: the way into the Temple, the hub, its wings, the Satyr Sack, Cerberus, the last door, and out of the run cleanly after a win or a death. Today the runner records the arrival at `D_Hub` and stops the whole session there.
## Context
- He has never been in the Styx: no recordings. Facts come from the game's scripts (`RoomDataStyx.lua`, `RoomManager.lua`, `EventPresentation.lua`, `ObstacleData.lua` from line 213, `EncounterData.lua`, `NPCData.lua`, `StoreData.lua`'s `D_WorldShop`, `RunClearScreen.lua`), read only, in the game's `Content/Scripts`. Cite file and line for each fact you build on. Quote only short excerpts (public repo).
- What exists: `agent/macro/driver.py` (doors, rewards, shops, characters, walking), `agent/macro/rules.py` (choice of doors and boons), `scripts/run_agent.py` (the loop, stop at `D_Hub`, budgets, episodes), `mod/AgentBridge.lua` (what is exported: doors with reward icons, interactables with `curePool` and `fountain`, `hero.poisoned`, shops), `runtime/geometry/D_*.json` room maps (not in your worktree; 28 to 33 of 37 built, `044`). `docs/plan.md`, `docs/game_state_reference.md`, handoffs 044, 051, 071, 160.
- Hard rule 5: only what a human sees may guide him. The icons over the wings' doors are visible, which wing holds the sack is not, until it is seen. The mod is read only, and every new global of it must be in `SaveIgnores`.
## Wanted
1. A short account in this file of how the Temple works in the game: rooms and their order, what opens and closes doors, how a wing begins and ends, how he gets back to the hub, the sack and where it lies, what Cerberus needs, which screens and talks come up, the shop, what follows Hades (first win: talk, surface, run-clear screen, back to the House).
2. The runner plays on through it, instead of stopping: `styx_hub_reached` is still logged. Entering and leaving wings, revisits of the hub (the code counts a visit by room name and depth), picking up and handing over the sack, the last door, and Hades' room as a normal boss room.
3. A good choice of wing: by the icons and simple rules; the last door as soon as he has the sack, unless he is badly hurt and healing is on offer (keep it simple, give the reason).
4. Nothing may hang: every new wait or walk has a limit and a way out, as elsewhere in the driver. An unknown state ends in the driver's ordinary recovery, not in a stop of the session.
5. After a win: note a milestone (speed, God Mode off, Heat, seed), skip or press through what follows, and be in the House ready for the next attempt.
6. If something visible is missing from the bridge (say the sack, or a door's state), add it to the mod, read only, and list how it is seen on the screen.
## Scope
`agent/macro/*`, `scripts/run_agent.py`, `mod/AgentBridge.lua`, `agent/env/observations.py` if a new field needs it, tests, `docs/game_state_reference.md`, this file. **Not** `agent/policy/*` (237 works there), AGENTS.md, STATUS.md, LOG.md, README.md.
## Acceptance criteria
- Tests with made-up observations for each step above, among them: the second visit to the hub, a wing without the sack, the sack taken, Cerberus, the last door, a win, a death in the Styx, a door that does not open, an observation without the new fields.
- Rooms outside the Styx: no change in behaviour.
- `python -m pytest -q tests` in three or four parts and `python -m pyflakes scripts agent` pass. Lua: a syntax check, and the existing mod tests.
- What only a live run can show is listed as such.
## Report

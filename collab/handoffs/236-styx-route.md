# 236: through the Temple of Styx to Hades' door
Status: DONE, waiting for review and a live check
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
Author: Claude (Opus 5.6). Branch `fix/236-styx-route` from `13bac251`. He has not been in the Temple: everything below comes from the game's scripts and room maps, made-up observations and a simulation. Nothing was run live.

### How the Temple works
Files are in the game's `Content/Scripts`.

**Order.** `C_PostBoss01` → `D_Intro` (no fight, `RoomDataStyx.lua:992`, leads to the hub, line 1000) → `D_Hub` (1092) → wings, each back to the hub → `D_Boss01` (727) → `E_Intro` (744).

**Hub.**
- Five wing doors (map ids 551169, 551172, 551173, 551175, 551176) and the last door (547460). Two of the wings are marked on the first visit (`FirstAppearanceNumExitOverrides`, 1128): a mini-boss at the end and a better reward.
- A wing door he used is shut for the rest of the run (`CloseDoorsOnUse`, 1126; `RoomManager.lua:5021`; `RunManager.lua:2415`), and a shut door is no longer offered (`RunManager.lua:2467`). So the bridge's `doors` holds the open ones only.
- Every return is a new room visit with a higher depth, so (name, depth) tells the visits apart.
- Charon's shop stays the same (`PersistentStore`, 1103) and sells no food (`StoreData.lua:123-164`).

**Wing.** Small rooms `D_Mini01` to `14` (up to wing depth 3, line 455), then one end room (from wing depth 3, lines 110 and 607): `D_Combat01-06`, `D_MiniBoss01-04` in a marked wing (67), or `D_Reprieve01` with the sack. Wing depth is counted in `RoomManager.lua:1906-1912`. The end room's door leads back to the hub (`LinkedRoom`, 105; `StyxWarpDoor`, `ObstacleData.lua:288`).

**The sack.** `D_Reprieve01` may end any wing (`AllowAsAnyWingEnd`, 599) and is forced with a chance of 1 in (5 less the wings done) (`RunManager.lua:641-646`). So the sack is **as likely behind a marked wing as behind any other**, and the fifth wing has it for certain. It lies on the floor as an object that keeps the exit shut until it is taken (`RoomEvents.lua:2744-2751`). The fountain in that room also keeps the exit shut until used (`ObstacleData.lua:748` onwards).

**Cerberus.** He stands in front of the last door. His talk after `D_Reprieve01` (`NPCData.lua:6200` onwards) calls `UnlockDoor` with `RelockAllDoors` (`RoomEvents.lua:2522-2551`): **all wing doors shut and only the last door is left**. Then he is moved away and the tile that blocks the way is removed (`EventPresentation.lua:1974`). On later runs the last door is already lit when he comes back with the sack, but Cerberus still stands in the way (`ObstacleData.lua:352-356`). The first visit ever opens with a talk (`CerberusStyxMeeting01`, `NPCData.lua:6217`).

**After Hades.** `HadesKillPresentation` (`CombatPresentation.lua:2722-2806`): last words, then the run-clear screen (`RunClearScreen.lua:1`, flag `RunClear`), which has to be closed. Then the door to `E_Intro`: a slow walk to a way out that is not an exit door and opens by itself when he is near. In `E_Story01` the talk with Persephone ends the run (`SurfaceKillHero`, `DeathLoop.lua:42`) and he wakes in the House. After the ending has been seen, the door in Hades' room ends the run directly.

**Next escape.** After the first win the run door opens the Pact of Punishment first (`DeathLoop.lua:312`, `MetaUpgrades.lua:394`). Not in the brief; without it the session would have stuck there.

### What changed
- `agent/macro/styx.py` (new): places, use ranges, the two pits, the road on the surface, and `StyxRun`, what he remembers of one escape (sack, Cerberus, win).
- `agent/macro/rules.py`: in the hub the last door scores 200. A marked wing scores 20 less in the Styx (45 less at half health or below, as everywhere), because it is no likelier to hold the sack.
- `agent/macro/driver.py`: `_styx_door` walks into a Temple door's own use range and presses. Every second try leaves it out, and the ordinary approaches stay the fallback. New: `feed_cerberus`, `walk_road`, the dash over a pit.
- `scripts/run_agent.py`: no stop at `D_Hub`; `styx_hub_reached` once per escape. Cerberus after the shop and before the doors, at most 4 tries per visit. Run-clear screen, surface and Pact menu (Start only, never a rank, at most 6 clicks). `run_cleared` with speed, God Mode, Heat and seed; it counts only at speed 1.0, God Mode off, Heat 0, and never when one of them is unknown.
- A door that fails 6 times, or a shop that keeps opening, in a `D_` or `E_` room gives up the escape by the ordinary recovery, not the session (still at most 3 per session). Truncated fights: 6 in a row in a `D_` or `E_` room, elsewhere 2 as before.
- On the surface the time, episode and room budgets do not stop him, so that a won run ends in the House. The 240 s room watchdog still does.
- `mod/AgentBridge.lua`: `kind` on three characters (visible by their looks), `info.run` (logging only). No new global. All of it works with the old mod too, except that a win then never counts.
- `docs/game_state_reference.md`; `tests/test_styx_route.py` (new); one test in `tests/test_learn_cli.py` renamed, since the hub no longer stops the run.

**Choice of wing.** "Unless he is badly hurt and healing is on offer" has no case in the game: no wing's reward is healing and the shop sells no food. So with the sack he always goes to Cerberus, after the shop.

### Checks
- `python -m pytest -q`: 4061 passed, 210 skipped (room maps are not in this worktree). Run as one process, not in parts: my split of the file list failed, and the suite took 48 s. `tests/test_styx_route.py` alone: 36 passed; `tests/test_bridge_mod.py`: 200 passed. The Lua syntax check is that these load the mod through `lupa`; there is no `luac` here.
- `python -m pyflakes scripts agent`: clean.
- Simulation (not committed): the real `take_door` with the real `D_*` maps, a hero who moves at 540 units/s and stops at walls, from each room's entrance to each of its doors, as drawn and mirrored. All doors of all 28 maps were pressed from inside their use range, and Cerberus' talk was opened. The dash is modelled as 330 units that need free floor at the end; the real one may differ. Before the new code `D_Intro`, `D_Boss01`, the last door and `D_Mini08` had no route that ended near enough, and `D_Mini10` failed in the first simulation too: it has a pit like `D_Mini08`.
- The tests cover the steps the brief names: second hub visit, a wing without the sack, the sack, Cerberus, the last door, a win, a death, a door that does not open (inside and outside the Styx), and the old mod without the new fields.

### What only a live run can show
1. Cerberus: whether his prompt shows from where he stops, and whether the hand-over frees the way as the map says.
2. The dashes in `D_Mini08` and `D_Mini10`. Handoff 044 already listed `D_Mini08` as not passable. The game may also open a way there that the map does not show.
3. The run-clear screen: Esc and a click at (1600, 990) by turns. The Pact menu: a click at (1260, 996). Both places are computed from the scripts.
4. The road on the surface: points from maps I built for `E_Intro` and `E_Story01`; the pace of 115 is from the script.
5. Whether the pause menu offers Give Up on the surface. If not, a hang there ends the session as a failed recovery does today.
6. How long the fight with Hades is against the step limit.

### Open
- The mod has to be installed again before `kind` and `info.run` appear. **Without that a win is logged but does not count.**
- A boon menu without a card he can take, a shop that does not close, and the sixth truncated fight in a row still stop the session: the recovery needs a free pause menu and cannot work there.
- For 237: in `D_Mini08` and `D_Mini10` enemies can stand across a pit, and the fight has to deal with that. The runner crosses only after the fight.
- `D_Boss01`: Hades' second phase opens with a talk, handled by the existing advance of boss dialogue; not tested here.

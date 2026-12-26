# 236: through the Temple of Styx to Hades' door
Status: review points fixed, waiting for the reviewers' second look and a live check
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
- `agent/macro/rules.py`: in the hub the last door (known by its id) scores 200. A marked wing scores 20 less in the Styx (45 less at half health or below, as everywhere), because it is no likelier to hold the sack.
- `agent/macro/driver.py`: `_styx_door` walks into a Temple door's own use range and presses. Every second try leaves it out, and the ordinary approaches stay the fallback. New: `feed_cerberus`, `walk_road`, the dash over a pit.
- `scripts/run_agent.py`: no stop at `D_Hub`; `styx_hub_reached` once per escape. Cerberus after the shop and before the doors, at most 4 tries per visit. Run-clear screen, surface, the boat home, and the Pact menu (Start only, never a rank, at most 6 clicks per House visit).
- In `D_`, `E_` and `Return` rooms these give up the escape, not the session: a door that fails 6 times, 6 truncated fights in a row, a shop that keeps opening or does not close, a boon menu without a usable card, a locked talk, 240 s without a change, and a hard limit of 600 s per visit without the fights (900 s on the boat). Still at most 3 give-ups per session.
- `scripts/quit_game.py`, `scripts/stall_recovery.py`: for those rooms Give Up also works in a fight or over an open menu. The bridge must show the same escape with a living hero, and the pause menu and its button must be read on the screen before anything is clicked.
- Once the run is won, the time, episode and room budgets do not stop him, so that it ends in the House.
- `mod/AgentBridge.lua`: doors without an icon carry no reward; `kind` on three characters and, in the Temple and on the surface, only characters in the picture; `info.run` (logging only). No new global.
- `docs/game_state_reference.md`; `tests/test_styx_route.py` (new); one test in `tests/test_learn_cli.py` renamed, since the hub no longer stops the run.

**Choice of wing.** With the sack he goes to Cerberus after the shop, where an affordable Centaur Heart comes first. At 45% health or less, one unmarked wing with a Heart over its door is done before that, once per escape. My first version said nothing in the Temple heals; that was wrong, a Heart heals what it adds.

### The reviews of dbe04e6f
| Point | Holds? | Done |
| --- | --- | --- |
| 1 Last door | Yes | Known by id 547460 in `D_Hub`. Tests feed the mod's own snapshot to `choose_door` and `StyxRun`. |
| 1 Hidden rewards elsewhere | Yes, with one exception | Blanking all of them would have harmed Chaos gates: `SecretDoor` hides its preview too, and without `TrialUpgrade` the rules would treat the gate as an ordinary door. It keeps the label. The stairs after a boss lose a false `Story`; the driver knows them by the room. |
| 2 Out of the picture | Yes | He steers by Cerberus' and Persephone's fixed places. A row counts only in the picture or with a prompt, in the mod and in Python, so the old mod is covered. Other rooms still get rows from beyond the picture, as before; that is a question for its own task. |
| 3 What a win is worth | Yes | Speed, God Mode and Heat come from the bridge at the end, and every frame of the escape is checked: what spoils it once spoils it. An escape not seen from the House does not count. Without a fight the event is `run_ended_peacefully`. |
| 4 Holding or stopping | Yes | See above. What remains is under "Open". |
| 5 Budget on `RunClear` | Yes | Handled from that screen until the House. |
| 6 Pact clicks | Yes | Counted per House visit, and the menu must still be open when the cursor is there. If 6 clicks do not start it, the session stops, as for other failures in the House. |
| 7 Hearts | Yes | See "Choice of wing". Marked Heart wings are left out: a mini-boss at 45% health costs more than the Heart gives. That is my judgement, not a measurement. |
| 8 Cerberus again | Yes, same cause as 1 | He also leaves at once when Cerberus' place is in view and empty. |
| 8 `Return01` | Yes | `Return01` to `06` (`RoomData.lua:128-290`) row home with the credits and without input, then `SurfaceKillHero`. The runner waits, 900 s per room. |

The interruption pause runs the game at 0.1 without input. It does not spoil a win; `pauses` in the milestone says how many there were.

In the peaceful ending Hades only talks. The runner now talks to him, and looks for him after 45 s without a fight.

### The reviews of 3c923fa6
All eight points hold.

| Point | Done |
| --- | --- |
| 1 Cerberus skipped | Both remedies. `PICTURE_HALF` in `styx.py` and `PictureHalfWidth`/`PictureHalfHeight` in the mod are the same box, and a test compares them. His place counts as empty only after he was seen there in this visit. This replaces "8 Cerberus again" above. |
| 2 Spoilt escape | The bridge hands every frame to `Fairness`, in order. A breach, a missing frame number or a frame without speed, God Mode or Heat spoils the escape until the next House frame. Speed 0.1 is accepted only while an interruption pause is on. `godModeLevel` spoils too. The raw option goes to `rules.jsonl` when it changes, and into the milestone. |
| 3 Give Up over a screen | "Resumed" needs a fresh frame without an overlay. Before Give Up the runner closes the blocking screens: Escape, then the close button (none known for the trait, sell and codex screens), three rounds. If one stays, the session stops after that one try. `quit_game.py` is unchanged. |
| 4 Hades with an old mod | In the Temple and on the surface only characters in the picture or with a prompt are talked to. |
| 5 Late clicks | With `ready`, `click_ui` waits up to 0.6 s for a newer frame that still shows the menu, and says whether it clicked. Only sent clicks count for the Pact; openings have the same limit of 6. The run-clear click has the guard too. |
| 6 Heart | Used up when he leaves the hub for that wing. Three walks at most; they do not count towards the room's door failures. |
| 7 Sack | From the lit door, or from the pickup seen in its place and then gone from the list. |
| 8 Hub speed | From the bridge. |

### The re-check of 367929a4
All six points hold.

| Point | Done |
| --- | --- |
| 1 Frame without a room name | Only loading frames (`loading`, `LoadScreen`) are let off. When the mod itself says `inRun = false` it sends no rules, so their absence is no offence there, but a wrong speed still is. |
| 2 Escape after the screen has closed | Escape and the click each need a newer frame with the same screen in the same visit. Newer means a higher frame number. |
| 3 House frame before the check starts | `Fairness.attach` replays the frames already read, from the last House frame on, if the stream is fresh. `first_offence` in the milestone keeps the reason, field, frame and room of the first offence. |
| 4 Partial pickup list | It shows what lies there, but nothing counts as gone from it. |
| 5 No picture | Without a valid `view` only a character with a drawn prompt counts. The box round the hero is no longer used here. |
| 6 Sixth Pact opening | It gets its clicks. The limit on openings is applied before the run door is pressed again. |

### Checks
- After the re-check, with main merged at `e7e9c92a` (237): full suite in two halves, 2343 passed, 119 skipped, and 1943 passed, 91 skipped; `pyflakes scripts agent` clean; the merged mod compiles (`load` through `lupa`, Lua 5.2). The new tests were also run on `367929a4`: every one of the six points has tests that fail there.
- Third round: full suite in two halves after merging main at `69e019f9`: 2323 passed, 128 skipped, and 1879 passed, 82 skipped; `pyflakes scripts agent` clean; the map simulation below again without a failure.
- Each new guard was taken out in turn (18 changes); a test failed each time.
- Second round: full suite in two halves at the same time: 1681 passed, 89 skipped, and 2427 passed, 121 skipped. The skips I looked at need room maps or recordings that are not in this worktree. The Lua syntax check is that the mod tests load the mod through `lupa`; there is no `luac` here.
- `python -m pyflakes scripts agent`: clean.
- Simulation (not committed): the real `take_door` with the real `D_*` maps, a hero who moves at 540 units/s and stops at walls, from each room's entrance to each of its doors, as drawn and mirrored. All doors of all 28 maps were pressed from inside their use range, and Cerberus' talk was opened. The dash is modelled as 330 units that need free floor at the end; the real one may differ. Before the new code `D_Intro`, `D_Boss01`, the last door and `D_Mini08` had no route that ended near enough, and `D_Mini10` failed in the first simulation too: it has a pit like `D_Mini08`.
- The tests cover the steps the brief names: second hub visit, a wing without the sack, the sack, Cerberus, the last door, a win, a death, a door that does not open (inside and outside the Styx), and the old mod without the new fields.

### What only a live run can show
0. Whether `ConfigOptionCache.EasyMode` is an explicit `false` with God Mode off. If the game leaves it empty, no win counts: read `god_mode_raw` in the first rows of `rules.jsonl` of the next session.
1. Cerberus: whether his prompt shows from where he stops, and whether the hand-over frees the way as the map says.
2. The dashes in `D_Mini08` and `D_Mini10`. Handoff 044 already listed `D_Mini08` as not passable. The game may also open a way there that the map does not show.
3. The run-clear screen: Esc and a click at (1600, 990) by turns. The Pact menu: a click at (1260, 996). The same goes for the close buttons of the shop (960, 980) and the Pact (520, 996). All are computed from the scripts; the shop's assumes that its background is centred.
4. The road on the surface: points from maps I built for `E_Intro` and `E_Story01`; the pace of 115 is from the script.
5. Whether the pause menu opens with Give Up in a fight, over a boon menu and on the surface. The scripts do not list the boon menu or a talk among the screens that block pausing (`UIScripts.lua:2476-2500`).
6. How long the fight with Hades is against the step limit.

### Open
- One failed snapshot in the mod, or one lost line, makes the whole escape ineligible. How often that happens is not known; `gaps` in the milestone says how many there were.
- The mod has to be installed again before `kind` and `info.run` appear. **Without that a win is logged but does not count.**
- What can still stop a session in the Temple: a fourth give-up; a screen that blocks pausing and does not close with Escape (shop, run-clear screen); a recovery that ends on a screen it cannot read. In a fight he stands still while the pause menu is read, normally a moment, at worst twice 12 s.
- For 237: in `D_Mini08` and `D_Mini10` enemies can stand across a pit, and the fight has to deal with that. The runner crosses only after the fight.
- `D_Boss01`: Hades' second phase opens with a talk, handled by the existing advance of boss dialogue; not tested here.

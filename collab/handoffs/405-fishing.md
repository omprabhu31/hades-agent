# 405: fishing
Status: DONE (live check open)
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

### Implementation

- The Contractor scans the ordinary Work Orders first, then buys and confirms the one-Diamond rod when the sword aspect has been seen at rank 5. The broker's remaining Titan Blood chain can spend Diamonds while the rank is below 5. An unknown rank therefore defers the rod. A final Hall visit can finish the purchase after the courtyard has shown the rank.
- The bridge follows the point's active graphic and live Use text, the four bobber graphics, and the catch banner. It tracks when the observed cast or chef tally releases movement. The chef exposes the visible notice and Use prompt. Future dips, fish holdings, fish identity, spawn chances and game fishing state are excluded from the observation. The policy encoder is unchanged.
- The runner tries once per visit after collecting the reward. The approach uses the pickup geometry planner with guarded foot movement on mapped floor and a six-second limit. It skips bosses, all of Styx, missing geometry and unsafe or occupied rooms. The cast has a 30-second limit and checks STOP and observation freshness throughout. Its time is excluded from the room stall watchdog. The door still owns the clip cut.
- After the Contractor, the chef is approached with a catch remembered from this session or a visible chef cue. An existing catch can go unclaimed while the chef is off screen and there is no remembered catch. The turn-in is bounded by the visit and session clocks.
- `--no-fishing` disables the purchase, room detour and chef. `fishing.jsonl` records the sighting, prompt reached, dip observations, reel age as estimated from the received frame, and displayed result. Purchases and chef outcomes are in `house.jsonl`.

### Offline verification

The commands below ran from the task worktree through the shared 353 lock, with stdin closed. The first combined regression run exposed legacy runner callers that omit the new option. The default now covers those callers, and the reruns below passed. The first Lua run also caught two missing stub initialisations, which were corrected.

- `-m pytest -q -p no:cacheprovider --tb=short tests/test_fishing.py tests/test_contractor.py tests/test_macro_walk_detours.py` passed 252 tests. The fake bridge covers 0.05–0.11 s decision steps, false dips, the real dip, hits, menus, STOP, loss of observations, timeouts, purchase ordering, chef reachability and the runner's clip and stall accounting.
- `-m pytest -q -p no:cacheprovider --tb=short tests/test_bridge_mod.py` passed 250 tests.
- `-m pytest -q -p no:cacheprovider --tb=short tests/test_blocking_pickups.py tests/test_house_mirror_stalls.py tests/test_interruption_pause.py` passed 165 tests.
- `-m pyflakes scripts agent` and `git diff --check` passed.

### Live validation

Start with the first clear room showing a fishing point at 1.0 speed. Compare the room clip with `fishing.jsonl` for the prompt approach, visible real dip, input latency, displayed catch banner and movement returning before the door. Confirm that the camera inset does not hide a clearly visible bobber during its zoom. On the next Hall visit, compare `house.jsonl` with the Contractor's Purchased row and the chef's actual tally. The native prompt geometry, frame delivery delay and in-game catch and turn-in remain unmeasured.

## Reviews
Codex (fresh session): merge after fixes. Taken by the lead, tested, not re-reviewed: the chef's row only while he is on the screen (a remembered catch leads to where he always stands, as to the contractor's desk); "ready" only once nothing holds the hero, also after a hit early in the cast; the bobber's pose is the graphic drawn now, as the engine chains a false dip back to idle by itself; the banner's result ends with its title; the press between 0.25 and 0.50 s of the game's order for the graphic (before: 0.205 to 0.595), for the frame until it is drawn and the way of the key. How late the flash is drawn and the key arrives is not measured: compare the first `reel` row with its clip.

Claude (fresh session): merge after fixes; fishing can neither loop nor end a run. Taken by the lead, tested, not re-reviewed: a pause on an interruption also moves on the cast's own time limit, so a cast still open when the run resumes is waited for; on a hit or an enemy during a cast one press lets go of the rod (`let_go` in `fishing.jsonl`), never on a menu, a STOP or in another room; the chef's time is not counted as a stall; a rod seen as purchased on the contractor's pages counts as owned, so a rod from an earlier session is not sought again, and without a Diamond on the HUD it does not hold up the end of a session; a test of `abort` on the real planned walk. That the press on a hit really ends the cast in the game is to be seen live.

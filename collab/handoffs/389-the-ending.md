# 389: the story's ending
Status: DONE (played live in live143, with one correction)
Owner: Codex (implementation); reviews: a fresh Claude session and a fresh Codex session
## Goal
The agent plays through the story's ending, once, without ending the session, hanging, or giving the run up, and goes on with the next attempt.
## Context
- The save has just had Persephone's eighth meeting (live142) and its errand (388). The **next** win brings `PersephoneMeeting09` (`NPCData.lua:46499-46597`): ordinary, but it sets `HadesEndingFlag`.
- The time he **next reaches Hades after that**, there is no fight. `Hades` does not activate (`EnemyData.lua:22352-22355`); `NPC_Hades_Story_02` stands there (`EnemyData.lua:25569`) with `LordHadesBeforePersephoneReturn01` (`EnemyData.lua:23700-23740`). Find out how that talk starts (by itself or by the use prompt), what unlocks the way out, and where it leads.
- On the surface: `PersephoneReturnsHome01` (`NPCData.lua:46603-46735`), then `LeaveRoomWithNoDoor` to `Return01`, and `HandleReturnBoatRide` through `Return02` to `Return06` (`RoomData.lua:128-290`, `RoomPresentation.lua:6201-6430`): input is blocked and credits roll for several minutes. The runner's room watchdog (`ROOM_STALL_S`, 240 s) would give up the run. Work out how long each room lasts from the scripts, as far as they say.
- Then the Great Hall with `Ending01` (`DeathLoopData.lua:790-1195`), a long dialogue that ends by loading `DeathAreaBedroomHades`, with a presentation of 38 s or more and an achievement banner. From there he must get back to the Hall, the bedroom and the courtyard.
- After `Ending01`: `CheckRunEndPresentation` (`RoomPresentation.lua:3226`) and the RunClear page may differ on later wins, and Hades' own talk before the fight (`LordHadesPostEnding01`). Read whether the present handling still fits.
- Present handling: `agent/macro/styx.py` (temple, surface, RunClear), `scripts/run_agent.py` (`run_ended_peacefully` at about line 848, the dialogue branch, the watchdogs, the House route), `agent/macro/hades_bedroom.py`, `scripts/stall_recovery.py`.
## Wanted
1. A table: each step of the ending, what the screen shows, what a player presses, what the agent does today, and whether it gets through.
2. The smallest changes that get it through every step. The signs used must be things a player sees (the room's name, an open dialogue, a drawn prompt, a hidden HUD, the picture standing still under a cutscene). No text-line records, flags or timers as policy input. A cutscene may outlast the watchdog only in the named rooms, and only up to a stated limit; after it the usual recovery runs.
3. A peaceful end counts as `run_ended_peacefully`, never as a win over Hades, and never as a milestone. The next real win after the ending must still count.
4. Tests for each changed step, with frames as the mod sends them.
## Scope
May edit: `scripts/run_agent.py`, `agent/macro/styx.py`, `agent/macro/hades_bedroom.py`, `scripts/stall_recovery.py`, the mod only if something drawn is missing from `obs`, tests, this handoff. Not: combat policy, `AGENTS.md`, STATUS, LOG, README, other checkouts.
## Report

| Step | What the player sees and does | Behaviour at the start of 389 |
| --- | --- | --- |
| Ninth win, surface | Close Run Clear, take Hades' exit, walk up to Persephone, and advance her dialogue. The ordinary surface death returns Zagreus to the House. | Existing Run Clear, road and dialogue handling cover this route. |
| Peaceful visit to `D_Boss01` | Hades stands aside and the dialogue opens on its own. Advance it and use the exit when it lights. | Existing dialogue and lit-door handling cover this route. The boss intro switches to the neutral Hades and runs the conversation automatically. Finishing the non-combat encounter unlocks the exit after the usual readiness checks. |
| `E_Intro` and `E_Story01` | Follow the road and approach Persephone. Advance the conversation as it continues on the boat. | The existing road macro stops when the dialogue opens. The same dialogue continues across the map load to `Return01`. |
| `Return01` | Advance the remaining garden conversation on the boat, then watch the river and credits. | The generic loop clicks dialogue and had a 900 s allowance for rooms beginning with `Return`. The new path sends dialogue clicks and otherwise waits. |
| `Return02` to `Return05` | Watch Charon row and the credits roll. The maps change automatically. | The old loop usually idled because there was nothing to use. The new path waits without running pickup, movement or interaction macros. |
| `Return06` | Watch the last rowing leg, advance Persephone's dialogue at the gates and wait for the House to load. | The generic dialogue and death handlers could get through. The new path explicitly waits outside dialogue and keeps the per-map cap. |
| Great Hall reunion | The boat arrival places Zagreus in range of Cerberus, so the family conversation starts automatically. Advance it. | The busy House route or budget checks could take precedence in a gap before the dialogue starts. The runner now waits for it after a boat arrival. |
| Hades' bedroom | The map changes during the conversation. Watch the family portrait, advance the last line and wait for the achievement banner. Walk through the automatic exit to the Hall. | The old loop could stop on budget or try the earlier portrait errand. It now waits while the visible portrait covers the dialogue, uses the existing HUD settling routine after the last line and walks to the exit. |
| Hall, Zagreus's bedroom, courtyard | Take the usual path and use the escape door. Start the Pact as displayed if it opens. | Existing House route resumes after the reunion, subject to the configured budgets. |
| First later fight and clear | Advance Hades' new pre-fight dialogue, fight him, close the same Run Clear panel and take the exit. Watch the narrated death before the House loads. | The fight intro and Run Clear panel fit the existing handlers. The post-ending exit stays in the boss room for a presentation that can outlast the old 15 s press wait. |

**Source and timing.** The peaceful dialogue is launched by `BossIntroHades` / `BossIntro` (RoomEvents.lua:1749-1834, EnemyData.lua:23591-23765). The non-combat encounter records a game clear separately from a fight and then checks and opens the exit (EncounterData.lua:3861-3905, RoomManager.lua:2550-2578). `CheckRunEndPresentation` loads the surface before the ending. Later it plays the narrated death in place (RoomPresentation.lua:3220-3279). The longest explicit outro hold found in the installed data is 25.3 s (HeroData.lua:8792), plus about 8 s of scripted presentation waits (UIPresentation.lua:217-325 and RoomPresentation.lua:3237-3279). The Run Clear panel still comes from the combat-victory presentation and binds Cancel to its same close control (CombatPresentation.lua:2801, RunClearScreen.lua:1-45).

Persephone's on-approach scene and the initial boat dialogue are in NPCData.lua:673-759 and 46603-46734. `Return06` presents its own gate dialogue (NPCData.lua:46736 onward, RoomData.lua:265-290 and RoomPresentation.lua:6315-6332). The scripts drive each boat towards its map marker at 125 world units/s and wait until it is within 200 units (RoomPresentation.lua:6335-6393). Read-only placement analysis with `scripts.room_geometry.parse_placements` measured the ship-to-marker distances in `Return01` through `Return06` as 8115.0, 4387.2, 7260.4, 4545.6, 7323.2 and 1277.5 units. The corresponding straight-line travel to within 200 units is about 63.3, 33.5, 56.5, 34.8, 57.0 and 8.6 s at normal speed. These are script and geometry estimates, not live timings. `Return01` also waits 2 s before rowing. `Return01` through `Return05` have a 2 s exit fade apiece, and `Return06` has 1 s before its dialogue and about 8 s of scripted transition waits afterwards (RoomPresentation.lua:917-931, 6215-6240 and 6315-6433). Loading, player-paced dialogue and concurrent voice and credit tracks have no fixed total duration in these scripts.

The boat arrival point is about 1511 units from Cerberus on the Hall map, inside the 2000-unit trigger (RoomPresentation.lua:2807-2839, DeathLoopData.lua:790-1195). The last line loads Hades' bedroom before the portrait presentation (Narrative.lua:215-221, 307-333). The portrait waits 38 s and takes another 1 s to fade (RoomPresentation.lua:4393-4462). The achievement banner blocks input for about 7.5 s (EventPresentation.lua:2866-2881). The bedroom's automatic exit opens for the completed ending and leads back to the Hall (DeathLoopData.lua:4647-4659).

**Changes.** The six exact boat maps have a 360 s per-visit limit, with the usual recovery on expiry. The runner completes the boat-to-bedroom reunion before honouring the session budget in the Hall, uses the live portrait overlay as a cue to wait, and proceeds through the standard House route. A hidden HUD after a press on Hades' exit allows up to 45 s for the narrated outro. Only observed combat or Run Clear in Hades' boss room counts as evidence of a fight. The peaceful route still logs `run_ended_peacefully` exactly once, with `hades_defeated` and `counts_as_milestone` both false. No story records, game flags or hidden timers enter the policy.

**Verification.** All commands below ran through the shared 353 lock. The first targeted ending/bridge selection passed 9 tests. The final focused checks were:

- `-m pytest -q -p no:cacheprovider tests/test_styx_route.py tests/test_courtyard_loop.py tests/test_stall_recovery.py` passed 220 tests. This covers the peaceful dialogue, all six boat maps, capped stall recovery, both reunion budget cases, the next courtyard departure, the narrated boss outro and a later milestone.
- `-m pytest -q -p no:cacheprovider tests/test_bridge_mod.py` passed 245 tests, including the visible portrait overlay and its removal.
- `-m pyflakes scripts agent` passed.
- `git diff --check` passed.

**Open.** Live execution of the ending remains to be checked, including the native frame sequence around the two map loads and the return from the bedroom. Full-suite verification was excluded by the live-session brief.

## Reviews
Codex's own reviewing session ran out of usage; two fresh Claude sessions review instead (user instruction, 2026-12-06).

1. Of 8596d812, against the game's scripts: "do not merge as is". **The table above is wrong for `Return01`:** `ResetUI` empties `ActiveScreens` when that map loads (`RoomManager.lua:155-169`, `UIScripts.lua:339-347`), so the rest of Persephone's talk was not reported as open and he would have stood before it until the watchdog, perhaps losing the ending for good. Fixed: the mod reports the dialogue by its drawn backdrop, in that room only; should that fail, he clicks the text box there while the HUD is hidden. Also fixed: 30 s in the Hall without a reunion, then the usual way with the ending's rules still on; 60 s for the narrated exit after later wins. Left: the peaceful Hades goes out as an enemy row with a health share although no bar is drawn; the combat policy never runs there.
2. Of 8596d812, the control flow: "merge after fixes". A Hall without a reunion would have ended the session (fixed as above). Accepted as they are: after one frame with a hidden HUD a refused press in Hades' room costs 60 s instead of 15 s a try; a restart of the agent between the Hall and Hades' bedroom follows the ordinary dialogue rules.

The fixes after both reviews are the lead's: tested, not re-reviewed.

3. Of 8596d812 by Codex, which finished once its usage was back, after the merge: "merge after fixes". A missed reunion (fixed before, see 1 and 2); a restart in the Hall or in Hades' bedroom loses the ending's state, and a refused press on Hades' exit can take the whole allowance (both accepted, see 2).

## Live (live143b and live143c, 31 December 2026)
The whole ending was played, with live143's older mod and one restart. He stopped at the road's end in `E_Story01`: Persephone stood at (9532, 15733), 690 units on, and he only talked to her from within 400. He now walks up to her from the road's end (80c2fe79, tested, not reviewed). In `Return01` the older mod reported no dialogue and the talk still went on. Seen times: `Return01` to `Return06` from about 04:03:46 to 04:08:40 UTC, the reunion 48 s, Hades' bedroom about 50 s. Not seen: the new mod's dialogue sign, and the later wins' narrated exit.

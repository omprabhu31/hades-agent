# 389: the story's ending
Status: IN PROGRESS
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

# 388: the bedroom door that stays shut after a win
Status: DONE (merged; first live visit open)
Owner: Claude (lead); reviews: a fresh Codex session and a Claude session
## Goal
A story event in the House no longer ends a session.
## Context
- live142 stood before the bedroom door for 180 s after its win, until the room watchdog. Persephone's eighth meeting sets `ZagSpecialEventInProgress` (`NPCData.lua:46489`), which shuts that door (`DeathLoopData.lua:2777-2804`) until Zagreus has looked at the portrait in Hades' bedroom (`DeathLoopData.lua:4802-4814`). Achilles unlocks that room in a talk (`NPCData.lua:9347`).
- The walk to the Contractor from Achilles slid along a wall for 25 s and failed; the straight walk to the Broker's stall fails too.
## Change
- `agent/macro/hades_bedroom.py`: from the Hall, hear Achilles out, go to Hades' door and press only when its prompt is drawn; in the room, use the portrait and click its lines away. The way back is the usual walk to the room's exit.
- `scripts/run_agent.py`: a bedroom door that has not opened 15 s after the press starts the errand, at most twice until he is in his own bedroom again; after an errand the door is tried first, and the calls in the Hall are not made a second time.
- `mod/AgentBridge.lua`: `usePrompt` on the House's exits (the drawn prompt), and the portrait's place in Hades' bedroom, only while it is in the picture.
- `agent/macro/house_route.py`: `hall_way`, a small net of points on the Hall's open floor, used for the bedroom door, the Contractor, the Broker and Hades' door.
## Tried in the game (31 December, no agent, `runtime/analysis/388/go.py`)
Achilles talked, Hades' door opened, the portrait was looked at, the way out worked, and the bedroom door opened again. Every stretch of the net was walked, between the stall, Achilles, the Contractor and the bedroom door. The Broker sold two Titan Blood for two Ambrosia. What was walked by hand is the net's points; `hall_way` itself has only been tested offline.
## Reviews
A fresh Codex session (of 4e042daa) and a Claude session, both "merge after fixes". Both found that a flag cleared only by a seen portrait could send him to and fro until the session's end (29 errands in the Claude reviewer's test). Fixed, with the rest: deadlines for the ways through the Hall, no walk or press past an open screen, a guarded wait at the door, the way round the desk to Achilles, the portrait only while in the picture. The fixes are the lead's: tested, not re-reviewed.

Not tried in the game: `enter` from the bedroom door as it now stands, `walk_hall`, and the walk to the middle of Hades' room. The rehearsal used an earlier form of both functions.

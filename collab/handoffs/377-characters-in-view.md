# 377: Characters are known only where he sees them
Status: IN PROGRESS
Owner: Codex
## Goal
In Tartarus, Asphodel and Elysium the agent acts only on characters (story rooms, Thanatos after his contest) that a person could see or has seen, and still finds them and gets out of their rooms.
## Context
- Hard rule 5 of `AGENTS.md`: visible information only. Found by two reviews of 374. `mod/AgentBridge.lua`, `Sections.runCharacters`: only the Temple and the surface (`pictureOnly`) check that a character is in the picture; elsewhere `obs.npcs` holds his place wherever he is.
- After a contest Thanatos teleports up to 2,244 units away (`runtime/analysis/374/report.md`, table of five contests), and the runner walks straight to him. His room stays locked until the hero comes near him.
- Python already has the tests for what is seen: `agent/macro/styx.py` `visible_characters`, `in_picture` (a narrow inset), and `cue_box(None, view)` in `agent/env/lightning.py` (to near the picture's edge), as 374 uses it. In live137 Thanatos was drawn 917 units from the middle of a picture that reaches 1,129: inside the wide box, outside the inset.
- What a person does: remembers where he last saw the character, sees him go, and walks round the room to look for him.
## Wanted
1. How often, in recorded sessions, was a character approached who had not been in the picture yet, by room and distance? (live131 to live136 are enough.)
2. A rule: a character counts from the first look at which he is in the picture (wide box) or has a drawn prompt; then his last seen place is remembered for the visit; a remembered place that comes into the picture without him is dropped.
3. A search when an exit waits on a character nobody has seen or whose place was dropped: known places of the room on its map, nearest first, in reach, bounded in time, under the existing guards and the room watchdog. No hidden position may choose the search's direction.
4. The filter in Python for every reader of `obs.npcs`, and in the mod so that the rows are not sent at all.
5. Replays: story rooms and contests of the recorded sessions still get their approach; the added time.
## Scope
`mod/AgentBridge.lua` (`runCharacters` only), `agent/macro/`, the runner's story and locked-room branch, tests. Not the game, the saves, the installed mod, other handoffs.
## Acceptance criteria
Tests that fail on the old code; `pyflakes scripts agent` clean; no use of an unseen character's place in the policy path; the mod change read-only.
## Report
(owner fills in)

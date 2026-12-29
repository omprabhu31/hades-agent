# 331: a walk that ended beside a bend, and a talk that ended the batch
Status: DONE, merged (reviewed by Codex and Antigravity); live check open
Owner: Claude (lead)
## Goal
A locked story room no longer ends a live batch, and the walk that failed in live129 works.
## Context
live129 stopped after 28 of 105 minutes in C_Story01 (Patroclus, depth 31): "exit still locked after 12 approaches; stopping". He stood at (8149.5, 19885.1), 1,030 units from Patroclus, and the twelve approaches took about two seconds together.
## Cause
The route's first bend was 13.2 units away. Within `WAYPOINT_RADIUS` (15) that counts as reached, so no step was taken. From where he stood a wall covers the next leg (`walk_clear` false; from the bend itself true), so `_planned_walk` dropped the plan, planned the same again and gave up. The goal beside Patroclus and all six ring points around him start with the same two legs.
## Changes
- `agent/macro/driver.py`, `_planned_walk`: when a leg is blocked and the one before it was an ordinary walk, he goes onto that bend (radius 3, at most 1 s) and the leg is checked once more. Not on maps with lava and not for narrow searches, which have their own rules.
- `scripts/run_agent.py`: after `MAX_STORY_APPROACHES` in a story room the escape is given up through the menu (`give_up_run`, at most `MAX_STALL_GIVE_UPS` a session, logged as `talk_give_up`) and the batch goes on. On the Styx route as before.
## Checks
`tests/test_corner_short.py` (the recorded place on the extracted map, and a synthetic corner) and `tests/test_stall_recovery.py::test_a_story_room_that_stays_locked_costs_the_escape_and_not_the_batch` fail without the change.
## Live check
No `talk_give_up` in the next five story rooms of Elysium; any one is looked at.

## Reviews (2026-12-29): both merge after fixes; the fixes by the lead, tested, not re-reviewed
- Codex: a held key could run 55 units past the bend, into a pit, under 60 ms of delay. The step now goes in short checked pulses, and only if the way to the bend is clear (also Antigravity's first point).
- Codex: the door could open between the last look and the give-up. He now looks again after 2 s and goes on if it did.
- Codex: the test of a leg that stays blocked passed without the change; it no longer does.
- Antigravity, on the first version, 525 random walks on 20 maps: 483 arrived with the old code, 520 with the new, none got worse. So the fault was not confined to this room.
- The lead, on the final code (`runtime/analysis/331/sweep.py`, other pairs, a 15 s limit): 320 walks, 131 arrived before and 138 now, none got worse. Most of the others run out of time in the fake world in both versions; not looked into.
- Left: the log line `talk_give_up` is also written when the limit of give-ups then refuses.

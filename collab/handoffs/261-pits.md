# 261: enemies across the pit of a Temple room
Status: IN REVIEW
Owner: Claude (lead)
## Finding
live116, second run, depth 48, D_Mini08 (the last small rooms before Hades): two elite Megagorgons stood on the far side of the pit that cuts the room in two. He threw his four casts, brought both to 41%, and then paced on his own bank until the step limit, and again in the retry, without one swing, one cast or one dash. They took all he had left: 198 HP and both his Death Defiances. Handoff 236 had noted this case as open: the runner crosses that pit with a dash, but only after the fight.
- The planner's own gap dashes (`static_gaps`) have no way over from the entrance in D_Mini08, and `plan` found one in only one direction of the pairs tried in each room.
- Of all Elysium and Temple maps only D_Mini08 falls into banks from its entrance (`260/split.py`; D_Mini10 by hand, its mapped entrance lies in a wall).
- 251 dashes of live116 that ended by themselves: 278 to 320 units (10% and 90%), 353 at the 98th percentile, median 300 (`260/dist.py`).
## The change
`agent/policy/pits.py`, called from `_cross_pit` in `agent/policy/heuristic.py` in the rooms of `styx.PITS`: when he can not cast and every enemy he sees is on another bank, he walks to the nearest place from which a dash of any likely length lands on the target's bank, clear of hazards, and dashes. He walks round hazards. Banks come from the map's free cells. The search goes over his real steps, because he overshoots a nearest point. After 20 decisions a place for the middle lengths is enough; after 60 he leaves it to the old code for as long, in case the map is wrong.
Dodges come first, as before. On his own bank nothing changes.
## Checks
- Real policy on the real maps (`260/sim_pit.py`; he starts anywhere, both rooms, both ways, as drawn and mirrored): 198 of 200 over, median 6 to 11 decisions, most 53; the two others end with him swinging at an enemy 234 units off across the pit; no dash into the pit. Not modelled: enemy attacks.
- Replay of the recorded fight: the first dash after 30 decisions, once his casts are thrown. Recorded: none in 1,800.
- Time of one step: median 0.6 and 2.7 ms, most 42.5 ms.
- Tests: `tests/test_pits.py`; ten changes to the rule each fail one.
## Review (Antigravity: merge after fixes)
Taken and tested, not re-reviewed: a stall noted shortly before turned the dash into a walk (the worst one); the count of tries went on into the next room; mines were left out of the landing check; a hazard on the way was not; an enemy on his own bank just out of view no longer counted; a place to search drew him over; three claims in this file. Not changed: an enemy within 240 units across the pit gets swings, not a crossing (banks are 224 and 168 units apart at the narrowest; whether the sword reaches is open); a hoverer over the pit counts to the nearer bank.
## Live check
Any fight in D_Mini08 or D_Mini10 with enemies across: he is over within 5 s of the last cast. Revert if a dash ends in the pit or he goes back and forth.

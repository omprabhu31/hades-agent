# 261: enemies across the pit of a Temple room
Status: IN REVIEW
Owner: Claude (lead)
## Finding
live116, second run, depth 48, D_Mini08 (a small room of the Temple, two wings before Hades): two elite Megagorgons stood on the far side of the pit that cuts the room in two. His first casts brought both to 41% within 6 s. Then he stayed on his own bank for the rest of the 420 s, retry included: no dash and no swing in 3,915 decisions. They took all he had left: 198 HP and both his Death Defiances. Handoff 236 had noted this case as open: the runner crosses that pit with a dash, but only after the fight.
- 105 presses of cast in all: the first four hit, from 498 to 546 units, the other 101, from 524 to 607 where looked at, did nothing (`260/casts.py`). They came whenever his ammunition was back, so waiting for it to run out is not enough. Distance does not explain the misses: in live114 to live116 casts from 550 units hit about as often (56 of 91) as from 450 (209 of 328; `260/castrange.py`). What stopped them here is open.
- The planner's own gap dashes (`static_gaps`) have no way over from the entrance in D_Mini08, and `plan` found one in only one direction of the pairs tried in each room.
- Of all Elysium and Temple maps only D_Mini08 falls into banks from its entrance (`260/split.py`; D_Mini10 by hand, its mapped entrance lies in a wall).
- 251 dashes of live116 that ended by themselves: 278 to 320 units (10% and 90%), 353 at the 98th percentile, median 300 (`260/dist.py`).
## The change
`agent/policy/pits.py`, called from `_cross_pit` in `agent/policy/heuristic.py` in the rooms of `styx.PITS`: when every enemy is on another bank (casts from within 500 units come first, for 6 s), he walks to the nearest place from which a dash of any likely length lands on the target's bank, clear of hazards, and dashes. He walks round hazards. Banks come from the map's free cells. The search goes over his real steps, because he overshoots a nearest point. After 20 decisions a place for the middle lengths is enough; after 60 he leaves it to the old code for as long, in case the map is wrong.
Dodges come first, as before. On his own bank nothing changes.
## Checks
- Real policy on the real maps (`260/sim_pit.py`; he starts anywhere, both rooms, both ways, as drawn and mirrored): 200 of 200 over, median 6 to 11 decisions, most 53; no dash into the pit. Not modelled: enemy attacks.
- Grok played on from five moments of the recorded fight with the whole policy, the recorded enemies and their shots: over in 1 to 8 decisions, then he walked in and swung; no way back (on the version before the last fixes).
- Time of one step: median 0.6 and 2.7 ms, most 42.5 ms.
- Tests: `tests/test_pits.py`; the changes tried to each rule fail at least one.
## Review (Antigravity: merge after fixes)
Taken and tested, not re-reviewed: a stall noted shortly before turned the dash into a walk (the worst one); the count of tries went on into the next room; mines were left out of the landing check; a hazard on the way was not; an enemy on his own bank just out of view no longer counted; a place to search drew him over; three claims in this file. Not changed: a hoverer over the pit counts to the nearer bank.
Grok (merge after fixes), taken as well: an enemy within sword range across the pit (the banks are 224 and 168 units apart at the narrowest) stopped the crossing; every length of dash from 280 to 350 is checked, not four; the numbers above; tests for both and for casts.
## Live check
Any fight in D_Mini08 or D_Mini10 with enemies across: he is over within 5 s of the last cast. Revert if a dash ends in the pit or he goes back and forth.

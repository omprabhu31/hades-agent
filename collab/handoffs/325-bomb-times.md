# 325: the Pests' bombs, their time lost on the way
Status: merged 29 December 2026 (the live check is open)
Owner: Claude (lead)

## Goal
Fewer hits by the armoured Pests' bombs (25 HP each), which he sees coming by their ring (306).

## Finding (live127, D_Combat02 at depth 43: 212 HP lost, 92 of them to four of 13 bombs)
- 2369.9 s, two throws he saw, 50 HP: he knew both landing times until 2370.6. Then each became a bomb of unknown time. His clock counts whole frames of 0.05 s, the ring's age the game's own time; the two came 0.03 s apart (`STEADY`) after half a second, and the ring no longer passed for the same one.
- 2343.2 s, a Pest 2,000 units off, 25 HP: flights of 2.72 to 2.86 s, but rows were passed on only up to 2.6 s and an unseen throw was awaited for 2.1 s. The ring was still on the floor; he walked back in 0.1 s before the bomb.
- 2362.9 s, 17 HP: he dashed out of a Snakestone's beam into the ring of a bomb due 0.6 s later. `_out_of_fans` knew nothing of bombs, and `_out_of_marks` leaves a dash alone.

- D_Combat03 at depth 55 (the end of live127's first attempt, 156 HP lost, 125 to five of 13 bombs, most with a time he knew; `why.py`): he went only when it was just enough by the reckoning, and then his way bent (2769 s); the dash that was to carry him through one was followed by a swing, which ends its protection (311); six units outside the ring a walk out of another attack took him back 0.16 s before the bomb (2771.7 s); a dash out of a rat's blow took him under three (2762.9 s).

## Change
- `agent/policy/pest_bombs.py`: a ring is the same one if its place is and its time of throwing moved by less than 0.09 s since the last look (a pair's two are 0.2 s apart); its age then corrects the bomb's times at every look. `LATEST` 2.9 s.
- `agent/env/lightning.py`: the ring's row is passed on up to 3.2 s; the bridge ends it when the bomb lands. Only rings drawn and in the picture, as before (hard rule 5).
- `agent/policy/heuristic.py`: the bombs are observed before `_out_of_fans`, which counts one as 12 burns of a beam (25 HP).
- He leaves a ring with 0.2 s to spare (`_BOMB_EARLY`): a way that is only just in time counts half a bomb. For stepping in it counts 0.1 s after the reckoned landing too.
- A walk out of another attack no longer goes under a bomb if there is a way that costs neither (`over` 1, was 2).
- After a dash through a mark or a bomb no weapon for 0.25 s, as in 311 (also against Theseus' Wrath, 274).
- `_safe_dash`: of its safe headings rather one that does not land where a bomb comes down within 0.75 s of the order.

Open: dashes that other rules choose without `_safe_dash` (the one at 2762.9 s) still know nothing of bombs.

## Check on recordings
`runtime/analysis/325/times.py`, the policy replayed over live127's D_Combat02 and D_Combat03, 26 bombs, half a second before each lands:

| | before | after |
|---|---:|---:|
| landing time known (error 0.09 s at most) | 8 | 14 |
| time open | 18 | 12 |
| still held at the last look before the landing | 23 | 26 |

Measured to the last row of each ring, not to the projectile's own end (one of the 26 ended 0.14 s before its last row, see the reviews). The 12 left are throws he did not see. What it saves in HP cannot be told from a replay.

## Live check
`runtime/analysis/306/known.py LIVE`: bombs that hit him; the count of 306 starts again (base 20 of 69; live127 before this change is given in STATUS). Pass at 3 of 20 or fewer.

## Reviews
Codex, of 5356b34e and b417d573: do not merge as they stand. Fixed by the lead: the bridge took the wrong row away when the first of a pair from 2,000 units off ended nearer to the other's marker (its slack is 90 units now, was 40, and the time decides as before); a dash another rule chose that meets a bomb under way holds the weapons back too; bombs of the last room turned a dash on the first look; a row missing for one look ended a bomb whose time he knew; the beams' search asked for bombs only up to the end of the fan. Not done: matching a pair on one spot by a common shift of the clock (needs a look over 0.4 s with the clock 0.09 s off). Its replay: `LATEST` alone changes 8 walks and no button in 1,363 looks; 4 swings fewer in two rooms; `_out_of_marks` p95 9.7 to 12.5 ms.

Claude, of b417d573: merge after fixes. Reproduced the table. In the model of 306 (D_Combat03, two Pests, 16 fights a row; a press ends a dash's protection) HP lost a fight 57.8 before and 1.6 after (Pests near), 54.7 and 9.4, 82.8 and 12.5 (far); bombs that hit 125 of 757 and 15 of 919; the far fights last about a fifth longer. No other enemy is modelled. 128 of 2,684 recorded decisions change; 15 weapon presses fewer, all inside a ring. Theseus' Wrath: the same actions in live117. Fixed by the lead: with `over` 1 one bomb also outweighed a heading that leads into another attack (its price is 2 again); tests for the real call, the beams' weight and the hold. A dash chosen in `_out_of_fans` was already covered since Codex's review. Left: `_safe_dash` counts a bomb a little past its time (2 of 2,684 decisions differ).

Antigravity, of 5356b34e (it ran out of usage and reported after the merge): no blocking fault. Over nine rooms of live126 and live127 (51 bombs) the landing time is known for 30 (21 before) and held to the end for 50 of 50 (47 before); rule 5 clean. Taken: a test that the fans know of a ring from the same look. Left: when standing still costs as little as a walk, `_out_of_fans` stands still (older than 325, no HP in it); a bomb outweighs up to 0.16 s in a fresh puddle (no case in the replays; look at rooms with both in the live check).

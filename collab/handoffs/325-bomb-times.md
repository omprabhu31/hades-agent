# 325: the Pests' bombs, their time lost on the way
Status: IN REVIEW
Owner: Claude (lead)

## Goal
Fewer hits by the armoured Pests' bombs (25 HP each), which he sees coming by their ring (306).

## Finding (live127, D_Combat02 at depth 43: 212 HP lost, 92 of them to four of 13 bombs)
- 2369.9 s, two throws he saw, 50 HP: he knew both landing times until 2370.6. Then each became a bomb of unknown time. His clock counts whole frames of 0.05 s, the ring's age the game's own time; the two came 0.03 s apart (`STEADY`) after half a second, and the ring no longer passed for the same one.
- 2343.2 s, a Pest 2,000 units off, 25 HP: flights of 2.72 to 2.86 s, but rows were passed on only up to 2.6 s and an unseen throw was awaited for 2.1 s. The ring was still on the floor; he walked back in 0.1 s before the bomb.
- 2362.9 s, 17 HP: he dashed out of a Snakestone's beam into the ring of a bomb due 0.6 s later. `_out_of_fans` knew nothing of bombs, and `_out_of_marks` leaves a dash alone.

## Change
- `agent/policy/pest_bombs.py`: a ring is the same one if its place is and its time of throwing moved by less than 0.09 s since the last look (a pair's two are 0.2 s apart); its age then corrects the bomb's times at every look. `LATEST` 2.9 s.
- `agent/env/lightning.py`: the ring's row is passed on up to 3.2 s; the bridge ends it when the bomb lands. Only rings drawn and in the picture, as before (hard rule 5).
- `agent/policy/heuristic.py`: the bombs are observed before `_out_of_fans`, which counts one as 12 burns of a beam (25 HP).

## Check on recordings
`runtime/analysis/325/times.py`, the policy replayed over live127's D_Combat02 and D_Combat03, 26 bombs, half a second before each lands:

| | before | after |
|---|---:|---:|
| landing time known (error 0.09 s at most) | 8 | 14 |
| time open | 18 | 12 |
| still held at the last look before the landing | 23 | 26 |

The 12 left are throws he did not see. What it saves in HP cannot be told from a replay.

## Live check
`runtime/analysis/306/known.py LIVE`: bombs that hit him; the count of 306 starts again (base 20 of 69; live127 before this change is given in STATUS). Pass at 3 of 20 or fewer.

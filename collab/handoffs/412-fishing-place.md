# 412: a place to fish from
Status: DONE, reviewed by a fresh Codex and a fresh Claude session; live check open
Owner: Claude lead
## Goal
He walks to floor beside a fishing spot and casts from there.
## Context
- live152 met the first spot since the rod was bought (A_Combat03, depth 12, 19:12:56 UTC). `fish` ended after 0.18 s with `prompt_unavailable`, without a step.
- Cause: it planned a walk to the spot itself. `RoomGrid.plan` and `arrived` ask for a clear line from the end of the walk to the goal, and a spot lies out over the edge behind a rail. Of 233 free places within 290 units of this one, none had such a line (`runtime/analysis/412/spot2.py`), so no radius would have helped.
- The game takes the press from up to 300 units (`Gameplay.sjson`, `FishingPoint`, `Interact.Distance`).
## Change
`agent/macro/fishing.py`: `_places` picks up to three free places within 280 units of the spot, the nearest first and 100 apart, with the map's clearance, live traps and lava checked, and each with a way on foot from where he stands (searched for at most a second). `fish` walks to them in turn, on foot only, and stops as soon as the game draws the prompt. The six seconds for the walk hold for all of them together. A row `places` in `fishing.jsonl` names them.
## Checks
- `tests/test_fishing.py`: 27 passed (no way to the spot itself, floor beside it, the next place when one fails, floor he cannot get to, live traps, mirrored map, lava, out of reach, no map, no pose); nine planted faults, seven caught at once; the two single ones not caught (traps, lava) are checked twice in the code, and caught with both checks gone; pyflakes clean.
- On the recorded frame and the real map: (7998, 8914), (8098, 8934) and (7898, 8914), each one straight leg from where he stood (`runtime/analysis/412/real.py`).
- Not tried in the game.
## Live check
At the next spot `fishing.jsonl` has `reached`; its first `reel` row is checked against the clip (405).
Revert if he is hit or held in a room because of it.
## Review
Codex: merge after fixes. Claude: merge. Both: places could lie on floor he cannot walk to (in Claude's sample of fishing points on 13 maps, four had none of three with a way to a door): each place now needs a way. Codex: no case of a later place that succeeds: added; no pose at the start: no search. Left as it is: frames without his place in the middle of the walk hold it for up to 6 s, without a cast. Claude: six seconds may be short for a long way round; look if `places` is followed by `prompt_unavailable` after about 6 s. The fixes are the lead's, tested, not re-reviewed.

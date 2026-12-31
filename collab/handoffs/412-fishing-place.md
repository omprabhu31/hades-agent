# 412: a place to fish from
Status: IN REVIEW
Owner: Claude lead
## Goal
He walks to floor beside a fishing spot and casts from there.
## Context
- live152 met the first spot since the rod was bought (A_Combat03, depth 12, 19:12:56 UTC). `fish` ended after 0.18 s with `prompt_unavailable`, without a step.
- Cause: it planned a walk to the spot itself. `RoomGrid.plan` and `arrived` ask for a clear line from the end of the walk to the goal, and a spot lies out over the edge behind a rail. Of 233 free places within 290 units of this one, none had such a line (`runtime/analysis/412/spot2.py`), so no radius would have helped.
- The game takes the press from up to 300 units (`Gameplay.sjson`, `FishingPoint`, `Interact.Distance`).
## Change
`agent/macro/fishing.py`: `_places` picks up to three free places within 280 units of the spot, the nearest first and 100 apart, with the map's clearance, live traps and lava checked. `fish` walks to them in turn, on foot only, and stops as soon as the game draws the prompt. The six seconds for the walk hold for all of them together. A row `places` in `fishing.jsonl` names them.
## Checks
- `tests/test_fishing.py`: 24 passed (floor beside the spot, the next place when one fails, mirrored map, lava, out of reach, no map); pyflakes clean.
- On the recorded frame and the real map: (7998, 8914), (8098, 8934) and (7898, 8914), each one straight leg from where he stood (`runtime/analysis/412/real.py`).
- Not tried in the game.
## Live check
At the next spot `fishing.jsonl` has `reached`; its first `reel` row is checked against the clip (405).
Revert if he is hit or held in a room because of it.

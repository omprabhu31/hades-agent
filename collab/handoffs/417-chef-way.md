# 417: the way to the House's chef
Status: DONE (reviewed by a fresh Codex and a fresh Claude session; live check open)
Owner: Claude (lead)

## Why
live156 caught two fish, and the visit after it ended `chef_unreachable`: he paced at about (2911, 5089) in the Great Hall until the time was up. The chef stands in the lounge at (3409.5, 5844.2). The Hall's net of known points (`house_route.py`) ends before the lounge, and the straight line from there crosses a wall, tables and the counter. Nobody has walked to the chef yet.

## What
- `agent/macro/fishing.py`, `turn_in_fish`: the Hall's net to the lounge's entrance, then five points of its own, each walked to within 30 units: (4740, 5390), (4120, 5120), (3720, 5320), (3590, 5440), (3460, 5680), then towards the chef until his prompt is drawn. Any prompt on the way ends the walk. 40 s in place of 25 s.
- New `lounge_way_out(obs)`: the points from where he stands in the lounge back to the entrance; none anywhere else in the House. New `leave_lounge`: waits up to 5 s for the tally, then walks them, 10 s in all.
- `scripts/run_agent.py` calls it before any other errand of the Hall, at most three times a visit, once no dialogue is open. So he also gets out after an interruption, a blocked leg or a dialogue. Row `lounge` in `house.jsonl`: `left` or `still_inside`.
- The points are not added to the shared net: `walk_hall` takes a point as reached from 150 units away, which would cut the corners at the lounge's door, a table and the counter.

## Where the points come from
The game's own map of the Hall (static scenery a player sees; `runtime/analysis/416/`: `chefway.py`, `chefseg.py`, map in `geo/`), without the outlines his recorded steps cross and without `HouseDais01`. The author's pattern for those steps found only 8 places; the Claude reviewer read all 2,489 of live155 and live156 and came to the same outlines (`runtime/analysis/417/review-claude/real.py`). Straight legs are clear at 24 units. He walks in eight directions and bows off the line: simulated, the way back from the counter touched the fish basket, hence the fourth point (by the reviewer: 41 units or more on the way back there, 14 or more on the way in). One stretch, booth to tables, still touches a cushion from two of nine starts. Not tried in the game.

## Reviews
Codex and Claude (fresh sessions) on 62f7536f: merge after fixes.
- Both: an interruption, blocked leg or open dialogue could leave him in the lounge for good, which can end a batch. Fixed: the way out goes by his position and belongs to the caller.
- Codex: he could start back while the tally ran; a prompt halfway sent him farther in first. Fixed.
- Claude: the basket (fourth point); `walk_to` asks `abort` only between two held keys, so a walk could go on into a dialogue: here `until` ends it too; `walk_to` itself is unchanged. More tests for the ways out.
The fixes are tested, not reviewed again.

## Checks
`tests/test_fishing.py`: 38 passed; pyflakes clean; twelve planted faults (`runtime/analysis/417/mutate.py`), all caught. The call in `run_agent.py` has no test of its own.

## Live check
`chef` rows of `house.jsonl` in the next visit with a fish: `turned_in`, then `lounge` `left`. If `chef_unreachable` again, look where he stopped. Revert if he stays in the lounge (`still_inside` three times in a visit).

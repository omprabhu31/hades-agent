# 417: the way to the House's chef
Status: REVIEW
Owner: Claude (lead)

## Why
live156 caught two fish, and the visit after it ended `chef_unreachable`: he paced at about (2911, 5089) in the Great Hall until the time was up. The chef stands in the lounge at (3409.5, 5844.2). The Hall's net of known points (`house_route.py`) ends before the lounge, and the straight line from there crosses a wall, tables and the counter. Nobody has walked to the chef yet.

## What
`agent/macro/fishing.py`, `turn_in_fish`:
- The Hall's net to the lounge's entrance, then four points of its own, each walked to within 30 units: (4740, 5390), (4120, 5120), (3720, 5320), (3460, 5680), then towards the chef until his prompt is drawn. Any prompt on the way ends the walk.
- Afterwards, whatever happened at the counter, he walks back by the points he has passed (10 s at most), because no other walk knows the way out of the lounge. An interruption (`InputStopped`) goes straight up without this walk.
- 40 s in place of 25 s. The way back comes on top, so a visit's deadline can be passed by up to 10 s.
- The points are not added to the shared net: `walk_hall` takes a point as reached from 150 units away, which would cut the corners at the lounge's door, a table and the counter.

## Where the points come from
The game's own map of the Hall (static scenery a player sees; `runtime/analysis/416/`: `chefway.py`, `chefseg.py`, map in `geo/`), without the outlines his own recorded steps disprove and without `HouseDais01`. Each leg is clear at 24 units; at 40 only a cushion near the booth is close. The last point is 172 units from the chef. Not tried in the game.

## Checks
`tests/test_fishing.py`: 30 passed; pyflakes clean; seven planted faults (`runtime/analysis/417/mutate.py`), all caught.

## Live check
`chef` rows of `house.jsonl` in the next visit with a fish: `turned_in`. If `chef_unreachable` again, look where he stopped. Revert if he is left behind in the lounge and the visit stalls.

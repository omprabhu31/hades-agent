# 420: round Dusa on the way to the chef
Status: IN REVIEW
Owner: Claude (lead)

## Why
live158 caught a fish and tried 417's way: `chef_unreachable`, then `lounge` `left`. Dusa hovers at (3714, 5309), on the third point, (3720, 5320). He came as far as (3665, 5280), past her, and turned back to the point below her. In live155 to live158 she was in the lounge on all ten visits, nine times on that spot and once at (4312, 5336), so the chef can't be reached with 417 alone.

## What
`agent/macro/fishing.py`: the third point is no longer walked to. `_pass_booth` goes round it, in and out: by the bar's side first ((3690, 5235), (3640, 5265), (3585, 5310)), and if a leg fails, a step back and past the stools ((3870, 5270), (3850, 5340), (3770, 5385), (3650, 5400)). 3 s a leg. `lounge_way_out` leaves the point out when he stands on the tables' side of it already. Way out 25 s in place of 10 s.

No character's place is read: both sides are fixed points, as good without her.

## Evidence
- At nine places where she held him, |dx| + 2|dy| from her is 103 to 108 (`runtime/analysis/420/slide.py`; steps from `steps.py`). Every leg keeps more than 125.
- He stood at (3669, 5232) and (3665, 5280), so the fireplace's outline in the map doesn't stop him there.
- Not known: whether the bar's shelf (outline to (3578, 5331)) or the stool at (3797, 5340) stops him. Hence two sides.
- Talking to her would not surely clear the way: the game's `DusaExit` only plays an animation and switches off her prompt.

## Checks
`tests/test_fishing.py`: 43 passed; pyflakes clean; ten planted faults (`runtime/analysis/420/mutate.py`), all caught.

## Live check
The next visit with a fish: `chef` `turned_in`, then `lounge` `left`. If `chef_unreachable` again: which side failed, and where. Revert if `still_inside` three times in a visit.

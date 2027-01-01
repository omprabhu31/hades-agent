# 420: round Dusa on the way to the chef
Status: DONE (reviewed by a fresh Codex and a fresh Claude session; live check open)
Owner: Claude (lead)

## Why
live158 caught a fish and tried 417's way: `chef_unreachable`, then `lounge` `left`. Dusa hovers at (3714, 5309), on the third point, (3720, 5320). He came as far as (3665, 5280), past her, and turned back to the point below her. In live155 to live158 she was in the lounge on all ten visits, nine times on that spot and once at (4312, 5336), so the chef can't be reached with 417 alone.

## What
`agent/macro/fishing.py`: the third point is no longer walked to. `_pass_booth` goes round it, in and out: by the bar's side first ((3690, 5235), (3640, 5265), (3585, 5310)), and if a leg fails, a step back and past the stools ((3870, 5270), (3850, 5340), (3770, 5385), (3650, 5400)). 3 s a leg; a side counts as open only once its last leg, up to the next point of the way, is walked; before the other side he goes back by the points he came by. `lounge_way_out`: before the counter he goes back by the side he stands on, behind it by either. Way out 25 s in place of 10 s, the wait for the tally still 5 s.

No character's place is read: both sides are fixed points, as good without her.

## Evidence
- At nine places where she held him, |dx| + 2|dy| from her is 103 to 108 (`runtime/analysis/420/slide.py`; steps from `steps.py`). Every leg keeps more than 125.
- He stood at (3669, 5232) and (3665, 5280), so the fireplace's outline in the map doesn't stop him there.
- Not known: whether the bar's shelf (outline to (3578, 5331)), the stool at (3797, 5340) or the cup at (3800, 5391) stops him. Hence two sides; the stools' side is shut if the cup is solid.
- Talking to her would not surely clear the way: the game's `DusaExit` only plays an animation and switches off her prompt.

## Reviews
On 82c42a0b. Codex: merge after fixes. Claude: merge, with small follow-ups; it ran the real `walk_to` against the map's outlines (`runtime/analysis/420/review-claude/sim.py`): the bar's side works in and out in all 20 pairs of runs, in 4.7 to 5.0 s and 3.8 to 4.1 s.
- Codex: the way out from a point beside the booth led through Dusa or the table; a side was called open before its last leg. Both fixed.
- Both: the wait for the tally had grown from 5 to 12.5 s with the way out. Fixed.
- Claude: the cup; no test held the new times or the stop after the step back. Tests added.
- Not taken (Codex): an interruption while he leaves uses up one of three tries.
The fixes are tested, not reviewed again. Of the 121 starting places of the reviewer's simulation (`420/again.py`), 99 lead out within three tries; the other 22 lie on the bar's far side, over 250 units from any walk of his, where no way is given, as before.

## Checks
`tests/test_fishing.py`: 47 passed; pyflakes clean; 17 planted faults (`runtime/analysis/420/mutate.py`), all caught.

## Live check
The next visit with a fish: `chef` `turned_in`, then `lounge` `left`. If `chef_unreachable` again: which side failed, and where. Revert if `still_inside` three times in a visit.

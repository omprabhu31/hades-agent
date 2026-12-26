# 270: The return of Theseus' spear
Status: IN REVIEW
Owner: Claude (lead)

## Goal
After Theseus' throw Zagreus stays off its line until the spear is back.

## Context
- `TheseusSpearThrowReturn` hit him 6 times in live116 and live117 (114 HP). In all six the lodged spear was not exported, because it lay out of the picture; in the 19 throws where it was, the return never hit. (`runtime/analysis/268/ret.py`)
- He stepped off the line for the throw and walked back onto it before the return. The lane for the return (`_stadium_spear_lane`) needs Theseus in the picture at the throw and at the catch. In these six he was out of it at one of the two.
- Measured over 45 throws (`268/line.py`): the return comes 0.26 to 0.63 s after the throw. The line from Theseus' last seen place through the middle of the hero's last step before the marker went gives the hero's distance to the spear's real line within 26 units in nine of ten throws (median 11, most 84), also when Theseus had been out of the picture for up to 9.5 s. It never put him outside the lane when he was in it; with his place at the decision after the throw it did once (`270/err.py`).

## Change
- `HeuristicPolicy._theseus_lines`: when the marker on the hero goes, the line of the throw is kept as a lane for 0.85 s (`_spear_back`). An aim of under 0.9 s was broken off and leaves none (the shortest of 45 lasted 1.08 s). The marker is looked at once in a decision (`_watch_the_aim`), before the threats are weighed.
- `_stadium_threats`: that lane counts while the ordinary spear rule has none. He walks out of it and does not enter it; it does not call for the dash.
- Only what he saw: the marker on himself, and Theseus' last place in the picture.

## Acceptance criteria
- `268/dbg.py LIVE T..` at the six returns: no step back into the line.
- Tests, whole suite, pyflakes; two reviews. Based on 269.

## Report
- At all six returns he now holds or moves on instead of walking back in (open loop: he starts each decision from where the old policy had taken him).
- Changed decisions in the two fights: 58 of 1,571 (live116) and 271 of 1,959 (live117), `268/count.py`. With 0.75 s it was 90 in live117. From 0.80 s on one decision turns the way round which he circles, and in a replay that difference stays for the rest of the fight (`270/when.py`), so most of the 271 are no answer to the spear. In live116 seven of the changes are new swings.
- The spear's outward flight still hits: 5 times in 45 throws. Not part of this.

## Reviews
Antigravity (`2507a465`): merge after fixes. Fixed by the lead:
- The line was set after the threats of the same decision had been weighed: one decision late at all 45 throws.
- The line's error was larger at the policy's own decisions than the handoff said (up to 82). Hence the middle of his last step.
- The lane depended on Theseus' row, or on his having been seen to throw before.
- Broken-off aims.

Not changed: the lane stays for its whole 0.85 s after an early catch (5 decisions in the two sessions).

Claude (`2507a465`): merge. Fixed: the same middle of his last step, and 0.85 s for 0.75 (the latest return started 0.61 s after the lane was set and flies up to 0.2 s). Noted: the lane also counts for the Calls. A shield Call may answer it when he stands in it, which neither fight had; without one he walks out before he presses a Call. In its own closed loop, without walls, he is within 85 units of the spear's line in 2 of 45 returns, with the old policy in 17.

# 270: The return of Theseus' spear
Status: IN REVIEW
Owner: Claude (lead)

## Goal
After Theseus' throw Zagreus stays off its line until the spear is back.

## Context
- `TheseusSpearThrowReturn` hit him 6 times in live116 and live117 (114 HP). In all six the lodged spear was not exported, because it lay out of the picture; in the 19 throws where it was, the return never hit. (`runtime/analysis/268/ret.py`)
- He stepped off the line for the throw and walked back onto it before the return. The lane for the return (`_stadium_spear_lane`) needs Theseus in the picture at the throw and at the catch. In these six he was out of it at one of the two.
- Measured over 45 throws (`268/line.py`): the return comes 0.26 to 0.63 s after the throw. A line from Theseus' last seen place through the hero at the throw gives the hero's distance to the spear's real line within 40 units, usually within 20, also when Theseus had been out of the picture for up to 9.5 s.

## Change
- `HeuristicPolicy._theseus_lines`: when the marker on the hero goes, the line of the throw is kept as a lane for 0.75 s (`_spear_back`).
- `_stadium_threats`: that lane counts while the ordinary spear rule has none. He walks out of it and does not enter it; it does not call for the dash.
- Only what he saw: the marker on himself, and Theseus' last place in the picture.

## Acceptance criteria
- `268/dbg.py LIVE T..` at the six returns: no step back into the line.
- Tests, whole suite, pyflakes; two reviews. Based on 269.

## Report
- At all six returns he now holds or moves on instead of walking back in (open loop: he starts each decision from where the old policy had taken him).
- Changed decisions in the two fights: 46 of 1,571 (live116) and 87 of 1,959 (live117), `268/count.py`. In live116 eight of them are new swings.
- The spear's outward flight still hits: 5 times in 45 throws. Not part of this.

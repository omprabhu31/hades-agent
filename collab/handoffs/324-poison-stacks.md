# 324: he stands in the rats' puddles while poisoned, and the poison stacks
Status: IN PROGRESS
Owner: Antigravity

## Goal
The poison of the Rat Thugs (`RatThug`, `RatThugElite`, `RatPoisonShake`) costs clearly less HP in the Temple of Styx, so that he reaches Hades with more left. In live126 it took 320 HP of one attempt, which came to Hades with 16 HP before the last healing and died there.

## Context
- live126 D_Mini08 (depth 54), 125 HP in 3.4 s (`runtime/analysis/322/poison.py live126 D_Mini08 54`, seconds from the start of the visit): poisoned at 12.4; he stands at (7646, 8413) from 12.6 to 13.2 and at (7689, 8413) from 14.0 to 14.4, both times without a move or with none that takes effect, and once more at (7792, 8230) from 15.3 to 15.5. The loss grows from about 5 HP a second at 13 s to about 35 at 16.5 s. So the stacks (`MaxStacks = 10`, `StyxPoison`) are what costs, not the one dose of 1 HP every 0.13 s that 309 reckoned with. Not known: at which of these times he was in a puddle, how many stacks he had, why he stood.
- Other spells of live126: D_Combat06 82 HP in 5.1 s, D_Mini07 40 HP in 5.3 s and 26 HP in 1.6 s, and four of 9 to 19 HP.
- History: 279 (`agent/policy/puddles.py`: keeps him out of the puddles), 280 (gas traps), 309 (dropped: its change no longer clearly paid once it was safe for his dodges), 312 (a cure pool is known only as he last saw it).

## Questions
1. For all spells of live118 to live121, live123, live125, live126: HP a second against the time spent in puddles while already poisoned (stacks by the game's data), and what he was doing in each stand in a puddle: no way out found, a swing or cast on purpose, walking pose not taking effect, puddle unknown to the policy, a dodge.
2. What share of the HP would go if he never took a second stack? If he went to the cure pool at once?

## Scope
`agent/policy/puddles.py`, `agent/policy/heuristic.py`, tests, this file.

## Acceptance criteria
- The answers above with counts. A change only for a cause the counts support, as small as it can be, in paired made-up fights with fresh seeds (HP, seconds, standard errors). "Nothing pays" is a good result too.
- Hard rule 5: only what is on screen. No puddle he could not have seen being made or see now.
- Tests that fail without the change; pyflakes clean; no slower a decision than now by more than 2 ms at the 99th percentile.
- A live check with base, pass and revert bars, and a script for it.

## Report

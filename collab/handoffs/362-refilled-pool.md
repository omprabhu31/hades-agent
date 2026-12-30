# 362: a cure pool out of view fills up again
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Goal
Poisoned in the Styx, he goes to a pool that must be full again instead of standing still.
## Finding
In live133 (D_Combat02, 6021.23 to 6022.57) he stood poisoned 1,071 units from a pool he had used at 6017.7. It was full again at 6020.8, but out of view, and the policy held it as used up until it saw it full (found by the read-out of live133's checks).
A pool fills in 3 s, always (`CooldownDuration`, ObstacleData.lua; 2.96 to 3.02 s in the six cases of live132 and live133). Anyone who has used one twice knows that.
## Change (`agent/policy/heuristic.py`)
`_pools_spent` holds since when he knows a pool as used up, which is no earlier than it was emptied. After 3.05 s (`_POOL_REFILL`) it counts as full. While he sees it empty it stays so. Nothing the bridge says of a pool out of view is used.
## Check
- `tests/test_puddles.py`: 69 passed, 1 of them new; 442 in four other files with pools passed.
- Replay of the rooms of the Styx: live133 12 of 2,123 decisions change, all in that stand: he sets off at 6021.13 instead of 6022.67. live130 0 of 5,472.
## Live check
Rare (one stand in live133, none in live130), so no hit rate: any case where he walks to a pool he then finds empty counts against it; two revert it.
## Reviews
Antigravity: merge. A Claude session (`runtime/analysis/362/review-claude/`): merge. Over 2,999 windows in the Styx of live132 and live133 his own clock reached 3.05 s after 2.93 s of the game's at the earliest, so a pool counts as full at most about one decision too soon. Left as it is: a pool seen empty just after 3.05 s starts the wait anew.

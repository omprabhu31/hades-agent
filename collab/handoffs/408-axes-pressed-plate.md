# 408: to a cure pool past axes whose plate somebody stands on
Status: IN PROGRESS
Owner: Codex (implementation), Claude (lead)
## Goal
Poisoned, he reaches a full cure pool in the Styx's axe rooms also while a brute stands about on their plate, and is not hit by the axes for it.
## What happened
live149, second attempt, D_Combat02 (depth 44): 261 HP lost to an elite brute's poison, left with 20. In the costliest spell (114 HP in 7 s) a full pool was 600 to 900 units off all the time. `runtime/analysis/397/noway.py live149 D_Combat02` shows why he did not go: `_way_to_pool` found no way, and it was the trap zones alone that shut it (without them a way of about 500 to 800 units; puddles did not matter). `walkgraph._axes_rest` was false: somebody stood within 110 of the plate, or an axe had swung in the last 2 s, so each of the twelve axes had its circle of 160.
The same gap was seen in live123 (44 HP) and live126 (82 HP) and left alone (309, 324), as an axe takes 30 HP.
## What may be wrong with the rule
- In that visit somebody stood at a plate in 333 of 2,054 looks, but the axes swung only four times in 108 s (`runtime/analysis/397/axes.py`, 7.3, 38.0, 61.9 and 81.5 s). So a plate seems to set them off once when it is stepped on, and not again until everybody has left it (`AIResetDistance = 110`, EnemyData.lua:26335-26365; plate 0.2 s, axe 0.3 s before the blow, plate cooldown 2.0 s).
- If so, the danger is about 0.5 s after somebody steps on, and the time just after a swing is the safest of all, while the rule now treats it as the most dangerous.
This is the lead's reading of one visit, to be tested, not assumed.
## Wanted
1. Measure over every recorded visit to a Styx room with an `AxeTrapTrigger` (logs up to live149; older ones are `.zst`, see AGENTS and handoff 250): each swing, the time since somebody stepped on the plate, whether anyone had stood there since the last swing, gaps between swings, and swings that nobody seen explains (somebody out of the picture). How often is a swing not preceded, within about 0.7 s, by a step onto the plate that he could see? Hits of him by an axe, and where he stood.
2. Only if that bears it out: the axes also count as at rest while whoever is on the plate has been there longer than the wind-up (with a margin from the data), and after a swing until it can come again. What needs memory (how long somebody has stood there) must reach both callers that matter, the policy's way to a pool and the guards that turn his steps (the navigator), and must give them the same answer. The plates keep their circle. Rooms whose axes swing by themselves stay as they are.
3. Tests; a replay of the recorded poison spells in axe rooms: with a way before and after, and changed orders in the looks where he is not poisoned (there should be few, or a reason).
4. Live check with pass and revert marks.
## Hard rules
Visible information only: feet and swings count only as drawn in the picture; nobody unseen may be used, also not that somebody unseen presses a plate. If a plate is out of the picture its state is unknown and the axes are not at rest on its account (state how it is today and keep it).
## Scope
`agent/macro/walkgraph.py`, `agent/policy/`, tests, this handoff's Report. Not `mod/`, `scripts/`, STATUS, LOG, README, AGENTS. "No change, and here is why" is a full result.
## Report

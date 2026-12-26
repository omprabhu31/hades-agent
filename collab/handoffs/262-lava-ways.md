# 262: the way over the lava when the route search has given up
Status: IN PROGRESS
Owner: Codex (implementation), Claude (lead)
## Goal
In Asphodel he always finds the way to an enemy on another island when the room's map has one, also after minutes of dodging.
## Finding (lead)
live116, third run, B_Combat05 at depth 22: entered on 32 HP, at 100 again after 25 s, then lost it all to elite Wave-Makers in 185 s. For most of the last 100 s the only one left stood 800 to 1,400 units west of him on the next island (for the last 44 s with a third of its health left); he paced to and fro on his own (x 4680 to 5040, y 7400 to 7960) and died.
- Open-loop replay (`PYTHONPATH=. python runtime/analysis/203/rep2.py live116 B_Combat05 22`): the approach's 170 ordinary slices were spent after 100 s. After that `no_route` holds in most decisions, wider searches come and go (126 to 169 slices spent), and nearly every decision is a reflex.
- The way was simple and it found it once: walk to (4647, 7837), dash left, land at (4347, 7837). The enemy moved and a dodge came, and it was dropped again.
- live107, live108 and live113 (307 s, 61 hits) had long stands in the same kind of rooms (handoffs 203, 206, 207, 239).
## Idea (a better one is welcome, with evidence)
Which islands a dash joins, and from where, does not change during a visit: it depends on the map only. `agent/policy/pits.py` (261) already plans such a crossing without any state or budget: banks, takeoffs from which every likely landing (280 to 350 units) is safe, and a search over his real 54-unit steps to one of them, decided anew each decision, so that a dodge costs nothing. Do the same for lava islands (`RoomGrid.dry_ground` gives them), over more than one crossing where needed, as a fallback when the ordinary approach has no route and nothing has been hurt for some seconds. Casts and enemies in reach on his own island come first.
## Hard limits
- Never plan a landing or a walk in lava or in a hazard on screen (splashes, waves he can see); keep the clearances of `agent/env/navigation.py` for lava. A dash into lava is worse than a few seconds of waiting.
- Only what is on the screen: an enemy out of the picture counts at its last seen place, as the policy's rows already do.
- Ordinary play where the approach has a route must not change.
- The time for a decision stays under 20 ms at the 95th percentile (cache per map).
## Scope
`agent/policy/pits.py` or a new module beside it, `agent/policy/heuristic.py`, new tests, this file. Not: `agent/env/navigation.py` search budgets, the mod, scripts, other records.
## Acceptance
1. From recorded poses of him and the enemy (live116 B_Combat05 depth 22, 100 s to the end) the closed-loop model reaches the enemy's island in nearly all runs; compare with the base in `runtime/analysis/203/sim.py` (read its options in handoff 207: `MOVE=1 LAG=.15 CROSS=1 SPENT=1`), also on live107 B_Combat07, live108 B_Combat05 and B_Combat07. No dash or step into lava in any run. The landings of the model must vary between 278 and 353 units.
2. All of Asphodel's room maps: every pair of islands that a dash joins is found; list the pairs of large islands without a way.
3. Tests for each rule; the suite passes (`bash runtime/analysis/219/part.sh K 3` for K = 0, 1, 2 one after another) and pyflakes is clean.
4. Decisions changed on two recorded sessions, counted and looked at: only in stands without progress.
## Live check
Proposed by the author: a limit to pass and one to revert.
## Report

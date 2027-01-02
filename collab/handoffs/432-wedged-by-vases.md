# 432: wedged between breakables in a fight
Status: IN PROGRESS
Owner: a Claude subagent
## Goal
In a fight, walking that does not move him no longer goes on for seconds: he breaks or leaves what holds him.
## Context
- live164, 2 January 2027, 03:10:41 to 03:11:43 UTC, A_Combat15 at depth 5 (the hand-written policy's room): for 62 s he ordered mostly `up`, also `down` and `right`, and stayed within about 10 units of (5371, 6695), without a swing or a dash, until three elite crystals' beams (`HeavyRangedElite`) had taken 125 HP and two extra lives. The picture shows him between a group of vases (`breakables` in the observation) and the wall. One swing breaks a vase.
- `runs/*live164/inputs.jsonl` has every action with its time, the session's log the observations (the rows of that room; the log is still being written, so copy those rows once to a file of your own with one light read, and work from the copy). A table of both: `runtime/analysis/432/die64b.py` and a still, `f5a.png`, in the same folder.
- Related: 416 (out of a wedge beside the lava), the navigator's hops over obstacles (`agent/env/navigation.py`), `UnstickPolicy`, `_blocked_walks`. Find out first why none of them acted, and whether a dash would have got him out.
- Other long fights in A_Combat15 with much `paused_steps`: 14 and 17 December (`runs/*/episodes.jsonl`).
## Scope
`agent/policy/heuristic.py`, `agent/env/navigation.py` if the cause is there, tests. Not the learner (`agent/learn/`), not the mod.
## Acceptance criteria
- The cause, shown from the recorded rows.
- The smallest rule that solves it, from what is on the screen only: his own position, his own orders, the breakables and the enemies shown. It must not fire while he is held by something else (a hit, a snare, a dialogue, the game's slow motion) nor swing into lava or a trap's trigger.
- Replay on recorded fights (own scripts, a few closed sessions, for example live158 to live163): how often the rule fires, listed; no more than a handful of times a session outside such wedges.
- Tests for the case and for its limits; the policy's own test files pass; pyflakes clean.
## Report

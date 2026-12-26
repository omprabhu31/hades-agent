# 257: stuck behind a pillar on the way to an enemy (C_Combat06)
Status: OPEN
Owner: Codex
## Goal
On the way to an enemy he has seen, he goes round an obstacle instead of walking to and fro on one spot.
## Context
- live115, C_Combat06, depth 33, his last 16 s (from about 109 s after the start of the room): one enemy left, an ordinary Soul Catcher (`FlurrySpawner`) at about (9900 to 10270, 12690 to 12890). He stayed at about (9050 to 9350, 13540 to 13670) behind the pillar at (9100, 13480), alternating up-left and up-right, and lost his last 90 HP to its butterflies (52 hits by then).
- There is a way, and he had walked it earlier in the same visit: left round the pillar by about (8950, 13400), then up the passage by (9200, 13200) and (9450, 13000). The floor between him and the enemy in a straight line is a gap without floor.
- The Soul Catcher is out of the picture there, so the policy has its last seen place (`agent/env/last_seen.py`, 234) or a `SearchPlace` row.
- `runtime/analysis/256/map.py LIVE ROOM DEPTH TAIL OUT.svg` draws the map with his path; `runtime/analysis/256/catcher.py LIVE ROOM DEPTH ROOT` shows whom the policy goes for on the recorded frames. `runtime/analysis/249/poolwalk.py` is a closed loop with recorded enemies, walls and the real policy that you can adapt (put yours under `runtime/analysis/257/`, git-ignored).
- The routes: `agent/env/navigation.py`, `agent/macro/planner.py`, and the combat route code in `agent/policy/heuristic.py` and `agent/policy/unstick.py`. 206, 207, 212 and 214 are earlier faults of this kind.
## Rules
- Only what a player can see (hard rule 5): a wheel, Shade or Soul Catcher out of the picture has no present place, only the one he last saw. No hidden values.
- Find the cause first (which code chooses up-left, which up-right, and why neither keeps the way round), then fix the cause, not this one room.
- Dodges keep going before the way; no change to dashes over gaps or lava.
## Scope
`agent/`, one test file, this file. Not `mod/`, `scripts/`, STATUS, LOG or other handoffs.
## Acceptance criteria
- Closed loop from at least five recorded frames of those 16 s: before the fix he stays within 300 units, after it he comes within 600 units of the Soul Catcher in under 6 s.
- Replay of live114 and live115 (applied inputs, `runtime/analysis/256/replay.py` shows how): the share of decisions that change, by region, and an explanation of any change where he was not stuck.
- Decision time: mean and 99th percentile in that room before and after.
- `python -m pytest -q` on your tests and `tests/test_elysium.py`; pyflakes clean on `scripts agent`.
## Report

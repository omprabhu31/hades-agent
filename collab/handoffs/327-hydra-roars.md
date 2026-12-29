# 327: the Hydra's roars, the side heads' first
Status: IN PROGRESS
Owner: Claude (implementer)
## Goal
Fewer HP lost to the waves of the Hydra's Wavemakers, without fewer swings a minute at the heads.
## Context
- Over live118 to live121 and live123 to live127 (`runtime/analysis/307/hits/LIVE.jsonl`, room `B_Boss01`, 14 visits): `HydraRoar` 442 HP in 42 hits in seven sessions, nearly all by a **side head** (`HydraHeadWavemaker`); `HydraRoarVolleyLeft`, `Right`, `InsideOut`, `HydraRoar2`, `HydraRoar3` by the main head (`HydraHeadImmortalWavemaker`) together about 565 HP. No other attack of the Hydra costs as much.
- 197 dealt with the main head's roars (direction, volleys joined late, fans at the head); its rule for due roars has never been checked live (`_HydraRoar`, `_hydra_due_roars` in `agent/policy/heuristic.py`). Read 127, 128, 155, 157, 184, 197, 297 first: much has been tried, 184 has the side heads.
- The game's data: `EnemyData.lua`, `Weapons/*.sjson`, `Projectiles/*.sjson` (read only).
## Questions, in this order
1. Each side head's roar: how many waves reach him, how many hit; was the head in view, was its pose read, was there a lane, what did the policy do (dash, walk, swing), was the dash ready, how far from the head was he? Put the 42 hits into classes with counts.
2. The same for the main head's volleys, more briefly. Do the due roars of 197 do what they should (its live check: fans that hit within 250 units; does he leave the head for no fan in more than 1 of 5)?
3. What would a rule save for the largest class, and what would it cost in swings?
## Scope
`agent/policy/`, `tests/`, this file. Not the mod, not other handoffs, STATUS, LOG or README.
## Acceptance criteria
- A cause with counts before any change. No change if none is worth it: say so with the figures.
- A model or replay with numbers on sessions not used for tuning (tune on at most half of them); swings at the heads a minute; dashes into lava.
- Hard rule 5: only what is on screen or was seen; no hidden timers; a head out of view gives nothing.
- Tests that fail without the change; pyflakes clean; p99 of a decision not more than 1 ms up.
- A live check with base, pass and revert bars.
## Report

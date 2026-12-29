# 330: the long stand against elite Spreaders in B_Combat10
Status: IN PROGRESS
Owner: Codex (implementer)
## Goal
He does not stand for a minute in the volleys of Spreaders he could reach or leave. live128, B_Combat10 (depth 18): 190 HP to `SpreadShotWeapon` of elites (38 hits, 13 volleys), 203 HP in all, in about 75 s.
## Context
- The room is cut: `runtime/analysis/322/live128_B_Combat10.jsonl` (14 MB). `runtime/analysis/330/room.py CUT live128 3136 3216 2.5` shows it in steps: about half of all decisions are neither a walk nor a press, one dash in 75 s, one to four attacks in 2.5 s, one to four Spreaders 200 to 600 units off with a line of sight.
- The other such visit: live113, B_Combat05, 299 HP in 307 s (handoffs 238 and 239 looked at that room). All other visits since live112 cost 65 HP or less (`runtime/analysis/307/hits/LIVE.jsonl`).
- Tried before; read these first: 151, 186, 188, 192, 212, 239 and 321 (dropped). Above all 191 and 192: a dodge that keeps him away from the shooters makes fights longer and costs more than it saves.
## Questions
1. Why does he stand? Replay the policy on the cut and find the rule behind each decision without a move or press (waiting for a gap, for a dash, for the cast, no way over the lava, a target that cannot be reached, a hold). Count them by rule.
2. What would a person do there: which Spreader could he walk or dash to, and what keeps the planner from it?
3. Was the dash ready when the 13 volleys came, and did the 188 dodge ask for it?
## Scope
`agent/policy/`, `agent/macro/planner.py`, `tests/`, this file. Not the mod, `agent/env/`, STATUS, LOG or README.
## Acceptance criteria
- Causes with counts before any change. No change if none is worth it: say so with the figures.
- The largest cause fixed; shown on this visit and on at least two ordinary Spreader visits that must not get worse (time and HP in the whole-fight model of 192 or a better one, fresh seeds).
- No longer fights, no more lava entries. Hard rule 5. Tests that fail without the change; pyflakes clean; p99 of a decision in Asphodel not up.
- A live check with base, pass and revert bars.
## Report

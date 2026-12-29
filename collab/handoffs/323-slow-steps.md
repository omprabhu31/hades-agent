# 323: slow decisions beside the lava
Status: IN PROGRESS
Owner: Codex

## Goal
In Asphodel's fights he decides about every 0.1 s as elsewhere, not every 0.3 to 3 s, so that he can dodge, without falling into the lava more often.

## Context
- Gaps of over 0.3 s between two logged decisions (`runtime/analysis/322/slow.py LIVE..`), share of the fight: 29% and 32% in the two visits of live126 to `B_MiniBoss02` (225 and 205 HP lost), 36% in B_Combat05 (67 HP), 25% in B_Combat06; 23% in B_Combat02 of live125, 25% in B_MiniBoss01 of live123. Other visits 1 to 10%. The worst single gaps are 2.5 to 3.3 s. In Tartarus, Elysium and Styx such gaps are rare (`runtime/analysis/249/spent.py`).
- The question is older: 238 (`collab/handoffs/238-step-times.md`) added `spent` to each logged action (thinking; wait for a frame, after a bank pulse for a settled pose; from there to the keys; the last step's wait for its frames) to answer it, and never did. In live126 the 99 slow steps of `B_MiniBoss02`, 55 s, have 16 s of thinking, 4 s of the settled-pose wait and 27 s of the last step's wait; the rest is in none of the four.
- See also 251 (settled pose), 235, 262, 276, 277. Short pulses beside the bank are there on purpose: a held key can carry him into the lava.
- Other programs were running on the machine during live126 (one light process at a time, and the agents' own shells). How much of the gaps that explains is not known; live123 and live125 had them too.

## Scope
`agent/env/combat.py`, `agent/env/navigation.py`, `scripts/run_agent.py`, `agent/policy/heuristic.py`, `agent/macro/planner.py` as far as the cause needs; tests; this file.

## Acceptance criteria
- What the slow steps are, with counts by kind (bank pulse, search slice, long computation, missing frames from the game, load), over live123, live125 and live126, and the HP lost in them.
- A change for the kinds that are worth it, smallest first. Beside lava it must be shown that he does not enter it more often (recorded poses, the made-up fights of 262, 276 and 321).
- If the cause is the game or the machine and nothing in this repo helps, say so and change nothing.
- Tests that fail without the change; pyflakes clean.

## Report

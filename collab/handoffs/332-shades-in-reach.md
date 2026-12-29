# 332: C_MiniBoss02: among four Shades without a swing
Status: OPEN
Owner: Codex
## Goal
In the mini-boss Soul Catcher's room (`C_MiniBoss02`) he does not run to and fro for seconds beside Shades he could hit; the room costs less health.
## Context
- live129, game time 1583 to 1592: 976 to 1,490 units from the mini-boss, elite Shades (sword, bow, spear, shield) as near as 32, 78, 88 and 139 units, one swing in about nine seconds, the heading turning several times a second; HP 21 (one life spent) to 115. In the whole visit he was out of the mini-boss's reach for 51 of 65 s and lost 302 HP. `runtime/analysis/322/live129_C_MiniBoss02.jsonl` is the visit's cut; `runtime/analysis/330/room.py CUT live129 1583 1605 1` prints it second by second; `runtime/analysis/322/{visit,away,dashes}.py live129`.
- 322 (`collab/handoffs/322-*.md`): the mini-boss first, over the pits; new Shades come without end until it is dead (255), so killing Shades is not an aim in itself. 307: steps out of the way of butterflies. 288: hits by butterflies.
- `away.py` counts his decisions in the 18.5 s stretch: route 71, butterfly 54, dodge/other 40, plain 3.
## Questions
1. Replay the decisions of that stretch: which rule moved him each time, and what turns the heading (route changes, butterfly steps, dodges)? The same for the other visits cut in `runtime/analysis/322/` (tune on at most half, check on the rest).
2. What would pay: a swing at a Shade in reach on the way, keeping the chosen way for a time, or something else? Measure with the model of 322 (`322/model.py`) or a better one: HP and time a visit, paired, on held-out seeds.
## Scope
`agent/policy/`, `tests/`, this file. Not the mod, other handoffs, STATUS, LOG or README.
## Acceptance criteria
- A cause with counts before any change; no change if none pays: say so with the figures.
- Hard rule 5: only what is on screen or was seen; nothing from `info`.
- Recorded decisions replay without an error; tests that fail without the change; pyflakes clean; p99 of a decision at most 1 ms up.
- A live check with base, pass and revert bars.
## Report

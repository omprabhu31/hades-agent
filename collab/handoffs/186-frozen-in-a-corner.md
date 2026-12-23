# 186: the hero freezes when every open heading has "failed"
Status: OPEN
Owner: unassigned

## Goal
The agent never stands still for seconds under fire because headings that once failed stay ruled out.

## Context (lead's analysis of live102, 2026-12-23)
- B_Combat09, depth 17, 09:26 UTC: the hero stood at (8685, 7760) for 47 s with two Spreaders in plain view and was hit about once every 1.4 s: 166 HP, 33 of that room's 39 Spreader hits. He left on 61 of 225 HP and died in the next room (B_Combat07).
- Replay gives the same action. `_choose_combat` wants to walk on (headings 5 or 6). `_evade_ranged` refuses, because 5, 6 and 7 are in `_failed_moves`; 1 to 4 and 8 are wall, lava or an escape zone. It then holds with `(0, IDLE)`.
- `_failed_moves` is cleared when the walk cue changes. Entries expire by distance only for Tisiphone and for terrain unknown at the press. He never moved, so nothing cleared them in 47 s.
- The spot counts as safe in the Spreader's lane model, yet nearly every volley hit him there. That is a second fault: the model misses pellets at about 560 units.
- Other idle runs over 4 s in combat rooms, live096 to live102: C_Combat13 17 s (39 HP), B_Wrapping01 4 s (10 HP), and six that cost nothing, three of them in B_Combat01 (live099, up to 200 s; fixed by 180). Causes not checked.

## Proposed change (check it, do not assume it)
1. Failed headings expire by time as well, and at once if no other heading is open. A retried heading that fails again goes back with a longer wait, so that he does not press into a wall for ever.
2. Being hit while holding a "safe" spot withdraws the hold: a visible HP loss is on-screen information.
3. Separately: why the Spreader's lanes miss at that range.

## Scope
`agent/policy/heuristic.py`, `tests/`, this file.

## Acceptance criteria
- Replay of that stretch: he moves within 2 s, and no step enters lava.
- Replay of live100 to live102: list every changed decision by room; no new walking into walls for over 1 s.
- Live: no idle run over 4 s with HP lost, in the next 80 rooms.

## Report

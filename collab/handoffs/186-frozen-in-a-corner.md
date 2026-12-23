# 186: the hero freezes when every open heading has "failed"
Status: MERGED, live check open (branch fix/186-freeze)
Owner: Claude (lead)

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

### Cause, corrected
The three headings did not fail where he froze. They failed at (8445, 7880), while a cast held him, and he was then carried about 270 units to (8685, 7760). `act` already drops a ranged failure 105 units from where it happened, but `_note_stall` recorded the place only in Tisiphone's room or on unknown terrain (094). Elsewhere a failure lasted as long as the dodge cue, and two Spreaders firing in turn never let that end. The 12 s recovery (`_observe_stuck`) could not help: a drawn threat pauses its clock and a hit restarts it.

### Change (`agent/policy/heuristic.py`, `_note_stall` and `act`)
1. Every ranged failure records its place, so the 105-unit rule holds in all rooms.
2. A ranged failure on mapped floor also expires after 3 s (`_RANGED_STALL_SECONDS`, a judgement, not a fit), for a hero who really is held in one place. Failures on unknown terrain keep to distance only.

A reopened heading passes the same wall, lava and shot checks as any other. Proposal 2 above (a hit withdraws the hold) was not needed. Proposal 3 (the Spreader's lanes miss at about 560 units) is still open.

### Replay, main against the branch (every combat decision of live100 to live102, open loop)
- That stretch: main moves on 0 of 438 decisions, the branch on 42. He walks on the first decision at the new spot; the longest stand is 3.1 s, and only because the recorded hero does not obey and each try counts as failed again.
- 427 of 85,948 decisions change (0.5%): 215 from idle to a walk and 4 to a dash; 14 involve a dash in all. The 9 first listed here as "walk to idle" were none: 6 change aim only, 3 stop a cast or an attack while standing (corrected after review). The 105-unit rule alone gives 365 of the 427, the 3 s rule the rest. Most in B_Combat22 (71 of 987, live100), B_Combat09 (68 of 821, live102) and B_Combat21 (42 of 934, live102).
- Lava, corrected after review: the first check could never report an entry (it tested a generator for truth), so its "none" meant nothing. Redone with mirrored maps and dash landings on the 322 changed decisions in Asphodel (165 on mirrored maps): of 301 walks, none enters lava within 54 units and one within 105; of 8 dashes, none lands in lava. As a control, 207 of the 2,472 possible 105-unit steps from the same places do enter lava, so the check can see it.
- Walks held over 1 s without progress: 9 on both.

### Tests
`tests/test_ranged_stall_memory.py`: 10 pass (9 at first, 7 of which fail on main's policy).

### Review
Antigravity: approve with changes. Done: the lava check above, the failure's time is now cleared together with its place in all four sites, a concrete 3 s bound in the test, a test for the joint clearing.

Claude (fresh session): approve. Its own checks: none of the 427 changes enters lava, a wall within 54 units or a pit. In closed loop from the freeze (enemies follow the log) main idles on 151 of 151 decisions, the branch never stands longer than 1.1 s. 3 s is a sensible wait: 6 s breaks the live limit of 4 s, 1.5 s nearly doubles the pushing when boxed in. Accepted trade-off: in a dead end the map does not know, he pushes more (3% to 19% of decisions in a synthetic pocket); every sampled room of live100 to live102 was mapped.

Not played live. Live check: no idle run over 4 s with HP lost in the next 80 rooms. Also report the time spent pushing without progress.

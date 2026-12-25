# 212: off a closed ledge under fire
Status: DONE, merged 2026-12-25 (not yet live)
Owner: Claude (lead)
## Goal
He no longer stands on a closed ledge until he dies because the enemies across the lava never stop shooting.
## Context
- live109, B_Combat05 (depth 19), three elite Spreaders: he stood at (4718, 7492) for 30 s with no movement and no button, lost 90 HP and a Death Defiance, and died there. Every walk from that spot is vetoed by the lava guard.
- 179's rule (`_leave_ledge` in `agent/policy/heuristic.py`) knows the way off (one dash down over a low obstacle) on every one of those decisions. It never ran: `_drawn_stuck_threat` counts any drawn shot or windup as a reason to wait, and Spreaders always have one drawn.
- Not caused by 207: no hold or search was active (replay of the logged frames).
## Change
- After `_LEDGE_FIRE_SECONDS` (6 s) without a step, or 12 s of pacing, drawn shots and the windups of shooters (Spreaders, elite Witches) no longer block the rule. Other windups, circles, beams, waves, lightning, blasts and lava contact still do.
- An exit whose landing span meets a drawn shot, a lunge's footprint or a Crusher's shadow is left out, so another exit can win. If all are covered he waits, which costs no try; after 12 s without a step (`_LEDGE_FIRE_LIMIT`) shots no longer count. No tap goes into a shot. A try goes on under fire.
## Scope
`agent/policy/heuristic.py`, `tests/test_ledge_exit.py`.
## Evidence
Open-loop replay of all Asphodel combat decisions, old against new: live109 2 of 4,336 differ, live108 3 of 12,869, live107 0 of 12,030. All five are at long stands (B_Combat05 as above, 7 s into the stand; B_Combat21 in live108, a 17 s stand). The replay cannot show where he would have gone next.
## Live check
Stands of 6 s or more in Asphodel fights that lose HP: none on a closed ledge past about 10 s. Revert if such a dash lands in lava twice.

## Reviews
Codex and Antigravity, of `f286cbdc`: both merge after fixes, all taken by the lead: only shooters' windups are exempt (Codex: he dashed into a Berserker's lunge); covered exits are left out before the ranking, not after (Codex: 30 s idle with a clear exit beside the covered one); the Crusher's shadow is checked before a try is spent; the first tap is checked; a wait gives back the full tap guard and costs no try; pacing and a landing that is always covered are bounded; tests with real footprints. Tested, not reviewed again.

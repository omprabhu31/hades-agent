# 180: the hero dithers instead of crossing in Asphodel
Status: DONE, merged (reviewed by Antigravity and a fresh Claude session, both: may go live)
Owner: Claude subagent

## Goal
He takes a reachable way to a stationary enemy across lava, or to a spot he can hit it from, and stops pacing for minutes.

## Cause
The combat planner only searches a box of 32 cells (800 units) round the hero and the target. In both live100 stalls the only certified way off his bank leaves that box. Handoff 106 added a second, room-wide search for this fault, but left lava rooms out (`not self.lava_ids` in `RoomGrid.combat_search`).

- B_Combat03, frames 34,227 to 39,560, open-loop replay: 691 of 695 decisions match the live input. `no_route` is set on 652 and he takes the "find a new search position" walk on 638. No route is adopted during the pacing.
- The planner with no budget finds nothing to either enemy from all 13 sampled pacing poses, with or without hazard zones. A room-wide search finds a way with one certified dash, about 2,700 to 3,000 units long, round the right-hand side. For a cast it takes 4 slices of 1,536 expansions.
- Target switching (105 switches) is a result, not the cause: neither target has a route.
- What ended the stall was luck. At frame 39,470 he was sent an `up_right` step, then slid straight up over about 180 units of lava (69 to 68 HP) before the next decision at frame 39,480. From there the ordinary search worked at once. The likely reason is a key held through a late decision (inference).
- B_Combat01 has the same cause: at five sampled frames from 30,026 to 31,626 the padded search fails and the room-wide one finds a one-dash way.

## Change
- `agent/macro/planner.py`, `combat_search`: in a lava room, when `widen` is set and the padded dash search is exhausted, search the whole room for a way with certified dashes. It never plans a walk through lava.
- `agent/env/navigation.py`, `CombatApproach.move`: in a lava room `widen` is set only for an escalation, which starts after 48 decisions without progress. Never for bosses. Other rooms are unchanged.

It cannot loop: the wider search spends the escalation's existing allowance (128 slices an attempt, 192 a target, 320 a room visit; bank recovery 4 attempts of 64), and a failure is remembered as before. No new counter or state.

A first version widened every search in lava rooms. It changed 164 replayed decisions, because it used up the ordinary allowance of enemies that were about to come within reach, and live097 adopted 22 routes instead of 26 in one visit. It was dropped.

## Verification
Closed loop on the room map from recorded poses (a model: enemies stand still and do not hurt). "Reached" is within 240 units with sight, or a cast.

| Room, starts, limit | Old | New |
|---|---|---|
| B_Combat03, 8, 60 s | 2 of 8 | 8 of 8 (median 24 s, max 28 s) |
| B_Combat03, 14 fresh seeds, short dashes, 45 s | 1 of 14 | 14 of 14 (median 22 s, max 33 s) |
| B_Combat01, 8 in the stall, 120 s | 0 of 8 | 7 of 8 (median 56 s, max 80 s) |

- Lava contacts: 0 in every run, old and new.
- Replay of 57 Asphodel visits of live096 to live099: 8 of 32,338 decisions change, all in two live097 B_Combat05 visits (frames 90,182 to 90,192 and 104,932 to 104,966). In each he had stalled and the search goes on where the old one gave up. No button changes. Decision time p99 is 13.0 ms (old 13.8).
- Cost when no way exists (dash links removed): 3 to 5 more slices and mostly 12 to 65 ms more in total, at most about 150 ms.
- Tests: `tests/test_lava_room_search.py` (12). Ten planted faults, all caught; the clean copy passes. `test_lava_rooms_and_bosses_do_not_widen` in `tests/test_combat_room_search.py` stated the old rule, so it now checks the new one.
- Full suite in four parts: 3,137 passed, 23 skipped. Parts 1 and 3 ran before the last test-only edits, which touch no file in them; parts 0 and 2 ran after. `pyflakes scripts agent` and `git diff --check` are clean.

## Live check
- In a `B_` room, no stretch over 60 s with a target alive, no damage either way and `no_route` on most decisions.
- When he leaves a bank after a stall, he follows one long dry way and dashes once or twice, without lava damage on the way.

## Revert limit
Revert if, in the first 10 Asphodel visits where a wider route is adopted, he takes lava damage on such a route in 2 or more, or dies on one in 2 or more.

## Open
- The remaining B_Combat01 failure, and most of its delay, is a second, older fault: a found route is dropped as failed when the next waypoint, about 550 units off, is out of clear line after a few 50-unit steps. Reflexes drop it too (172). Not touched here; a fix needs a hard cap.
- The first 48 decisions of a stall (about 15 s) are still spent pacing.
- The model has no moving enemies or shots, so B_Combat01's Wave-Maker is only partly covered.

## Review follow-ups (2026-12-23), none blocking

- A new danger zone anywhere restarts a widened search, and he holds still meanwhile. With
  mines planted at random every 0.4 to 3 s a reviewer's worst run stood for 47 of 75 s.
  Restart only for zones that touch the search, or cap the restarts. In a live session, watch
  for him standing over 5 s in a `B_` fight while bombs or mines land.
- A target with no lava on the straight line is not an island target, so its search never
  widens: 4 of 8 pairs in B_Combat04 still stall as before.
- The "3 to 5 more slices" without a route is too low for B_Combat03 (20 more, about 70 ms),
  and a found route took up to 103 of the 128 slices allowed. Without a cast he can hold for
  up to about 39 decisions.
- The Hydra's side heads are not marked as bosses, so the search may widen for them.

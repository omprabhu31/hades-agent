# 203: a dodge costs him neither his way across the lava nor the search for one
Status: DONE, merged 2026-12-25 (not yet live)
Owner: Claude (lead)

## Goal
In Asphodel he crosses to a Wave-Maker on another island instead of pacing on his own under its waves.

## Cause
live107, B_Combat07 at depth 17: 262 s in one room, one Wave-Maker about 1,000 units off for 160 s of it, 219 HP lost, dead. Open-loop replay of the visit's 1,025 decisions:

- Its 64 ordinary search slices were spent after 60 s. From then on a wider search starts only after 48 decisions without progress (about 15 s).
- All 14 crossings adopted towards that Wave-Maker were dropped by a dodge (`act` calls `interrupt()` for every reflex), after 0 to 17 decisions. None failed.
- A dodge also threw away a wider search half done.
- Only 19 of the target's 192 escalation slices were spent when he died.

The same stall (25 s or more without hurting anything, a Wave-Maker in view) is in live096, live100, live102, live104 and live107. 172 found the first half of the fault and was shelved: resumes at the bank were free, so dodges could hold a crossing for ever, and no gain in play was shown.

## Change
`agent/env/navigation.py`, `CombatApproach`:
- `pause()`, used by `act` for a reflex: keeps an adopted crossing (at most 24 decisions of dodging in a row) and a running wider search. All other callers still use `interrupt()`.
- `move()` takes a kept crossing up again for the same room, map alignment and enemy only, from the furthest waypoint in clear reach. The checks for a route under way run as before.
- **The hard limit:** each resume costs one slice, at the bank too: an ordinary one, or once those are spent an escalation slice. Resumes also have a limit of their own, 192 a target and 320 a room visit, which lasts until the room changes. The existing narrow-bank check (240 decisions stuck) does refund the search slices, as before, but not the resumes. Takeoff attempts are not refunded either.
- **What is kept ends** when the route is abandoned as stalled, the room or the target changes (inside a danger zone too), or after 24 decisions in a row without an ordinary step. A wider search whose target is gone ends the same way.
- Out of reach of the kept crossing with the ordinary searches spent: the wider search starts at once.
- `stall_decisions()`: 12 instead of 48 decisions before a wider search, only for a target with its ordinary searches spent, no route, none kept and none being searched. It counts only decisions spent on that target, and applies only until the target has used 64 wider slices or the visit 160; then the wait is 48 again.

No new input; every search budget is unchanged.

## Evidence
A closed-loop model on the real room maps, from recorded poses: one Wave-Maker that stands still and fires, the real policy, noisy steps. **A model, not live play.** Seconds until he is within 350 units, and wave hits until then (standard error), with the ordinary searches spent at the start:

| Visit | Runs, limit | Seconds, old / new | Hits, old / new |
|---|---|---|---|
| live107 B_Combat07 | 20, 90 s | 57.1 (5.7) / 32.9 (4.6) | 6.25 (0.97) / 2.25 (0.32) |
| live096 B_Combat06 | 10, 60 s | 36.0 (6.2) / 12.8 (0.9) | 3.10 (0.41) / 1.00 (0.21) |
| live100 B_Combat01 | 10, 60 s | 47.1 (4.8) / 33.4 (5.9) | 8.40 (1.51) / 4.60 (1.57) |
| live104 B_Combat03 | 10, 60 s | 25.4 (2.4) / 13.7 (2.2) | 3.50 (0.48) / 2.00 (0.61) |

- With nothing spent (B_Combat07, 20 runs): 39.9 (7.6) / 30.8 (5.2) s, hits 3.15 (0.73) / 2.00 (0.35).
- No dash ended in lava in any run, old or new.
- By part, B_Combat07: keeping the crossing alone 55.5 s against 61.0 (12 runs: no clear gain, as 172 found); keeping the search too 45.7 s; the shorter wait too 32.9 s.
- Full suite with all of the change, before the new test file: 3,603 passed, 10 skipped, 1 xfailed. `tests/test_keep_crossing.py`: 13 pass (first version).

- After the Codex review (its fixes are described above), the new version again, 9 or 19 runs each, against the same old figures: B_Combat07 34.9 (5.4) s and 2.42 (0.41) hits; live096 12.4 (0.9) and 0.89 (0.20); live100 35.4 (6.3) and 5.11 (1.66); live104 14.4 (2.4) and 2.11 (0.68). No dash into lava. Full suite 3,629 passed, 10 skipped, 1 xfailed; `tests/test_keep_crossing.py` 26 pass, and each of the review's six mutations now fails at least one.

## Review
Codex and Antigravity (both of `a09f1b5c`): merge after fixes. The fixes were tested, not re-reviewed.
- Codex's points are fixed as described under "Change".
- Antigravity: a crossing taken up and dropped in the same decision no longer refunds takeoff attempts; after a dodge he turns on an enemy within 420 units on his own bank before going back to the crossing; a replan ends what was kept in a danger zone too; tests for the mutations that survived.
- **Not changed, longer holds:** a wider search holds him still while it runs, and one that a dodge no longer ends runs to its end. In the open-loop replay of live108's B_Combat05 the longest hold is 20 decisions (8.1 s) against 13 (4.0 s). That search met no dodge; the old code allows the same, up to 128 slices. Letting him walk for a few decisions in between was tried and showed no gain in the model (live100, 20 runs: 33.8 (4.5) s and 4.80 (1.24) hits against 30.1 (3.7) and 3.45 (0.90)), so it is not in. A dodge still interrupts a hold.

## Live check
Wave-Maker visits (`B_`, a Wave-Maker in view): in 10, no stretch over 60 s with one in view and nothing hurt on either side but him. Wave hits per launch: live107 0.20 (49 of 246).

## Revert limit
In 10 such visits: two or more dashes into lava while following a crossing, or he is hit while a wider search holds him still in three or more (changed after the reviews from "stands still for over 5 s in two": the old version can do that too), or 0.30 wave hits a launch or more.

## Open
- The takeoff in B_Combat07 is a narrow strip: lining up under fire stays slow (one model run took 90 s).
- Routes that fail because a waypoint is out of line, or 48 decisions pass on a long way, still fail (172, faults 3 and 4).

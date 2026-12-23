# 172: keep a certified crossing through dodges and hits
Status: DONE, awaiting review
Owner: Claude (sub-agent)

## Goal
In Asphodel the hero no longer stays for minutes on one side of the lava while out-of-reach Wave-Makers (BloodlessWaveFist) hit it (live096, B_Combat06 at depth 17). Smallest general fix of the cause; crossings stay as safe as before.

## Outcome in short
The route bookkeeping fault is real and fixed. Whether the hero crosses sooner or gets hurt less in play is **not shown**: the replay cannot show it, and the closed-loop samples are small and mixed. Most hits in the simulator come from waves launched outside the view, which this change does not touch.

## Cause
169's hypothesis (dodges discard a certified crossing) is partly right. Four faults add up in `CombatApproach`:

1. **A dodge discards the crossing.** `act` called `interrupt()` whenever a reflex took the decision. The next search for the same crossing spends the target's 64-slice allowance; once it is spent, `no_route` holds until the 48-decision idle replan. Over all visits 132 of 390 dropped crossings went this way, and in 41 of those the same takeoff was adopted again within 40 decisions.
2. **Steps never sent count as takeoff attempts.** When `move()` lined up and a dodge then replaced the step, the attempt still counted towards the cap of 24 (56 of 1,242 counted attempts in the recordings).
3. **A waypoint out of reach counts as a failed route**, even if a later waypoint before the crossing is in clear reach.
4. **Knockback reads as a wall.** The hero carried back by a hit looked like a stall, which records a failure and a failed escalation, and that bars searches near the pose.

Corrections to 169: live096 did have `obs.view`. Fixing fault 1 alone halves `no_route` in the replay (142 to 76) but did not help in the closed loop, so the hypothesis was incomplete.

## Changes
`agent/env/navigation.py`, `CombatApproach`:
- `pause()` replaces `interrupt()` for a reflex only. It keeps the adopted route if it holds a crossing, and takes back an attempt counted in the same decision. Other callers of `interrupt()` (petrify, lava guard, spent spawner and so on) are unchanged.
- `move()` takes the route up again only for the same room, map alignment and enemy, outside danger zones, not when a replan is due, and only if `_rejoin` finds a waypoint in clear reach. The existing endpoint, zone and launch checks then run as for any route under way.
- `_rejoin` goes to the furthest waypoint in clear reach up to the first crossing, never past it. It also serves a route whose next waypoint is out of reach.
- A step that ends at least 8 units backwards, or over 105 units away, is a throw: neither a stall nor a failed route. The search from the new pose uses the same allowance.
- `new_decision()` clears the counted attempt, so a later dodge cannot take back an attempt that was sent. Found while checking my own change; without it the cap of 24 would have weakened.

`agent/policy/heuristic.py`: `act` calls `new_decision()` and `pause()`.

Unchanged: every budget and cap, landing and launch certification, the wall-stall failure, failed-escalation poses. No new inputs: only the hero position and routes already in use.

## Evidence
### Open-loop replay, all Asphodel visits of live084 to live096
Recorded observations and applied inputs are fed to both versions. **This shows what is pressed, not that play improves.** 114 visits, 64,205 decisions. live085 has no input log and no Asphodel rows; live088 and live091 have no Asphodel visits. "Crossing dashes" are dashes pressed while following the approach.

| Run | Visits | Decisions | Changed | Crossing dashes | All dashes | `no_route` |
|---|---|---|---|---|---|---|
| live084 | 13 | 8,349 | 21 | 12 / 12 | 194 / 194 | 292 / 284 |
| live085b | 7 | 5,082 | 47 | 5 / 6 | 105 / 106 | 744 / 750 |
| live086 | 5 | 3,281 | 3 | 0 / 0 | 72 / 72 | 25 / 25 |
| live087 | 9 | 5,655 | 37 | 8 / 7 | 147 / 146 | 85 / 85 |
| live089 | 23 | 11,312 | 75 | 23 / 22 | 229 / 228 | 260 / 219 |
| live090 | 11 | 4,847 | 14 | 3 / 2 | 80 / 79 | 60 / 57 |
| live092 | 3 | 1,565 | 29 | 2 / 2 | 41 / 41 | 61 / 28 |
| live093 | 17 | 9,597 | 28 | 24 / 24 | 214 / 214 | 101 / 99 |
| live094 | 2 | 861 | 29 | 1 / 2 | 10 / 11 | 3 / 2 |
| live095 | 8 | 4,246 | 69 | 8 / 8 | 73 / 73 | 353 / 353 |
| live096 | 16 | 9,410 | 215 | 7 / 8 | 242 / 243 | 235 / 136 |
| **All** | 114 | 64,205 | 567 | 93 / 93 | 1,407 / 1,407 | 2,219 / 2,038 |
| B_Combat06 d17 | 1 | 801 | 187 | 2 / 3 | 19 / 20 | 142 / 52 |

(before / after.) Decisions holding a crossing: 3,129 / 3,333 overall, 173 / 257 in the depth 17 visit. Recorded route failures: 674 / 626 overall, 11 / 13 in that visit. `no_route` rose in four visits, by at most 6 decisions each.

### Closed loop, B_Combat06 at depth 17
Recorded enemies and waves, simulated hero, so the enemies do not react to it. Small samples with a large spread.

| Runs | Version | Crossed | Mean time to cross or end | Sword range reached | Hits | Lava entries | Dashes landing in lava | `no_route` |
|---|---|---|---|---|---|---|---|---|
| 13 starts, up to 60 s | before | 10 | 24.3 s | 9 | 112 | 3 | 0 | 75 / 1,788 |
| | after | 10 | 21.1 s | 7 | 105 | 4 | 0 | 32 / 1,766 |
| 3 starts, up to 120 s | before | 2 | 53.2 s | 2 | 82 | 4 | 0 | 259 / 1,012 |
| | after | 3 | 41.4 s | 2 | 60 | 0 | 0 | 86 / 1,016 |

Only `no_route` moves clearly. Sword range was reached less often in the 60 s runs (7 against 9). The live symptom, never crossing for two minutes, appears in one start before the change (54 hits, 227 `no_route`) and in none after, out of three.

## Verification
- `tests/test_crossing_persistence.py`: 9 pass. On the old code (with `pause` mapped to `interrupt`) 7 fail; the 2 that pass there are guards that a paused route is dropped for another enemy, on the far bank, or with a blast on its landing.
- Genuine failures: a crossing that never launches is still given up at the attempt cap with dodges in between, and a route against a wall still fails after a dodge; neither is searched again. The first of these fails if `new_decision()` is removed.
- Full suite in 4 parts: 444, 846, 619 and 636 passed; 0, 9, 12 and 2 skipped; no failures. `pyflakes scripts agent`: clean.
- No live test.

## Open issues (not fixed)
1. **Waves launched outside the view cause most simulated hits**: over 9 starts, 56 with the current cues against 15 with every wave visible (measured on an earlier version of this change). This is the work of the other branches and probably matters more for HP than this fix.
2. **Routes are still dropped near the bank when danger zones change** and the moving target has left the route's endpoint. The new search can pick a takeoff far away. Handoff 125's "finish the crossing" applies only while the zones stay the same. Left alone, as relaxing it touches safety.
3. `_wave_sidestep` gives up a dodge under way when its 150-unit guard reaches lava, and the route can then walk back into the lane (seen once in the simulator, ending in a hit).
4. The launch strip at this takeoff is only about 20 units wide, so lining up under fire stays slow. Not loosened.
5. live095's B_Combat07 (186 to 188) and live085b's B_Combat01 (677 to 683) keep high `no_route` counts for other reasons, not looked into.

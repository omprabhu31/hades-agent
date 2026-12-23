# 172: keep a certified crossing through dodges and hits

> **Lead's decision (2026-12-23): not merged.** The code stays on the branch
> `fix/172-crossing-persistence` (2cad732). Antigravity's recheck found that at
> the bank a resume is free and `pause()` takes the counted attempt back, so
> dodges that replace the takeoff step can hold a crossing for ever if an enemy
> loses health now and then (main gives up after 24 decisions; the branch did not
> in 4,000). No gain in play was shown in three rounds. The four faults below are
> real and also on main. Whoever takes this up again needs one hard limit that
> survives pauses and resets, and a committed closed-loop simulator.
Status: SHELVED, not merged (lead decision, 2026-12-23)
Owner: Claude (sub-agent)

## Goal
In Asphodel the hero no longer stays for minutes on one side of the lava while out-of-reach Wave-Makers (BloodlessWaveFist) hit it (live096, B_Combat06 at depth 17). Smallest general fix of the cause; crossings stay as safe as before.

## Outcome in short
The route bookkeeping fault is real and fixed: `no_route` in the B_Combat06 depth 17 visit falls from 142 to 91 decisions. That is less than the 52 of the first version, which had removed a limit it should have kept (see "Review"). **No gain in play is shown**: the replay cannot show one, and the closed-loop simulator gives about the same result with and without the change. Most hits there come from waves launched outside the view, which this change does not touch.

## Cause
169's hypothesis (dodges discard a certified crossing) is partly right. Four faults add up in `CombatApproach`:

1. **A dodge discards the crossing.** `act` called `interrupt()` whenever a reflex took the decision. The next search for the same crossing spends the target's 64-slice allowance; once it is spent, `no_route` holds until the 48-decision idle replan. Over all visits 132 of 390 dropped crossings went this way, and in 41 of those the same takeoff was adopted again within 40 decisions.
2. **Steps never sent count as takeoff attempts.** When `move()` lined up and a dodge then replaced the step, the attempt still counted towards the cap of 24 (56 of 1,242 counted attempts in the recordings).
3. **A waypoint out of reach counts as a failed route**, even if a later waypoint before the crossing is in clear reach.
4. **Being carried back reads as a wall.** A hero moving backwards against the step looked like a stall, which records a failure and a failed escalation, and that bars searches near the pose. Hits cause some of this; the review found that most such steps (232 of 267) had no recent HP loss and 193 carried on the hero's previous motion.

Corrections to 169: live096 did have `obs.view`. Fixing fault 1 alone halves `no_route` in the replay (142 to 76) but did not help in the closed loop, so the hypothesis was incomplete.

## Changes
`agent/env/navigation.py`, `CombatApproach`:
- `pause()` replaces `interrupt()` for a reflex only. It keeps the adopted route if it holds a crossing, and takes back an attempt counted in the same decision. Other callers of `interrupt()` are unchanged.
- `move()` takes the route up again only for the same room, map alignment and enemy, outside danger zones and with no replan due, and only if `_rejoin` finds a waypoint in clear reach. The existing endpoint, zone and launch checks then run as for any route under way. Any other enemy, room or a due replan drops the pause, in a danger zone too.
- **Limits on resuming.** Away from the bank, each resume costs one search slice of the target and the visit, and is refused once the allowance is spent. Within the launch radius of a dash crossing it is free, because every step sent there counts towards the cap of 24 attempts. A pause ends after 24 decisions (longest useful one in the recordings: 19, measured by the reviewer).
- Attempts already sent survive when a resumed route then fails its checks in the same decision.
- `_rejoin` goes to the furthest waypoint in clear reach up to the first crossing, never past it. It also serves a route whose next waypoint is out of reach.
- In lava rooms only, a step that ends at least 8 units backwards, or over 105 units away without 8 units of progress, is a throw and not a stall. A forward step over 105 units clears the stall count, as before. After any throw, a route with no waypoint in reach is searched for again within the same allowance, not recorded as failed.
- `new_decision()` and `interrupt()` clear the counted attempt, so `pause()` cannot take back an attempt that was sent.

`agent/policy/heuristic.py`: `act` calls `new_decision()` and `pause()`.

Unchanged: every budget and cap, landing and launch certification, the wall-stall failure, failed-escalation poses. No new inputs.

## Review (Antigravity and a fresh Claude session, both "approve with changes")
1. **Livelock (high): fixed** by the limits on resuming. In a synthetic room with the hero walking up and being dodged back, 0 to 210 units at a time, all 24 cases now end in a launch or `no_route` within 260 decisions; 10 of them never ended in 1,500 decisions in the first version, nor on `main` in this set-up, whose search finds the crossing in one slice.
   - Charging every resume, as suggested, also ends it but costs most of the gain in the depth 17 visit (`no_route` 142 to 138). The charge applies only where no other limit does.
   - Ground lost in a dodge is **not** subtracted from the idle count. The charge already bounds the loop, and the change would also move the replan and narrow-check timers in every lava room. Not measured.
2. **Attempt count wiped (medium): fixed.**
3. **`interrupt()`, expiry, dropping the pause: done.**
4. **Knockback rule: comment corrected and rule limited to lava rooms.** On the 46 Tartarus and Elysium visits of live087 and live095 (18,278 decisions) the replay now changes nothing.
5. **Tests: 21 deliberate faults, all caught**, including every one listed in the review.

## Evidence
"Before" is `origin/main` at a4a1f60, "after" is that plus this branch.

### Open-loop replay, all Asphodel visits of live084 to live096
Recorded observations and applied inputs are fed to both versions. **This shows what is pressed, not that play improves.** 114 visits, 64,205 decisions. live085 has no input log and no Asphodel rows; live088 and live091 have no Asphodel visits. "Crossing dashes" are dashes pressed while following the approach. `no_route` counts decisions following the approach.

| Run | Visits | Decisions | Changed | Crossing dashes | All dashes | `no_route` |
|---|---|---|---|---|---|---|
| live084 | 13 | 8,349 | 21 | 12 / 12 | 194 / 194 | 292 / 284 |
| live085b | 7 | 5,082 | 47 | 5 / 6 | 105 / 106 | 744 / 750 |
| live086 | 5 | 3,281 | 3 | 0 / 0 | 72 / 72 | 25 / 25 |
| live087 | 9 | 5,655 | 37 | 8 / 7 | 147 / 146 | 85 / 85 |
| live089 | 23 | 11,312 | 57 | 23 / 22 | 229 / 228 | 260 / 239 |
| live090 | 11 | 4,847 | 14 | 3 / 2 | 80 / 79 | 60 / 57 |
| live092 | 3 | 1,565 | 27 | 2 / 2 | 41 / 41 | 61 / 34 |
| live093 | 17 | 9,597 | 28 | 24 / 24 | 214 / 214 | 101 / 99 |
| live094 | 2 | 861 | 29 | 1 / 2 | 10 / 11 | 3 / 2 |
| live095 | 8 | 4,246 | 68 | 8 / 8 | 73 / 73 | 353 / 357 |
| live096 | 16 | 9,410 | 203 | 7 / 8 | 242 / 243 | 235 / 175 |
| **All** | 114 | 64,205 | 534 | 93 / 93 | 1,407 / 1,407 | 2,219 / 2,107 |
| B_Combat06 d17 | 1 | 801 | 176 | 2 / 3 | 19 / 20 | 142 / 91 |

(before / after.) Counting `no_route` on every decision, whether or not the approach was followed: 3,361 / 3,205 overall, 193 / 120 in the depth 17 visit.

**Every visit where `no_route` rises:**

| Visit | `no_route` | Why |
|---|---|---|
| live085b B_Combat01 d22 | 677 / 683 | An earlier route failure moves the 48-decision idle replan from decision 598 to 614. |
| live095 B_Combat07 d18 | 186 / 192 | The idle replans come 3 decisions sooner, from slightly different poses, and their searches end sooner without a route. |
| live087 B_Combat05 d17 | 80 / 81 | The crossing is kept, so it reaches the cap of 24 attempts at decision 579, where the old code had started a new count. One more decision when a dodge carries the hero out of reach. |
| live096 B_Combat06 d19 | 13 / 14 | A crossing kept through a dodge is then out of reach, one decision; the old code had already dropped it. |

The reviewer's 113 to 126 for live087 B_Combat05 (crossing dashes 5 to 3) is **not reproduced**. This harness gives 80 / 81 (83 / 84 on every decision), crossing dashes 7 / 6, for the first version and this one alike. Leaving out elapsed frames, bank taps or the applied inputs did not give those figures either: 85 / 85, 80 / 81 and 525 / 348. The two harnesses should be compared.

### Closed loop, B_Combat06 at depth 17
Recorded enemies and waves, simulated hero, so the enemies do not react to it. 27 starts, up to 60 s each. Starts overlap in the recording and single runs diverge widely.

| | Before | After |
|---|---|---|
| Crossed | 17 | 18 |
| Mean time to cross or end | 29.5 s | 26.8 s |
| Sword range reached | 14 | 14 |
| Hits | 329 | 299 |
| Lava entries | 9 | 13 |
| Dashes ending in lava | 0 | 2 |
| `no_route` | 250 of 4,464 | 83 of 4,541 |

Only `no_route` moves clearly. Both dashes that ended in lava were reflexes with no route held (one left lava the hero had been knocked into, one dodged a wave while being pushed); no crossing dash did. The rise in lava entries is not explained and may be noise.

Three starts run for up to 120 s went the other way: crossed 3 / 3, mean 18.0 / 33.1 s, sword range 3 / 2, hits 36 / 69. The first version's result on the same starts (crossed 2 / 3 in its favour) did not survive the merge of `origin/main`, so neither should be relied on.

## Verification
- `tests/test_crossing_persistence.py`: 28 pass.
- Full suite in 4 parts: 619, 854, 688 and 573 passed; 10, 0, 0 and 13 skipped; no failures.
- `pyflakes scripts agent`: clean.
- No live test.

## Open issues (not fixed)
1. **Waves launched outside the view cause most simulated hits**: over 9 starts, 56 with the current cues against 15 with every wave visible (measured on an earlier version of this change). This is the work of the other branches and probably matters more for HP than this fix.
2. **Routes are still dropped near the bank when danger zones change** and the moving target has left the route's endpoint. The new search can pick a takeoff far away. Handoff 125's "finish the crossing" applies only while the zones stay the same. Left alone, as relaxing it touches safety.
3. `_wave_sidestep` gives up a dodge under way when its 150-unit guard reaches lava, and the route can then walk back into the lane (seen once in the simulator, ending in a hit).
4. The launch strip at this takeoff is only about 20 units wide, so lining up under fire stays slow. Not loosened.
5. live095's B_Combat07 (186 to 192) and live085b's B_Combat01 (677 to 683) keep high `no_route` counts for other reasons, not looked into.

# 152: Megagorgon petrifying shots in B_MiniBoss01
Status: DONE (offline; reviewed once, fixes below; no live check)
Owner: Claude (implementation)

## Goal

Cut what the Megagorgon's petrifying shots cost in `B_MiniBoss01` without losing damage output, or show that no policy change does.

## Decision

Change the policy. The shots are dead-reckoned from the drawn launch, and the hero dashes through them, or walks off, just before they land. He never gives up a swing or cast already chosen for it, but holds the next one for up to 0.24 s after such a dash. In closed-loop simulation on fresh seeds, HP lost per 1,000 enemy health removed falls from 25.6 to 10.9, with landed swings unchanged. **This is a simulated result from a simulator that is poor on absolute cost. No live saving is claimed.** The first live visits decide (see "Live check").

## Diagnosis (`runtime/analysis/152/diag.py`, `state.py`, `far.py`, `timing.py`)

Recomputed from the logs. The pellet count takes a spread as six shots and a spray tick as one.

| Visit | Shots | Hits | Shot HP | All HP | Stone (s) | Median break free (s) | Gorgon alive (s) | Crusher alive (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live087 ep 14 | 75 | 41 | 55 | 125 | 10.9 | 0.54 | 61.5 | 63.2 |
| live089 ep 32 | 101 | 54 | 108 | 143 | 11.8 | 0.54 | 66.6 | 43.2 |
| live090 ep 17 | 50 | 29 | 49 | 87 | 7.3 | 0.53 | 30.4 | 38.2 |
| live093 ep 16 (died) | 143 | 93 | 185 | 261 | 17.9 | 0.53 | 109.9 (survived) | 58.9 |
| live093 ep 31 | 37 | 23 | 46 | 59 | 4.7 | 0.53 | 36.8 | 42.2 |
| **Total** | **406** | **240** | **443** | **675** | **52.6** | | | |

- The first three visits match handoff 150 (212 HP). live093 ep 16 gives 185 (74 spread), not 187 (76).
- 59% of shots hit. Share of shot HP by what the hero was doing: already stone 34%, walking 28%, standing 26%, attacking 9%, special 2%.
- HP by range at impact: 75 below 150 units (including one hit with no listed Gorgon), 119 at 150-300, 72 at 300-450, 99 at 450-600, 78 beyond. No range is safe.
- Breaking free takes five presses, one per 0.1 s decision, so about 0.53 s. The policy cannot press faster.
- **Target.** Swings landed on the Gorgon 155 times and on the Crusher 86. The kill order already puts the Gorgon first. It died first in three of five visits.
- The Crusher can be hit for about 2.3 s of each 4.4 s cycle. Swings within 120 units of it mostly miss (9 of 76 landed), because it is airborne over the hero.
- A lone Gorgon was out of reach for 17.7 s (live089) and 30.9 s (live093 ep 16), mostly hovering over lava.

**Live shot positions:** still not available. `docs/game_state_reference.md` section 3 finds only `ProjectileExists` (by name), `GetProjectileProperty` (owner and weapon), and launch and death events. A search of the game scripts found no call that lists projectile IDs or positions.

**The flight can be estimated instead:**
- Flying each logged launch along the recorded hero path (450 units/s, 75 degrees/s, 2 s, contact at 30) gives 241 hits against 240 recorded (`calib.py`). The contact radius was fitted on these same five visits, so this is not an independent check.
- What the shipped estimate knows at decision time is in "Estimate" below.

## First candidates (before the review; visits 087, 089 and 093 ep 16; 32 seeds, or 24 where marked *)

HP/1k is all HP lost (shots at 2, touchdowns at 16) per 1,000 enemy health removed.

| Candidate | HP/1k | Shot HP | Stone (s) | Landed swings/s | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| origin/main | 27.8 | 114 | 13.6 | 0.57 | |
| Timed dash only | 14.5 | 51 | 6.6 | 0.52 | helps |
| Timed dash, never instead of a swing | 12.7 | 44 | 5.5 | 0.62 | helps more |
| Walk only | 17.0 | 61 | 8.1 | 0.59 | helps |
| Dash and walk | 9.9 | 29 | 3.9 | 0.58 | both parts needed |
| **Dash and walk, never instead of a swing*** | **8.9** | **27** | **3.4** | **0.67** | **chosen** |
| Dash and walk, walk may replace a swing* | 10.7 | 29 | 3.9 | 0.52 | worse |
| Dodge only while a touchdown is due* | 23.4 | 88 | 10.2 | 0.63 | too little |
| Two escape presses per decision* | 23.5 | 96 | 7.9 | 0.67 | small; needs a controller change |
| Dash, ignoring the airborne Crusher | 15.9 | 56 | 7.2 | 0.50 | no gain over the dash |
| Dash, Gorgon only | 18.6 | 45 | 5.8 | 0.47 | touchdowns double |

- Staying close is only a tie-break between equal escapes. I did not test a separate "stay behind" policy: 132's flank covers it.
- Dash lead 0.2 or 0.45 s instead of 0.3, and other thresholds, gave 14.6-16.3 for the dash alone, so the settings are not finely tuned.

**What differs from 132 and 132b.** 132 walked to a flank on the pose, without room geometry. 132b turned shots into danger zones for the shared dodge, which also held the hero off his attacks. Here nothing happens until a shot is predicted to land. The response is scored by flying the shots against each escape, the dash is timed to its 0.24 s of invulnerability (`RushWeaponInvulnerable`), and swings are never replaced.

## Change

- `agent/policy/petrify_shots.py` (new): the estimate. A first launch is read as a spread and a spray at half weight each until a second tick, or its absence within 0.45 s, settles it.
- `agent/policy/heuristic.py`: `_dodge_petrify`, run just before `_guard_touchdowns`, so 150's guard has the last word, and `_hold_for_petrify_dash`.
- `scripts/megagorgon_metrics.py` (new): the live check.
- Only for `HitAndRunUnit*` in `B_MiniBoss01`. No mod change. The policy reads only `obs`.

## Review findings on 63ee4ef

| # | Finding | Checked | Fix |
| --- | --- | --- | --- |
| 1 | The dodge replaces a touchdown escape | Confirmed through `policy.act` in all 12 layouts tried | While he is inside a remembered footprint (radius plus 40) the chosen escape stands |
| 2 | A swing or cast ends the dash's invulnerability | Confirmed, see below | Swings, casts and specials held for 0.24 s after a petrify dash, at most 3 decisions |
| 3 | Overrides other passes | Confirmed for stall recovery, casts and mapped pits in tests; the rest by inspection | Yields to spawn holds and walks, stall recovery, escalation holds, sword chains and emergency moves. Candidates pass the pit, fuse, ranged, lava and walk checks, and the full-length bank check when a short pulse is replaced. Interrupts the approach and clears the skirt trail. SPECIAL and CAST are never replaced |
| 4 | Volley tracking | Confirmed: idle second head, first pellet's weight, clock drift | Volleys settle per head and launch. Only a restart of `firedAgo` counts as a launch |
| 5 | Off-camera launches | Confirmed: nothing checked it | See "Visible information" |
| 6 | "147 of 159" | Confirmed: zero lead, and a prototype | Replaced by decision-time figures |

**Invulnerability (2).** The exposure units are right: 4,361 dashes x 0.24 s = 1,047 s of window. My recount from the same logs splits it as 995 s before any swing or cast and 51 s after one, with 6 and 25 hits (0.006 and 0.49 per second). The reviewer had 7 in 1,004 s and 24 in 43 s. Same conclusion.

### Variants (tuning visits 087, 089, 093 ep 16; 100 seeds each, 2000-2099; cancelling on)

Paired change against the fixed policy without that variant, 95% interval.

| Variant | HP/1k | Shot hits | Touchdown hits | Lava entries | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Keep the touchdown escape while inside | -0.49 ± 0.49 | +0.10 ± 0.72 | -0.15 ± 0.12 | +0.01 ± 0.06 | **adopted** |
| Same, also within 105 units of it | -0.39 ± 0.59 | +0.81 ± 0.91 | -0.25 ± 0.13 | 0.00 ± 0.03 | no better overall |
| Dash out allowed, walks not | same as the first row | | | | a dash is never free there |
| No petrify dash while the Crusher is drawn airborne | +0.73 ± 0.71 | +2.97 ± 1.06 | -0.14 ± 0.15 | +0.03 ± 0.05 | worse |
| Same, only once airborne for 1 s | -0.28 ± 0.43 | +0.36 ± 0.67 | -0.12 ± 0.09 | +0.02 ± 0.04 | not clear; left out |
| A dash may replace a cast | -0.28 ± 0.25 | -0.05 ± 0.38 | -0.07 ± 0.07 | 0.00 ± 0.02 | too small; casts kept |
| Do not hold swings after the dash | +0.24 ± 0.77 | +0.36 ± 1.16 | +0.03 ± 0.18 | -0.01 ± 0.04 | no difference; hold kept for the recorded evidence |
| Do not yield to other passes | +0.12 ± 0.21 | +0.32 ± 0.46 | 0.00 ± 0.02 | 0.00 ± 0.03 | yielding costs nothing |
| Prefer a dry dash between near-equal escapes (0.1 shot) | -0.01 ± 0.07 | +0.04 ± 0.14 | 0.00 ± 0.00 | -0.03 ± 0.03 | **adopted** |

- "Airborne" was read from the drawn Crusher having left its last landing spot, never from a timer.
- The simulator ignores SPECIAL, so it cannot say whether releasing one would pay. It is left alone.

## Visible information (project rule 5)

`obs` has no camera position, so whether the head was exactly on screen **cannot be decided from `obs`**. The estimate uses a box around the hero at this room's zoom (0.85) with the scales of handoff 107, pulled in by 100 units for camera lag: 1,029 by 547 units. A launch outside it starts no estimate, also if the head comes into view later.

Of the 216 recorded launches (one spread counts once):

| Box | Dropped |
| --- | ---: |
| Hero-centred, not pulled in or by 50 | 0 |
| **Hero-centred, pulled in by 100 (used)** | **7** |
| View held inside the room's camera clamps, not pulled in | 0 |
| View held inside the room's camera clamps, pulled in by 100 | 17 |
| The mod's inset for traps (800 by 400) | 21 |

So under both camera models every recorded launch was on screen. How the clamps move the real camera is still open in `docs/knowledge/camera_view.md`. The box accounts for most of what the fixes cost: without it, simulated HP/1k on the tuning visits is 9.8 instead of 10.4.

## Estimate (`estnow.py`, shipped module, decision time)

Every 0.1 s on the recordings, the estimate is asked about the action he was holding, using nothing later. An alert is at least 0.6 expected shots within 0.8 s.

| Visit | Alerts | Followed by a hit within 0.85 s | Base rate | Impacts on a free hero | Alert at least 0.1 s before |
| --- | ---: | ---: | ---: | ---: | ---: |
| live087 ep 14 | 100 | 39% | 24% | 30 | 70% |
| live089 ep 32 | 97 | 80% | 28% | 33 | 76% |
| live090 ep 17 | 32 | 100% | 25% | 14 | 86% |
| live093 ep 16 | 178 | 82% | 27% | 62 | 94% |
| live093 ep 31 | 47 | 60% | 19% | 19 | 68% |
| **All** | **454** | **71%** | **25%** | **158** | **82%** |

The reviewer measured 74% and 86% on 63ee4ef. I get 73% and 86% for that version; the drop to 82% is the camera box. live087 is weak: most alerts there were false.

## Closed-loop result on the final code (100 fresh seeds per visit, 20000-20099, cancelling on for both)

Each cell is origin/main -> branch, mean per fight. HP/1k is all HP lost (shots at 2, touchdowns at 16) per 1,000 enemy health removed.

| Visit | HP/1k | Paired change, 95% | Shot hits | Stone (s) | Landed swings | Median longest gap (s) | Touchdown hits | Lava entries |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 087 ep 14 | 29.4 -> 12.5 | -17.0 ± 1.5 | 58.8 -> 16.8 | 13.7 -> 4.1 | 72.6 -> 71.2 | 3.6 -> 3.7 | 1.67 -> 1.72 | 0.01 -> 0.02 |
| 089 ep 32 | 19.7 -> 8.2 | -11.5 ± 1.4 | 40.0 -> 12.8 | 9.7 -> 3.1 | 34.8 -> 35.0 | 5.0 -> 5.4 | 1.03 -> 0.91 | 0.03 -> 0.08 |
| 093 ep 16 | 32.2 -> 12.4 | -20.8 ± 3.9 | 65.3 -> 20.8 | 15.8 -> 5.1 | 47.3 -> 47.1 | 5.5 -> 7.0 | 1.40 -> 1.14 | 0.01 -> 0.14 |
| *held out* 090 ep 17 | 14.6 -> 7.8 | -6.8 ± 1.0 | 27.9 -> 8.6 | 6.7 -> 2.1 | 35.5 -> 35.3 | 3.4 -> 3.9 | 0.97 -> 1.30 | 0.02 -> 0.06 |
| *held out* 093 ep 31 | 32.7 -> 13.8 | -19.4 ± 3.1 | 67.5 -> 22.5 | 16.4 -> 5.4 | 56.2 -> 55.2 | 5.0 -> 6.9 | 1.36 -> 1.34 | 0.01 -> 0.05 |
| **All** | **25.6 -> 10.9** | **-15.1 ± 1.2** | **51.9 -> 16.3** | **12.5 -> 4.0** | **49.3 -> 48.8** | **4.3 -> 4.8** | **1.29 -> 1.28** | **0.02 -> 0.07** |

- The gain does not disappear with cancelling on. It hardly changes, because neither origin/main nor the fixed policy often swings inside the window (0.0 and 0.1 times per fight; 63ee4ef did 4.5 times).
- Against 63ee4ef (10.2 HP/1k on these seeds), the fixes cost 0.7 ± 0.6 HP/1k: shot hits +2.4 ± 0.8, touchdown hits -0.08 ± 0.13, lava entries -0.02 ± 0.04.
- Intervals cover seeds, not simulator error. "Held out" is not fully blind: the simulator was calibrated on all five visits.
- Fights that hit the 200 s cap: 41 of 500 on origin/main, 29 of 500 on the branch.

**Still worse than origin/main:** lava entries +0.05 ± 0.03 per fight, median longest gap +0.5 s, touchdown hits +0.33 ± 0.26 in live090 (none overall), and nearly three times as many dashes (11.5 -> 31.2).

### With the simulated physics or the estimate wrong (24 fresh seeds per visit, 30000-30023, all visits)

| Simulated physics | HP/1k, origin/main -> branch |
| --- | ---: |
| As modelled | 25.5 -> 10.1 |
| Dash gives no invulnerability | 31.1 -> 15.8 |
| Input delay 0.15 s instead of 0.05 s | 39.2 -> 21.3 |
| Contact radius 45 | 29.9 -> 14.5 |
| Turn rate 110 degrees/s | 32.2 -> 12.6 |
| Spray scatter doubled to ±45 degrees | 20.2 -> 8.0 |
| Shot speed 550 | 24.1 -> 11.6 |
| Delay 0.1 s, radius 45, turn 110, `firedAgo` 0.05 s late, together | 44.5 -> 24.6 |

| Estimator error (origin/main 25.5, branch 10.1) | HP/1k |
| --- | ---: |
| Shots assumed 0.2 / 0.4 s late | 11.8 / 15.3 |
| Facing wrong by 20 / 45 degrees | 11.5 / 16.1 |
| Speed assumed 300 | 14.1 |
| No dash / no walk | 17.3 / 11.9 |

With 0.15 s input delay, the review saw lava entries rise from 2.35 to 4.68 per fight on 63ee4ef. On the new seeds: origin/main 3.71, 63ee4ef 4.36, final 3.78. That setting still costs both policies several lava entries per fight.

### Does the simulator reproduce the recordings?

**It is poor on absolute cost.** It overstates the shot HP of live087 ep 14 (55 recorded, 118 simulated) and live093 ep 31 (46, 135), and understates live093 ep 16 (185, 131). The recorded hit rate is 0.59, simulated 0.49. Use only the comparison between policies. The recordings also predate 150, so touchdown hits are not comparable.

Simplifications:
- Enemy behaviour follows `EnemyAI.lua`, with timings read from the logs. The Gorgon's flight is a straight line inside the area Gorgons were seen in, and its chance of crossing lava is set per visit from the recording.
- All non-cast damage is an average per landed swing. Casts recharge on a timer. SPECIAL, knockback, boon effects, the live navigator, lava damage and lava splash are left out.
- The hero cannot die.
- The simulator and the estimate share the homing numbers and a contact radius fitted on the same visits.

## Open-loop replay (`replay.py --full`, live084-live095, origin/main against branch)

| | Changed / decisions | Swings old -> new | Dashes old -> new |
| --- | ---: | ---: | ---: |
| live087 ep 14 | 61 / 522 | 118 -> 117 | 14 -> 22 |
| live089 ep 32 | 46 / 464 | 100 -> 99 | 11 -> 21 |
| live090 ep 17 | 12 / 314 | 66 -> 65 | 9 -> 14 |
| live093 ep 16 | 87 / 704 | 153 -> 150 | 16 -> 34 |
| live093 ep 31 | 33 / 339 | 72 -> 72 | 11 -> 16 |
| **Inside the room** | **239 / 2,343** | **509 -> 503** | **61 -> 107** |
| **Outside the room** | **0 / 178,741** | | |

- The longest run without a swing is unchanged in every visit.
- Dashes made during a drawn shadow fell from 44 to 36; those landing outside the blast went from 38 to 31. Decisions whose step ends inside a drawn blast rose from 112 to 119.
- live085 has no recorded inputs.

## Live check

`python scripts/megagorgon_metrics.py LOG.jsonl...` prints, per visit: shots fired, hits, hits per shot, dashes, stone time, touchdown hits, lava entries and the longest time without a swing while a target was in sword reach. A Crusher in the air does not count as in reach. For each dash the estimate says a shot reached, it prints whether it hit and whether he had already swung or cast.

| | Threshold |
| --- | --- |
| Evidence needed | at least 3 visits and 150 shots |
| Keep | 0.40 hits per shot or less |
| Undecided | between 0.40 and 0.50 |
| Revert | 0.50 hits per shot or more |
| Revert at once | more than 4 touchdown hits in a visit, a gap over 15 s, or no swing or cast for over 35 s in one visit or over 15 s in two |

The old recordings give 0.59 (240 of 406), longest gap 8.3 s, and a longest time without any swing or cast of 3.1, 7.4, 2.4, 31.4 and 2.2 s. They would also trip the touchdown limit (5 hits in live087 ep 14), but they predate 150. Only eight of their dashes met a predicted shot: none hit, five of them with a swing or cast in the window.

## Verification

- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2192 passed, 23 skipped.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` and `git diff --check`: clean.
- `tests/test_megagorgon_shots.py`: 37 tests, 24 of which fail on 63ee4ef, with at least one for each of findings 1 to 5. All five have a test through `policy.act`; the other volley tests for 4 drive `PetrifyShots` directly, because their result is a shot's weight.
- `tests/test_megagorgon_metrics.py`: 3 tests of the live check.
- Not covered by a test: yielding to an escalation hold, and the bank check after a short pulse. A reviewer forced the escalation hold in a replay and saw no dodge; the bank check is by inspection only.
- Scratch scripts and outputs are in the main checkout's `runtime/analysis/152/` (`sweep.py`, `final2.txt`, `robust2.txt`, `replay_out2/`). The game was not touched.

## Open

- Only a live visit can confirm the HP saving, that a dash passes through real shots, and that dashing nearly three times as often does not strand him.
- **Mod (not changed):** exporting which volley was fired would remove about 0.3 s of doubt at each launch, and a camera position would settle "Visible information". A player sees both, so they look allowed by rule 5. For the lead to decide.
- Two escape presses per decision would cut stone time, but needs a controller change.
- A lone Gorgon over lava is the longest time out of reach. That is approach code, so I left it.

## Second review and lead fixes (2026-12-19)

Two fresh Claude sessions reviewed 4988533 (Codex ran out of usage): one "approve", one "approve with changes", neither blocking a supervised live trial. One re-scored the alerts at the real decision times: 68.5% of 343 followed by a hit, 80% of 145 impacts warned, close to the figures above.

Fixed by the lead:

- A later spray tick took the newest volley number of any head, so with two Megagorgons one head's shots could be deleted with the other's. Each head now keeps its own number. This room spawns one, so no result above changes.
- The live check measured the swing gap only with a target in reach, so it could not see a hero kept away from the fight. `megagorgon_metrics.py` now also prints the longest time without a swing or cast at any distance, with the limits above, and how many touchdown hits came within 0.9 s after a dash (12 of 14 in the old recordings, before this dodge existed, so compare shares).
- The hold's cap is five decisions, enough for 0.24 s at one frame each.
- Tests for each yield and veto, set just before the dodge decides.

Left open, to watch live: a petrify dash can use up the dash a touchdown needs (6 recorded decisions in replay); shots a dash is already passing through still count as a threat on the next decision; walk dodges sometimes reverse direction; a spray cut to one tick counts as six shots in the live check. Of 58 petrify dashes in replay, 34 had a recorded hit inside the protected window.

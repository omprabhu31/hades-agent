# 152: Megagorgon petrifying shots in B_MiniBoss01
Status: DONE (offline; no live check)
Owner: Claude (implementation)

## Goal

Cut what the Megagorgon's petrifying shots cost in `B_MiniBoss01` without losing damage output, or show that no policy change does.

## Decision

Change the policy. The shots are dead-reckoned from the drawn launch, and the hero dashes through them, or walks off, just before they land. He never gives up a swing for it. In closed-loop simulation, total HP lost per 1,000 enemy health removed falls from 25.1 to 10.3, with swings unchanged. **This is a simulated result. No live saving is claimed.**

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
- Flying each logged launch along the recorded hero path (450 units/s, 75 degrees/s, 2 s, contact at 30) gives 241 hits against 240 recorded (`calib.py`).
- Using only `obs` (pose, facing, `firedAgo`, hero position), the estimate foresees 147 of 159 recorded impact moments, and 138 of its 158 predictions were real: recall 0.92, precision 0.87 within 0.25 s (`estcheck.py`). This check does not use the simulator.

## Candidates (visits 087, 089 and 093 ep 16; 32 seeds, or 24 where marked *)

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

- `agent/policy/petrify_shots.py` (new): the estimate. The first launch is read as a spread and a spray at half weight each until a second tick, or its absence within 0.45 s, settles it.
- `agent/policy/heuristic.py`: `_dodge_petrify`, run just before `_guard_touchdowns`, so 150's guard has the last word. Each heading passes the wall, pit, trap, lava and touchdown checks. It leaves swings, lava exits and chosen dashes alone.
- Only for `HitAndRunUnit*` in `B_MiniBoss01`. No mod change. Only `obs` is read.

## Closed-loop result on the final code (`sim.py base+branch`, 60 new seeds per visit)

Each cell is origin/main → branch, mean per fight.

| Visit | HP/1k | Hits | Stone (s) | Landed swings | Median longest gap (s) | Touchdown hits | Lava entries |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 087 ep 14 | 29.5 → 12.6 | 61.1 → 16.6 | 14.4 → 4.2 | 71.2 → 70.0 | 3.7 → 3.8 | 1.38 → 1.77 | 0.02 → 0.05 |
| 089 ep 32 | 18.6 → 7.8 | 39.0 → 10.5 | 9.6 → 2.7 | 34.7 → 34.0 | 5.3 → 5.5 | 0.82 → 1.07 | 0.02 → 0.02 |
| 093 ep 16 | 30.1 → 12.1 | 61.9 → 16.4 | 15.0 → 4.1 | 47.6 → 47.7 | 5.8 → 6.1 | 1.20 → 1.62 | 0.02 → 0.12 |
| *held out* 090 ep 17 | 13.6 → 7.3 | 26.2 → 8.1 | 6.3 → 2.1 | 35.2 → 35.2 | 3.6 → 4.2 | 0.88 → 1.23 | 0.02 → 0.03 |
| *held out* 093 ep 31 | 34.3 → 11.9 | 67.8 → 18.2 | 16.5 → 4.6 | 55.3 → 55.0 | 5.3 → 6.7 | 1.67 → 1.33 | 0.05 → 0.22 |
| **All** | **25.1 → 10.3** | **51.2 → 14.0** | **12.4 → 3.5** | **48.8 → 48.4** | **4.3 → 4.9** | **1.19 → 1.40** | **0.02 → 0.09** |

- Paired change in HP/1k, 95% interval: tuned visits -15.6 ± 1.9, held out -14.9 ± 2.9. The interval covers seeds, not simulator error.
- Landed swings per second: +0.01 ± 0.03.
- "Held out" is not fully blind. Settings were chosen on the other three visits, but the simulator was calibrated on all five, and one early 12-seed run showed the all-visit total.

**Got worse:** touchdown hits +0.21 ± 0.19 per fight (about 3 HP), probably because the dash is sometimes still recharging when a shadow appears (not traced). Lava entries +0.06 ± 0.04. Median longest gap without a landed swing +0.6 s.

**With the simulated physics wrong** (12 seeds, tuned visits, HP/1k, origin/main → branch):

| Change | HP/1k |
| --- | ---: |
| Dash gives no invulnerability | 28.7 → 15.9 |
| Input delay 0.15 s instead of 0.05 s | 35.2 → 17.9 |
| Spray scatter doubled to ±45 degrees | 20.4 → 8.2 |
| Turn rate 110 degrees/s | 33.2 → 12.3 |
| Turn rate 50 degrees/s | 20.8 → 7.9 |
| Contact radius 45 | 31.4 → 13.0 |
| Shot speed 550 | 25.1 → 11.3 |

### Does the simulator reproduce the recordings?

Roughly. Recorded → simulated origin/main, mean per visit: hit rate 0.59 → 0.49, shot HP 89 → 102, stone 10.5 → 12.4 s, swings 54 → 58. It overstates live087 ep 14 (55 → 122 shot HP) and live093 ep 31 (46 → 136), and understates live093 ep 16 (185 → 124). Use the comparison between policies, not the absolute HP. The recordings also predate 150, so touchdown hits are not comparable.

Simplifications:
- Enemy behaviour follows `EnemyAI.lua`, with timings read from the logs. The Gorgon's flight is a straight line inside the area Gorgons were seen in, and its chance of crossing lava is set per visit from the recording.
- All non-cast damage is an average per landed swing. Casts recharge on a timer. Knockback, boon effects, the live navigator, lava damage and lava splash are left out.
- The hero cannot die. Fights stop at 200 s: 27 of 300 on origin/main and 15 of 300 on the branch, mostly a lone Gorgon over lava.
- The simulator and the estimate share the homing numbers, which is why the recorded-hit check and the table above matter.

## Open-loop replay (`replay.py --full`, live084-live095, origin/main against branch)

| | Changed / decisions | Swings old → new | Dashes old → new |
| --- | ---: | ---: | ---: |
| live087 ep 14 | 63 / 522 | 118 → 118 | 14 → 22 |
| live089 ep 32 | 53 / 464 | 100 → 100 | 11 → 23 |
| live090 ep 17 | 12 / 314 | 66 → 66 | 9 → 14 |
| live093 ep 16 | 89 / 704 | 153 → 153 | 16 → 34 |
| live093 ep 31 | 30 / 339 | 72 → 72 | 11 → 16 |
| **Inside the room** | **247 / 2,343** | **509 → 509** | **61 → 109** |
| **Outside the room** | **0 / 178,741** | | |

- The longest run without a swing is unchanged in every visit.
- No Megagorgon-family enemy appeared outside this room in these logs. live085 has no recorded inputs.
- Dashes made during a drawn shadow fell from 44 to 36; those landing outside the blast went from 38 to 31. Decisions whose step ends inside a drawn blast rose from 112 to 120.

## Verification

- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2162 passed, 23 skipped.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` and `git diff --check`: clean.
- `tests/test_megagorgon_shots.py`: 10 tests through `policy.act`. Three fail on origin/main (spread dodged, spray dodged, launch seen while petrified). The other seven pass on both and guard what must not change: swings continue, 150's touchdown escape, other rooms, the approach.
- Scratch scripts and outputs are in the main checkout's `runtime/analysis/152/`. The game was not touched.

## Open

Only a live visit can confirm:
- that a dash passes through real shots. The scripts say so, but the logs hold only about five predicted contacts within 0.2 s of a dash;
- the real HP saving, and that dashing about three times as often does not strand the hero or cost more touchdowns;
- that the hero keeps swinging. Check the longest gap and the touchdown count first.

For the lead:
- **Mod (not changed):** exporting which volley was fired would remove about 0.3 s of doubt at each launch. A player sees one shot or six, so it looks allowed by rule 5.
- Two escape presses per decision would cut stone time, but needs a controller change.
- A lone Gorgon over lava is the longest time out of reach. That is approach code, so I left it.

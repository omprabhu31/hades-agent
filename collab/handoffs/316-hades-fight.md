# 316: Damage in the Hades fight

Status: DONE (merged 29 December 2026; reviewed twice and once more after the fixes; the last round of tests by the author, finished by the lead; the live check is open)

Owner: Codex

## Findings

The four `D_Boss01` visits lost 1,806 HP in 97 recorded hits. live119 lost 627 HP, live121 won after losing 492, live124 lost 231, and live125 won after losing 456. Those counts include damage paid by Death Defiance. Different builds, boons, helper draws and starting health make win rate and raw HP per fight poor stand-alone comparisons.

| Damage source | HP | Hits | Main explanation |
|---|---:|---:|---|
| Skull stone ring | 407 | 23 | Some stones burst outside confirmed view or at close range, and some known rings arrive during another dodge. The five Rail hits include two recorded dashes within the nominal protection window, so dash timing alone cannot explain them. |
| Homing skull | 263 | 9 | live119 accounts for six hits and 196 HP, before the 281 cast and ring work. In the three later fights each hit once. |
| Spin and mobility finisher | 240 | 7 | Preview is often available. The lunge still catches retreats and the dash can be spent too soon, including the paired ring and spin in live124. |
| Bident strike and strike/arc combinations | 308 | 11 | The ordinary thrust can have little visible warning after a fade. Several chained blows have no fresh pose, and the second arc can arrive after protection from the first dash. |
| Bow Shades | 177 | 20 | All in live121. Separate aim on each arrow and lack of a validated visible-shot row make a general salvo dodge a poor pursuit rule, as found in 286. Prioritising the shooters was already addressed by 301. |
| Grasping hands | 138 | 6 | A green urn broke in confirmed view 0.39–0.77 s before every matched hit. The policy had no response to the break. The stun can also interrupt the next movement or swing. |
| All-round beam | 92 | 7 | Five hits occurred within 430 units of Hades and two about 1,100 units away in one sweep. The near rays often left no usable gap, and the far pair landed after an earlier dash. |
| Other summoned enemies and refill ring | 181 | 14 | See the individual rows below for the later fights. |

Each hands source was matched by the urn's position relative to the hero, its disappearance while in view in adjacent samples and the time needed for the blast to reach him. The six leads were 0.627 and 0.765 s in live121, and 0.715, 0.638, 0.561 and 0.386 s in live125. The damage events identify the weapon but do not carry its source position, so precise urn attribution is inferred. `Game/Units/Enemies.sjson` defines the drawn urn death graphic and the death weapon. `Game/Projectiles/EnemyProjectiles.sjson` defines the 0.3 s fuse, 800 units/s blast, 380-unit reach, vertical scale 0.55 and one-second stun. The bridge already lists the urn as a breakable and omits it once destroyed. The ground-warning export contains no urn rows.

Sampled the arena clips around the logged hits. The visible details include bow fire from across the arena, the green rings overtaking the Rail, the orange beam spokes and pillar shadows, and the green hands sweeping the ground after nearby urns break. Joined clips include segment padding and the archived clip clock is approximate. Use the bridge clock for lead measurements, especially for the bow volleys where consecutive arrows can be closer together than the clip alignment error.

## Change

In `D_Boss01`, remember an urn only while its place is in the drawn inset. Its disappearance from two usable views at most 0.25 s apart supplies the break cue. A missing observation or a camera exit supplies no cue. The entire ellipse stays guarded for 1.30 s after the break, the fuse plus the blast duration. The 800 units/s front speed helps attribute recorded hits, but does not release a live footprint. At live121 4211.020, the agent was hit 0.627 s after the break, roughly 0.12 s after the front would have passed its observed position. The hit data corroborate danger behind the front and do not establish its full duration.

The walk uses the ordinary evade check with the dash reserved, including when a preferred approach from within 600 scaled units would enter the ellipse. Other attacks take priority when due or when the hero is exposed, including melee wind-ups whose zones would otherwise be omitted until they are closer to release. A blocked retreat returns control to the fight. No bridge export was required.

## Experiments

- Replayed the current policy at the recorded input-frame IDs in four boss-room cuts, with the recorded movement/button fed back after each decision. The policy sees the normal observation, elapsed bridge frames and the usual gated shot view. Damage, camera time and timestamps are used for analysis. This pairs decisions at identical poses and locations, so it can show a response and its lead, but cannot show the resulting path or HP saved. Live snapshots identify their source trees as dirty, and the replay does not recreate the exact live binary, controller timing or unstick wrapper.
- Tested replacing the close 360-degree spokes with one radial escape while inside the existing merged area. At 4268.980 in live121 this supplied a dash 0.078 s before the impact; at 2736.885 in live125 its extra dash came only 0.016 s before contact. The two outer hits had no changed decisions in the last 0.8 s. In a 36-seed mixed model together with the early urn rule, total HP/min changed by +1 (paired standard error 92), beam HP/min by +90 (SE 86) and swings/min by −1.94 (SE 1.35). The radial rule was discarded.
- The early urn rule lowered hands damage in the same 36-seed model by about 70 HP/min. With that rule alone, other damage rose and swings fell by 2.84/min (SE 1.35). The first, deliberately frequent urn model also lost 5.52 swings/min (SE 1.67) with both changes. The retained candidate waits until the ordinary dodges have cleared and uses a reserved-dash walk only.
- The final model is a 28 s minimum slice of the lower second bar, using the existing `tests/offline_hades_fight.py` with paired seeds 31696–31743. An urn appears 0.45 s before breaking at a simulated offset from the hero. Event spacing is 8–14 s, an approximation from the observed breaks, and the model suppresses movement and attack for one second after a hands hit. The beam uses the barrel offset and map occlusion. Mean hands HP/min was 71 to 46, paired change −24.61 (SE 7.64). All damage was 1,251 to 1,191 HP/min, paired change −64.74 (SE 68.60). Landed swings were 32.2 to 30.7/min, paired change −1.63 (SE 0.87); damage per landed swing was 38.80 to 38.81. Those estimates leave the total damage and offence trade-off uncertain. Beam damage is far greater than in the live sample, urn placement is synthetic, and the model omits the live weapon/boon mix and helper fights.
- The initial commit's replay changed 0/1,369, 11/1,711, 0/1,000 and 21/2,604 decisions in order of session, with no changed dash. Three idle-to-attack changes came after recorded hits in live125. The replay fed back the live input, so these do not count as attack gains. Five of six recorded hands hits had an earlier altered decision, which does not establish saves.
- Review revision versus `c755193f`: 0, 9, 0 and 33 changed decisions over the same four visits, with no changed dash. At live125 2778.938 it rejects the inbound south walk at 0.359 and 0.251 s before the hit. The recorded positions lie 475 and 379 scaled units from the urn as the hero approaches. The initial implementation only reacted once he was already inside or near the active front. Six baseline attack inputs become other actions across the replay. Three baseline idle-to-attack changes are also observed, but an open-loop attack input measures neither landed swings nor the effect of avoiding a stun. The model above describes the initial rule, with the opening and blast persistence revised here.
- Re-ran the 48 paired seeds against the policy before the urn rule, using the full one-second blast in the model and the reviewed urn policy in isolation from part B. Hands damage was 81 to 39 HP/min, paired change −41.76 (SE 8.75). Total damage was 1,276 to 1,218 HP/min, paired change −65.45 (SE 72.91). Landed swings were 31.5 to 31.4/min, paired change −0.15 (SE 0.99). The script is `model-review-A316.py 31696 48 cover`. These figures replace the original model as evidence for the revised urn rule.

## Live check

Use the next Heat 0 fights that reach the second bar to collect at least 20 confirmed visible urn breaks within 450 scaled units of the hero at the break, with comparable weapons. Count damage and confirmed stuns per event, retain the clips and inspect any apparent cancelled dodge. Pass with at most 3 hands hits and 70 HP in the first 20 comparable breaks, and at least 90% of baseline landed swings per active second-bar minute. Revert at 6 or more hits, 138 HP or more, a greater than 10% drop in swings across two comparable visits, or a verified suppression of an existing dash. Results between the pass and revert gates need more observation.

The historical near-break sample is six events, with five matched hits for 119 HP. The remaining live121 hit came after an urn beyond 450 scaled units at the break. Report such walk-ins separately, outside the near-break denominator.

## Reproduction

Run the local analysis from the worktree under `lockf -k runtime/analysis/one.lock nice -n 19 /opt/miniconda3/envs/hades/bin/python -B`. The scratch directory `runtime/analysis/316/` contains the single-pass boss cuts, `replay316.py live119 live121 live124 live125`, `audit316.py live121 live124 live125`, `metrics316.py live119 live121 live124 live125`, `contact-all316.py live121 live124 live125` and `model-stun316.py 31696 48 cover`. No recordings or raw logs belong in the branch.

`-m pytest -q tests/test_styx_fights.py tests/test_hades_helpers.py` passed 147 tests for the first commit and 154 for the urn review. With the original Styx policy substituted in the same entry point, the urn regression failed at the movement assertion. It attacked in place where the new policy walked west. `-m pyflakes scripts agent tests/test_styx_fights.py` was clean for the first commit. The full suite is for the lead.

## Review follow-up B: dash protection near walls

At live121 4238.394, 0.111 s before the first arc hit, W, NW, SW and S failed the full-length terrain check. The four remaining headings scored below the current clearance, which was 0.813. The best full landing was SE at 0.811. S could advance 60 units and improve clearance to 0.888 before the wall. At live125 2768.765, 0.142 s before the mobility hit, E through W on the north side failed full-length terrain; SW, S and SE made clearance worse. NW could advance 60 units and improve clearance from 0.606 to 0.637. The traces identify terrain and the requirement to improve the landing as the blockers. Neither decision was lost to dash cooldown.

When the normal escape fails, a single due, still-pending Hades melee footprint can use a dash along an improving short path into a mapped wall. The full heading must stay clear of pits, traps and fuses. The fallback is withheld while a beam, known live ring, imminent visible stone burst, hands or drawn shot can interfere. The wall may stop movement inside the footprint, so the expected benefit comes from pressing in time for protection. The ordinary dash search retains first choice. Before asking for the wall-stopped dash, walk if the normal walk guard passes and the walk clears the footprint before contact, allowing 0.02 s for input and timing error.

Replayed all 6,684 decisions on identical recorded inputs with and without the fallback. It selected S+dash 0.111 s before the first arc and NW+dash 0.142 s before the mobility hit. The original follow-ups were SE+dash 0.008 s before the first arc and SW+dash 0.069 s after the mobility hit. Both of those later presses gave way to the newly earlier dash in the same attack. There were zero dash changes outside those two windows. At live121 4238.394 the nominal protection covers only the first arc, a 30 HP hit. The next arc landed 0.396 s after the earlier press, outside that protection. A different path after the dash and the controller's actual protection still need live validation.

| Fight | Decisions marked due and ready that returned no dash, before → after | Recorded hits within a nominal dash window, before → after |
|---|---:|---:|
| live119 | 11 → 11 | 3 → 3 |
| live121 | 46 → 45 | 5 → 6 |
| live124 | 4 → 4 | 2 → 2 |
| live125 | 50 → 48 | 2 → 3 |

The first column counts decisions across all threats marked due by Styx, including cases ineligible for the wall fallback. The second counts dash orders 0.05–0.29 s before the recorded hit on its original trajectory. The contact and terrain traces are in `trace-short-A.jsonl`. Re-run the comparison with `review-B316.py live119 live121 live124 live125` in the same scratch directory and locked environment.

After both review commits, 157 focused tests passed and Pyflakes was clean. The earlier test attempt used a read-only readiness property as fixture setup. The final fixture establishes readiness through the normal policy state.

The last review added direct checks for the wall-dash offer and for each guarded escape condition, including shallow positions that can walk clear. With the integration branch applied, the paired replay still moved only the same two dashes. The fallback uses the ordinary Styx due flag, so 311's input hold takes effect after either dash.

For a live pass, log at least five eligible wall-limited melee dodges with an open short path and inspect the corresponding clips. At least four should produce a dash 0.05–0.29 s before contact or clear the blow without needing the protection. Revert after any confirmed fallback into a pit, ring or beam, or if two of the five confirmed timely presses still fail because the wall stops the dash. Compare the same melee windows before and after, including the next hit in a combo.

## Individual hit audit

Time and lead are game seconds. The cue column reports bridge-visible poses and objects, and the nearest fitting source for rings and urns. It gives first detection within the searched window, so a cue already present at the start has at least that much lead. Input directions are compass points and each input's number is its lead before the hit. Baseline `due` and `dash ready` list the open-loop policy decisions in the last 0.30 s. They are diagnostic values, separate from the recorded input on the same row. A dash input can land early, land late, or become vulnerable before it clears the footprint. The available telemetry does not distinguish those outcomes on every hit.
### live121

| Hit time | Attack, HP | Cue and lead | Recorded inputs in last 0.40 s | Why it still hit |
|---:|---|---|---|---|
| 4116.515 | `HadesBidentStrike`, 30 | BidentFlurry_Start 0.32 s | idle 0.37, attack 0.27, idle 0.15, idle 0.05 | The flurry pose was between decisions and did not produce a timed dodge; due none, dash ready 0.27/0.15/0.05 |
| 4139.832 | `SwarmerMeleeSuperElite`, 10 | EnemyWretchSwarmerAttackCharge visible 1.59 s | W 0.39, W 0.27, SE+cast 0.16, attack 0.05 | Helper lane did not clear the recorded approach; due none, dash ready none |
| 4152.875 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowStart visible 1.76 s | idle 0.30, idle 0.20, idle 0.09 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready none |
| 4154.690 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowUnitSuperElite in cue view 1.76 s before; no exported pose | idle 0.36, idle 0.26, SE 0.15, NW+attack 0.04 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.26/0.15/0.04 |
| 4155.180 | `ShadeBowRangedRapidSalvo`, 6 | ShadeBowUnitSuperElite in cue view 1.47 s before; no exported pose | SE 0.32, SE 0.21, SE 0.10, attack 0.00 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready none |
| 4155.637 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowUnitSuperElite in cue view 1.77 s before; no exported pose | idle 0.35, idle 0.24, idle 0.14, idle 0.03 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.14/0.03 |
| 4164.611 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowStart visible 1.79 s | S 0.35, attack 0.24, SW 0.13, SW 0.02 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.24/0.13/0.02 |
| 4165.116 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowStart visible 1.77 s | W 0.32, W 0.21, N 0.10, N 0.00 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready none |
| 4166.434 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowUnitSuperElite in cue view 1.79 s before; no exported pose | idle 0.37, idle 0.25, idle 0.14, idle 0.04 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready none |
| 4166.877 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowUnitSuperElite in cue view 1.76 s before; no exported pose | SE 0.38, NW 0.27, E 0.16, E 0.05 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.27/0.16 |
| 4167.004 | `SwarmerMeleeSuperElite`, 7 | EnemyWretchSwarmerAttackCharge visible 1.78 s | NW 0.40, E 0.29, E 0.18, SE 0.08 | Helper lane did not clear the recorded approach; due none, dash ready 0.29 |
| 4167.130 | `SwarmerMeleeSuperElite`, 7 | EnemyWretchSwarmerAttackCharge visible 1.64 s | E 0.31, SE 0.20, NW 0.10 | Helper lane did not clear the recorded approach; due none, dash ready none |
| 4167.324 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowUnitSuperElite in cue view 1.78 s before; no exported pose | SE 0.40, NW 0.29, S 0.19, NE 0.09 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready none |
| 4167.792 | `ShadeBowRangedRapidSalvo`, 7 | ShadeBowUnitSuperElite in cue view 1.78 s before; no exported pose | NW+cast 0.34, E 0.23, E+cast 0.13, E 0.03 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.23/0.13/0.03 |
| 4168.286 | `ShadeBowRangedRapidSalvo`, 7 | ShadeBowUnitSuperElite in cue view 1.79 s before; no exported pose | W 0.31, W 0.20, W 0.10 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.20/0.10 |
| 4172.989 | `ShadeBowRangedRapidSalvo`, 6 | ShadeBowStart visible 1.80 s | N 0.36, N+cast 0.26, N 0.14, N 0.03 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready none |
| 4173.450 | `ShadeBowRangedRapidSalvo`, 7 | ShadeBowStart visible 1.78 s | N 0.39, W 0.29, W 0.17, NW 0.07 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.29/0.17/0.07 |
| 4173.867 | `ShadeBowRangedRapidSalvo`, 7 | ShadeBowUnitSuperElite in cue view 1.77 s before; no exported pose | NW 0.38, NW 0.27, N 0.17, N 0.07 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.27 |
| 4174.359 | `HadesBidentSpin`, 18 | HadesSpinPreview 0.71 s | S 0.35, S 0.25, S 0.13, E 0.02 | Pose read but walk stayed in reach; no timely dash executed; due 0.13/0.02, dash ready none |
| 4176.235 | `ShadeBowRangedRapidSalvo`, 7 | ShadeBowStart visible 1.38 s | attack 0.31, idle 0.21, idle 0.10 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.21/0.10 |
| 4176.512 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowStart visible 1.66 s | idle 0.38, idle 0.26, idle 0.15, attack 0.05 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.26/0.15/0.05 |
| 4176.967 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowStart visible 1.78 s | idle 0.29, idle 0.18, idle 0.08 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.29/0.18/0.08 |
| 4179.640 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowUnitSuperElite in cue view 1.75 s before; no exported pose | SE 0.35, attack 0.24, idle 0.14, idle 0.03 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready none |
| 4181.772 | `HadesBidentStrikeCombo3`, 21 | AttackRange_StartHold 1.54 s, BidentFlurry_Start 0.08 s | idle 0.39, attack 0.28, idle 0.18, SW 0.08 | Short final thrust after lateral casts; incomplete/late chain timing; due none, dash ready 0.28/0.18 |
| 4183.823 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowStart visible 0.27 s | E 0.33, NW 0.22, NW 0.12, NW 0.02 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready none |
| 4187.011 | `ShadeBowRangedRapidSalvo`, 10 | ShadeBowUnitSuperElite in cue view 1.74 s before; no exported pose | NW 0.37, NW 0.27, NW 0.16, attack 0.05 | Nine separately aimed arrows; no admitted shot rows or Hades-room bow reflex; due none, dash ready 0.27/0.16/0.05 |
| 4188.623 | `HadesAmmoWeapon`, 12 | Stone vanished 0.57 s, 460 units (scaled), in view | NE 0.29, N 0.19, SW 0.08 | Burnout/arrival prediction never yielded an executed dash; due none, dash ready none |
| 4211.020 | `HadesGraspingHands`, 19 | Urn broke 0.63 s, 168 units (scaled), in view | idle 0.32, SW+dash 0.21, SW 0.11, attack 0.01 | No response to the visible break; due 0.21/0.11, dash ready none |
| 4211.417 | `HadesGraspingHands`, 19 | Urn broke 0.77 s, 374 units (scaled), in view | idle 0.30, idle 0.18, idle 0.08 | No response to the visible break; due none, dash ready none |
| 4223.690 | `HadesAmmoWeapon`, 13 | Stone vanished 0.60 s, 600 units (scaled), in view | idle 0.33, W 0.23, W+dash 0.11, attack 0.01 | Dash and wave still intersected; timing, heading or protection cannot be separated; due 0.11, dash ready 0.23 |
| 4225.683 | `HadesCast`, 17 | AttackRange_StartHold 0.57 s | SE 0.31, S 0.21, SE 0.10, SE 0.00 | Homing skull arrival at the recorded movement still beat the cast dodge; due 0.21/0.10/0.00, dash ready 0.00 |
| 4227.330 | `HadesAmmoWeapon`, 13 | Stone vanished 1.38 s, 1231 units (scaled), outside confirmed view | idle 0.39, S+dash 0.28, NE 0.18, N 0.08 | Dash and wave still intersected; timing, heading or protection cannot be separated; due 0.28/0.18, dash ready none |
| 4238.505 | `HadesBidentArcCombo1`, 30 | AttackArcOne_Start 0.74 s | idle 0.33, idle 0.22, idle 0.11, SE+dash 0.01 | Stayed in reach until the first arc; the dash press arrived within 0.01 s of contact; due 0.11/0.01, dash ready 0.22/0.11 |
| 4238.790 | `HadesBidentArcCombo2`, 30 | AttackArcOne_Start 1.03 s | idle 0.40, SE+dash 0.29, SE 0.19, S 0.09 | Follow-up swung into the retreat around the end of nominal dash protection; due 0.29/0.19/0.09, dash ready none |
| 4242.222 | `HadesAmmoWeapon`, 20 | Stone vanished 1.08 s, 1033 units (scaled), in view | SE+dash 0.30, SW 0.20, NW 0.09 | Dash and wave still intersected; timing, heading or protection cannot be separated; due none, dash ready none |
| 4268.980 | `HadesCastBeam360`, 14 | Beam charge first visible 2.02 s; boss 191 units away at hit | E 0.39, NE 0.29, idle 0.19, NW 0.08 | Dense centre; spoke dodges stalled, moved sideways or spent the dash early; due 0.29/0.19/0.08, dash ready 0.19/0.08 |
| 4270.201 | `HadesCastBeam360`, 9 | Beam charge first visible 3.24 s; boss 254 units away at hit | SE+dash 0.33, N 0.23, W 0.13, idle 0.01 | Dense centre; spoke dodges stalled, moved sideways or spent the dash early; due 0.23/0.13/0.01, dash ready none |
| 4270.293 | `HadesCastBeam360`, 9 | Beam charge first visible 3.34 s; boss 272 units away at hit | N 0.32, W 0.22, idle 0.10 | Dense centre; spoke dodges stalled, moved sideways or spent the dash early; due 0.22/0.10, dash ready none |
| 4270.394 | `HadesCastBeam360`, 9 | Beam charge first visible 3.44 s; boss 333 units away at hit | W 0.32, idle 0.20, NW 0.09 | Dense centre; spoke dodges stalled, moved sideways or spent the dash early; due 0.20/0.09, dash ready none |
| 4274.273 | `HadesAmmoWeapon`, 8 | Stone vanished 1.62 s, 1552 units (scaled), in view | S 0.33, S 0.23, S 0.13, S 0.03 | Burnout/arrival prediction never yielded an executed dash; due none, dash ready 0.23/0.13/0.03 |

### live124

| Hit time | Attack, HP | Cue and lead | Recorded inputs in last 0.40 s | Why it still hit |
|---:|---|---|---|---|
| 2208.089 | `HadesAmmoWeapon`, 20 | Stone vanished 1.58 s, 1463 units (scaled), outside confirmed view | special 0.39, attack 0.29, attack 0.19, attack 0.08 | No confirmed visible disappearance; due none, dash ready 0.29/0.19/0.08 |
| 2209.295 | `HadesAmmoWeapon`, 20 | Stone vanished 0.23 s, 303 units (scaled), in view | E+dash 0.34, SE 0.23, E 0.13, E 0.03 | Dash and wave still intersected; timing, heading or protection cannot be separated; due 0.03, dash ready none |
| 2209.331 | `HadesBidentSpin`, 40 | HadesSpinPreview 0.69 s | E+dash 0.38, SE 0.27, E 0.17, E 0.07 | Dash started before impact but did not clear the lunge or cover impact; due 0.07, dash ready none |
| 2212.438 | `HadesCast`, 25 | AttackRange_StartHold 0.70 s | attack 0.34, N+dash 0.02 | Homing skull arrival at the recorded movement still beat the cast dodge; due 0.02, dash ready none |
| 2221.321 | `HadesAmmoWeapon`, 20 | Stone vanished 0.61 s, 607 units (scaled), in view | attack 0.35, attack 0.25, S+dash 0.15, cast 0.04 | Dash and wave still intersected; timing, heading or protection cannot be separated; due none, dash ready 0.25 |
| 2261.374 | `HadesAmmoWeapon`, 20 | Stone vanished 0.86 s, 936 units (scaled), in view | idle 0.33, idle 0.23, S+dash 0.13, special 0.02 | Dash and wave still intersected; timing, heading or protection cannot be separated; due 0.13, dash ready 0.23 |
| 2276.632 | `HadesBidentStrike`, 30 | BidentFlurry_Start 0.49 s | NE 0.38, NW+dash 0.27, NW 0.17, N 0.07 | Dash started before impact but did not clear the lunge or cover impact; due 0.27/0.17/0.07, dash ready none |
| 2281.962 | `HadesAmmoWeapon`, 20 | Stone vanished 1.57 s, 1395 units (scaled), in view | attack 0.31, idle 0.21, attack 0.11, SW+dash 0.01 | Dash and wave still intersected; timing, heading or protection cannot be separated; due 0.21/0.01, dash ready 0.21/0.11 |
| 2283.662 | `HadesBidentStrike`, 30 | BidentFlurry_Start 0.35 s | N 0.29, N 0.19, attack 0.09 | Pose read but walk stayed in reach; no timely dash executed; due 0.29/0.19, dash ready 0.09 |
| 2297.352 | `ShadeHunkerDownElite`, 6 | ShadeShield_PreSlam visible 0.86 s | idle 0.34, idle 0.24, idle 0.13, idle 0.03 | Helper lane did not clear the recorded approach; due none, dash ready none |

### live125

| Hit time | Attack, HP | Cue and lead | Recorded inputs in last 0.40 s | Why it still hit |
|---:|---|---|---|---|
| 2545.120 | `HadesBidentStrike`, 30 | BidentFlurry_Start 0.50 s | attack 0.40, idle 0.30, idle 0.19, N 0.08 | Hades faded back in. The replay used the fallback spin clock, which stayed too late for the thrust; due none, dash ready 0.30/0.19/0.08 |
| 2575.024 | `ShadeSpearTouchdown`, 10 | ShadeSpear_LeapPreAttack visible 0.82 s | idle 0.36, NE 0.25, idle 0.14, idle 0.03 | Tracking spear leap has no Hades-room lane; due none, dash ready 0.25/0.14/0.03 |
| 2577.634 | `ShadeSpearTouchdown`, 10 | ShadeSpear_LeapPreAttack visible 0.84 s | idle 0.33, attack 0.22, idle 0.11, idle 0.01 | Tracking spear leap has no Hades-room lane; due none, dash ready 0.22/0.11/0.01 |
| 2619.715 | `DisembodiedHandGrabElite`, 5 | EnemyWringerAttack_Start visible 0.52 s | S 0.31, S 0.21, SW 0.11, N 0.01 | General reflex did not clear the grab; due 0.01, dash ready none |
| 2620.009 | `HadesBidentStrikeCombo3`, 30 | AttackRange_StartHold 1.55 s, BidentFlurry_Start 0.10 s | N 0.30, N 0.20, SW 0.10, S+dash 0.00 | Short final thrust after lateral casts; incomplete/late chain timing; due 0.20/0.10/0.00, dash ready 0.10 |
| 2639.913 | `HadesAmmoWeapon`, 20 | Stone vanished 1.25 s, 1202 units (scaled), outside confirmed view | S 0.32, SW 0.22, idle 0.12, idle 0.01 | No confirmed visible disappearance; due 0.12/0.01, dash ready 0.01 |
| 2648.883 | `HadesBidentSpin`, 40 | HadesSpinPreview 0.71 s | E 0.34, E 0.24, SE 0.13, SE 0.02 | Pose read but walk stayed in reach; no timely dash executed; due 0.13/0.02, dash ready 0.13/0.02 |
| 2655.088 | `HadesCast`, 25 | AttackRange_StartHold 0.62 s | E+dash 0.37, NW 0.26, W 0.16, NW 0.06 | Homing skull arrival at the recorded movement still beat the cast dodge; due 0.26/0.06, dash ready none |
| 2668.253 | `HadesRubbleClear`, 35 | Second bar refill; no separate wind-up in window | idle 0.37, SE+cast 0.26, S+dash 0.16, SE+cast 0.05 | Transition ring was detected and a dash pressed. A cast followed before the expanding ring hit, so early loss of protection is plausible; due 0.16, dash ready 0.26 |
| 2686.545 | `HadesAmmoWeapon`, 20 | Stone vanished 0.57 s, 585 units (scaled), in view | SW 0.32, SW 0.22, S+dash 0.11, attack 0.01 | Dash and wave still intersected; timing, heading or protection cannot be separated; due 0.11, dash ready 0.22 |
| 2703.020 | `HadesGraspingHands`, 30 | Urn broke 0.72 s, 355 units (scaled), in view | attack 0.30, idle 0.19, idle 0.09 | No response to the visible break; due none, dash ready 0.19/0.09 |
| 2721.997 | `HadesCastBeam360`, 17 | Beam charge first visible 2.54 s; boss 1115 units away at hit | S 0.34, S 0.23, W 0.11, W 0.01 | Outer spoke swept across the approach; dash spent and angular proxy missed part of the sequence; due 0.23, dash ready none |
| 2722.097 | `HadesCastBeam360`, 17 | Beam charge first visible 2.64 s; boss 1055 units away at hit | S 0.33, W 0.21, W 0.11, N 0.01 | Outer spoke swept across the approach; dash spent and angular proxy missed part of the sequence; due 0.01, dash ready none |
| 2736.885 | `HadesCastBeam360`, 17 | Beam charge first visible 2.02 s; boss 239 units away at hit | idle 0.33, idle 0.23, S 0.13, E 0.02 | Dense centre; spoke dodges stalled, moved sideways or spent the dash early; due 0.23/0.13/0.02, dash ready 0.13/0.02 |
| 2768.907 | `HadesMobilityCombo4`, 34 | HadesSpinPreview 0.61 s | NE 0.35, NW 0.24, idle 0.14, W 0.04 | Pose read but walk stayed in reach; no timely dash executed; due 0.14/0.04, dash ready 0.24/0.14/0.04 |
| 2775.526 | `HadesGraspingHands`, 10 | Urn broke 0.64 s, 293 units (scaled), in view | idle 0.33, attack 0.22, idle 0.12, idle 0.01 | No response to the visible break; due none, dash ready 0.12/0.01 |
| 2778.938 | `HadesGraspingHands`, 30 | Urn broke 0.56 s, 244 units (scaled), in view | S 0.36, S 0.25, S 0.15, S 0.05 | No response to the visible break; due none, dash ready none |
| 2784.415 | `HadesGraspingHands`, 30 | Urn broke 0.39 s, 103 units (scaled), in view | SW 0.34, SW 0.24, S 0.13, S 0.02 | No response to the visible break; due 0.13/0.02, dash ready none |
| 2794.598 | `HadesAmmoWeapon`, 20 | Stone vanished 1.03 s, 991 units (scaled), outside confirmed view | SW+dash 0.33, N 0.22, S 0.11, S 0.01 | Dash and wave still intersected; timing, heading or protection cannot be separated; due 0.22/0.11/0.01, dash ready none |
| 2798.529 | `HadesBidentArcCombo2`, 26 | AttackArcOne_Start 0.87 s | SW 0.33, SW 0.23, SW 0.12, SW 0.01 | The dash 0.44 s earlier was spent before the follow-up and the south-west retreat stayed within reach; due 0.23/0.12/0.01, dash ready none |

## Reviews
- Claude, of c755193f: merge after fixes (the hands stay live for a second behind their front; nothing kept him from walking into them; an urn ignored beside any other zone). Of a07fd080: all closed; merge after fixes (conditions of the wall dash untested; a walk where a walk does).
- Antigravity, of c755193f: merge (low findings: a wind-up not yet due, a blocked walk, more tests).
- Codex' usage ran out while it merged `integration`; the lead finished the merge and left out one unfinished edit that would have dropped `not rings` from the conditions of the wall dash.

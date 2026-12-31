# 390: Elite Bow Shades' rapid fire outside the Soul Catcher's room
Status: CLOSED, no policy change (4 of 38 hits in a replay, against dashes missing later)
Owner: Codex
## Goal
The elite Bow Shades' rapid fire (`ShadeBowRangedRapidFire`, `ShadeBowUnitElite`) hits him clearly less often in the ordinary Elysium rooms.
## Context
- live143: 15 hits, 150 HP, none in C_MiniBoss02: C_Combat11 100, C_Combat08 40, C_Combat14 10.
- 384 (`collab/handoffs/384-rapid-fire.md`, `runtime/analysis/384/`) found the causes in C_MiniBoss02 and added a dash across a seen arrow's line there. In all other rooms that dash is off, on purpose: the reviews had no cases there.
- `agent/policy/heuristic.py` (the bow guard and 384's dash), `collab/handoffs/220-bow-shades.md`.
- Logs `runtime/logs/liveNNN.jsonl` (live110 and later; older ones and some others are `.zst`), decisions `runs/*liveNNN/inputs.jsonl`, joined by `frame`. Parse the JSON; the field order varies.
## Wanted
1. The cause of each of live143's 15 hits, as in 384's table. Add the ordinary-room hits of at least three earlier sessions with such hits (live131, live132, live136 and live138 have some; check the rooms), so that nothing is fitted to one fight.
2. Whether 384's dash, allowed in the ordinary rooms, would have saved some, and what it would have cost: extra dashes, dashes into other shots, a dash missing for a worse blow soon after. Then the smallest change that is worth it, if there is one. "No good change" is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`; no unseen Shade's present place. Estimated shots stay behind their gates; no gate may change.
## Scope
`agent/policy/heuristic.py`, tests, this handoff. Not the mod, the environment or other handoffs.
## Acceptance
Tests that fail without the change; a replay of recorded decisions, with the count of changes outside such fights; a what-if with its assumptions stated; live marks (base rate per volley in ordinary rooms, pass, revert).
## Report

### Decision

Keep the Soul Catcher room restriction. Extending the existing dash to all ordinary Elysium rooms covered four of 38 hits in a frozen replay. The baseline agreed with the sent movement and button at two of those four decisions. The extension also put four later sent dash inputs inside the modelled recharge window. That trade is too weak to ship. The policy, tests and shot gates stay as they were.

### Cause

The unit of attribution is a damaging arrow. The table joins the hero-damage event to the projectile death at the same game time and to the launch by room, owner and volley ID. Arrow number is within an owner-specific burst, split at gaps over 0.65 s. In live132 at 6120.827, the projectile death logged an invulnerable impact at the same time as eight HP were lost. The damage record establishes the hit. Picture position is measured from the observation nearest release. **Cue** means inside the policy sight box, **edge** means outside that box but inside the camera proxy. A lane in the replay can be a previous arrow's lane. The log gives the draw pose and hero target marker, with no separate aim-line channel. A visible draw and the marker can refer to different shooters.

Detailed traces are in `runtime/analysis/390/audit.txt`. They give the sent inputs through flight, the available cue and dash readiness at each joined decision. **Covered** means the room extension put the recorded impact inside the modelled dash window. An asterisk indicates that the baseline at the proposed dash disagreed with the sent input.

| Session | Room | Impact (s) | Arrow | Release | What the recorded inputs and replay show |
| --- | --- | ---: | ---: | --- | --- |
| live143 | C_Combat08 | 2729.475 | 1 | Cue, marker | Down-left turned left. The crossing was already moving laterally but fell short before impact. The dash was ready and the extension kept the walk. |
| live143 | C_Combat08 | 2729.956 | 2 | Cue, marker | Up-left reversed to down. A seen lane and ready dash gave a checked down dash. **Covered.** |
| live143 | C_Combat08 | 2730.370 | 3 | Cue, marker | The dash sent after the preceding hit was recharging. Down-right gave way to a rightward reflex. |
| live143 | C_Combat08 | 2738.872 | 2 | Cue | The ranged diagonal turned left before release. No joined look after release had the 0.05 s input lead used in the audit. |
| live143 | C_Combat11 | 2851.729 | 3 | Edge, marker | The bow guard crossed from a remembered direction, with no stored lane for this shooter. The walk turned from up to down during flight. |
| live143 | C_Combat11 | 2853.252 | 3 | Cue | Down-left turned left before release. The dash was ready then, with no joined post-release input before the hit. |
| live143 | C_Combat11 | 2858.073 | 1 | Cue | An earlier reflex held position and the ranged guard continued to hold after release. The dash was ready but the full bow dash check found no replacement. |
| live143 | C_Combat11 | 2858.538 | 2 | Cue | The bow walk reversed from up to down during flight. The extension retained the walk. |
| live143 | C_Combat11 | 2882.254 | 2 | Edge | An earlier dash was recharging. The ranged guard moved right, then yielded to an upward bow crossing. |
| live143 | C_Combat11 | 2882.288 | 1 | Edge | A second shooter hit 0.034 s later. The ranged walk took precedence and recharge was still active. The replay had no stored lane for this shooter. |
| live143 | C_Combat11 | 2882.681 | 3 | Edge | Recharge ended during flight. The rightward ranged walk and late down-left reflex made little lateral progress. The extension found no checked dash. |
| live143 | C_Combat11 | 2882.742 | 2 | Edge | A second shooter hit during the same stalled crossing. The replay had a bow crossing direction but no stored lane for this shooter. |
| live143 | C_Combat11 | 2883.207 | 3 | Edge | The ranged walk went right, down-left, then right again. The dash was ready and the extension found no checked replacement. |
| live143 | C_Combat11 | 2888.225 | 1 | Edge, marker | A remembered bow direction kept the crossing right, with only 32 units of measured lateral movement through the joined window. The replay lacked the shooter's lane. |
| live143 | C_Combat14 | 2979.840 | 1 | Cue | The bow walk went down then reversed to up. The extension retained the walk with the dash ready. |
| live131 | C_Combat14 | 3912.669 | 1 | Edge | Ranged movement went up then held. The dash was ready and the extension found no checked replacement. |
| live131 | C_Combat14 | 3924.274 | 1 | Cue, marker | The sent inputs held still. The replay chose a bow walk and disagreed with both joined inputs. There was no joined post-release decision with usable lead. |
| live131 | C_Combat14 | 3925.123 | 1 | Edge | The bow crossing reversed from up-right to down-left. The dash was ready and the extension retained the walk. |
| live131 | C_Combat14 | 3925.687 | 2 | Edge | A dash just before release was recharging. The next inputs kept walking down-left. |
| live131 | C_Combat14 | 3932.074 | 2 | Edge | No visible draw or stored lane was identified for this shooter. The movement turned down-right under a reflex and then down-left. The earliest replay decision differed from the sent input. |
| live132 | C_Combat09 | 5766.107 | 3 | Cue | The sent inputs held where replay chose a crossing. No joined post-release input had usable lead. |
| live132 | C_Combat04 | 1480.497 | 1 | Cue | The sent inputs held. The replay chose different movement and proposed a down-left dash 0.101 s before contact. **Covered\*.** |
| live132 | C_Combat04 | 1480.954 | 2 | Cue | The next arrow arrived through another recorded hold, where the replay wanted a bow walk. No joined post-release input had usable lead. |
| live132 | C_Combat04 | 1536.598 | 1 | Cue | The crossing turned from up to down during flight. The dash was ready and the extension retained the walk. |
| live132 | C_Combat04 | 1550.300 | 3 | Cue | An earlier reflex held up-right before a late upward bow crossing. The dash was still recharging. |
| live132 | C_Combat05 | 6022.686 | 2 | Cue | The ordinary walk turned from up-left to down, then a ranged input went down-left too late. The room extension proposed a checked down-right dash. **Covered.** |
| live132 | C_Combat01 | 6087.396 | 2 | Cue | The sent input attacked while moving right shortly after release. The next ranged movement went down, with little lateral movement through the window. The extension found no checked dash. |
| live132 | C_Combat01 | 6095.183 | 1 | Edge | The ranged guard held during flight. The late leftward input had no stored lane for the shooter. |
| live132 | C_Combat01 | 6107.707 | 2 | Edge, marker | A dash just before release was recharging. The ranged walk turned from down-right to down and the replay lacked the shooter's lane. |
| live132 | C_Combat01 | 6114.764 | 1 | Cue, marker | Both joined inputs held where the replay wanted a bow walk. There was no usable post-release input in the join. |
| live132 | C_Combat01 | 6119.951 | 1 | Edge | Down-left ranged movement barely crossed the line before impact. The dash was ready and the extension found no checked replacement. |
| live132 | C_Combat01 | 6120.827 | 3 | Cue | Sent movement stayed down while replay chose other directions before release, then both kept down on the last usable look. Replay showed dash unready by that look. |
| live136 | C_Combat11 | 3245.861 | 2 | Cue | The sent up-left reflex gave way to a hold then down-right. Replay proposed an up-left dash at the hold, where it disagreed on the baseline movement. **Covered\*.** |
| live136 | C_Combat11 | 3246.327 | 3 | Cue | Rightward reflex turned to an up-left bow crossing during flight. Earlier replay movement differed and the dash extension found no replacement. |
| live138 | C_Combat02 | 1556.064 | 2 | Edge | The bow crossing held down then turned down-right. Replay had a crossing direction and no stored lane for this shooter. |
| live138 | C_Combat02 | 1562.428 | 3 | Cue | Earlier reflex inputs went up-right then up, followed by a hold. The dash was ready and the extension found no checked replacement. |
| live138 | C_Combat02 | 1567.447 | 1 | Cue | A hold then a stationary attack were sent where replay wanted to cross. No joined post-release input had usable lead. |
| live138 | C_Combat02 | 1587.178 | 1 | Edge | Up-left turned up through release. The bow guard used a direction without a stored lane and the movement made little lateral progress. |

### What-if

The trial changed only the dash room predicate to include `C_Combat*`. The baseline and trial consumed the same observations and reconstructed the existing gated shot rows with `ShotView`. The diagnostic callbacks were used separately for attribution and scoring. Both policies received the sent movement and button after each decision. Replay started at each room visit, with the current branch policy and a shared action configuration, so mismatches with the original session are expected. There were 10,506 matching movement/button pairs out of 11,003 in rooms with logged rapid fire.

The extension changed 40 decisions in those rooms, with 27 bow-dash proposals where the recorded button was not dash. Enforcing a 0.85 s interval between the extra proposals leaves 19 candidate dashes. Shield credit requires an arrow already released at the decision and impact between 0.05 s and 0.25 s after it. Four hits, totalling 40 HP, meet that timing. Two of those hits, totalling 20 HP, have a matching baseline input at the proposed dash. The other 34 hits receive no timing credit. This does not move the hero or re-aim enemies in the observation stream. It does not credit a changed heading on an existing dash or a landing that might avoid a later hit. Buffered attacks and the game's input timing can also invalidate nominal shield credit.

For those 19 dashes, four later recorded dash presses fall inside the proposed recharge, at offsets of 0.213, 0.224, 0.752 and 0.845 s. No logged invulnerable projectile impact falls in the displaced dashes' shield windows outside the new shield. That leaves the value of the displaced dashes uncertain, including defence against melee and movement away from future attacks. The landing screen held each of the policy's three nominal landings for 0.15 s after nominal protection and checked for logged hostile projectile paths within 60 units using linear interpolation between uniquely paired launch and death callbacks. It flagged zero intersections and had two unpaired callbacks in that window. Curved flight, missing callbacks, terrain stops, hazards without projectile callbacks and re-aiming limit that result. Together these checks give no measured evidence of a worse blow either way.

### Live marks

| Recording | Logged bursts | Hits | HP lost |
| --- | ---: | ---: | ---: |
| live143 | 21 | 15 | 150 |
| live131 | 10 | 5 | 50 |
| live132 | 28 | 12 | 116 |
| live136 | 4 | 2 | 20 |
| live138 | 6 | 4 | 37 |
| Total | 69 | 38 | 373 |

The baseline is 38 hits per 69 logged volleys (0.55 hits per volley) across ordinary Elysium rooms. For a future trial, collect at least 69 comparable volleys. Pass at or below 34 hits per 69 volleys, the optimistic replay target, with no increase in other damage or fight duration in comparable rooms. Revert at or above 38 per 69, or if extra bow dashes repeatedly displace a better defence. Between those marks, collect more volleys. Log extra dash attempts, later recharge conflicts, other damage and clear time by room. No new live mark was collected for this handoff.

### Verification and open points

- With stdin closed under `bash runtime/analysis/353/run hades-390`, ran `runtime/analysis/390/cut.py SESSION` and `runtime/analysis/390/index.py SESSION` once per session, then `runtime/analysis/390/replay.py SESSION ROOM ...` in room batches. `bash runtime/analysis/390/controls.sh </dev/null` ran the other ordinary Elysium rooms through the same comparison. The final `audit.py live143 live131 live132 live136 live138` joined all 38 hits, reproduced the 40 changed decisions in rapid-fire rooms, and found zero changes across 20,702 decision pairs in ordinary Elysium rooms without logged rapid fire. The trial used the same room restriction as the baseline everywhere outside `C_Combat*`.
- Under the same lock, `-m pytest -q -p no:cacheprovider tests/test_bow_shades.py tests/test_longspears.py tests/test_elysium_splitter.py tests/test_spear_gap.py tests/test_theseus_spear.py tests/test_flame_wheels.py` passed 219 tests in 0.71 s. `-m pyflakes agent/policy/heuristic.py tests/test_bow_shades.py`, pyflakes on the local analysis scripts and `git diff --check` passed. No new regression was needed for a report-only result. The full suite and live validation were outside the live-session work limits.
- The recurring reversals and ranged holds explain several misses even when a dash was ready. The replay gives no evidence that relaxing sight or safety checks would pay off. The cost of spending the charge under changed movement and targeting remains open.

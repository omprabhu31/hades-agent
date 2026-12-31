# 407: Hits from Elysium's elite Shield Shades

Status: DONE (offline finding, evidence below)
Owner: Codex

## Goal

Explain the elite Shield Shade punches, slam waves and spin blows in live144 to live148. Change the policy only if one cause accounts for at least a third of the damage and a small, safe rule addresses it.

## Finding

The full archived sessions contain **60 hits for 586 HP**. The brief lists 45 hits for 434 HP. A direct scan of the three weapons in the damage ledger, deduplicating by game time and HP after damage within each log, agreed with the independent visit and projectile reconstruction. The brief's smaller totals came from the lead's lists of the 25 costliest weapons a session, which leave out the small rows. The decision holds with either denominator.

| Session | Punch hits / HP | Slam hits / HP | Spin blows / HP |
| --- | ---: | ---: | ---: |
| live144 | 5 / 37 | 1 / 12 | 4 / 38 |
| live145 | 3 / 24 | 2 / 26 | 2 / 22 |
| live146 | 6 / 54 | 4 / 44 | 8 / 85 |
| live147 | 4 / 33 | 1 / 13 | 0 / 0 |
| live148 | 13 / 111 | 5 / 65 | 2 / 22 |
| Total | 31 / 259 | 13 / 160 | 16 / 167 |

A released attack is near if the hero was within 900 game units of the recorded launch position. Count one slam volley and one spin launch each, so the attack can hit more than once. For spin, the primary warning is the preceding punch wind-up from the same Shade. The direct warning is the spin's own short pose.

| Near releases | Hit the hero | Missed the hero | Primary cue in view, hit / miss | Primary cue at a logged input frame, hit / miss |
| --- | ---: | ---: | ---: | ---: |
| Punch | 31 | 104 | 31 / 102 | 31 / 101 |
| Slam | 10 | 53 | 7 / 48 | 6 / 47 |
| Spin | 12 | 124 | 10 / 122 | 10 / 121 |

The direct spin pose was in view for 11 spins that hit and 115 that missed. There were also four near visible charge-pose segments and two near visible slam-pose segments that could not be paired to a measured release. They are outside the released-attack denominator. A broken-off pose, an export gap or a break in the pose-age sequence can all leave an unpaired segment.

### What caused the damage

These are mutually exclusive descriptions of the recorded opportunities. A walk or hold describes the last order before impact. The row for a retreat above dash distance also requires a late, readable pose and a nominally available dash frame above the existing distance threshold of 280.

| Circumstance | Punch hits / HP | Slam hits / HP | Spin blows / HP |
| --- | ---: | ---: | ---: |
| Retreat above dash distance | 10 / 90 | 0 / 0 | 0 / 0 |
| Other retreat | 2 / 15 | 0 / 0 | 0 / 0 |
| Walk towards that Shade | 5 / 42 | 1 / 13 | 3 / 29 |
| Other walk | 7 / 55 | 2 / 26 | 1 / 11 |
| Dash spent across the nominal reaction window | 3 / 24 | 3 / 31 | 5 / 50 |
| No captured primary cue in view | 0 / 0 | 3 / 38 | 4 / 44 |
| Cue in view between orders | 0 / 0 | 2 / 26 | 0 / 0 |
| Stationary hold | 0 / 0 | 2 / 26 | 2 / 22 |
| Cast, attack or dash order | 4 / 33 | 0 / 0 | 1 / 11 |

- **Punch.** The most repeated specific problem was walking away and still being in reach when the punch arrived. In live148 at 4001.591, the repeated down-left order gained only 24 units of separation over the last four wind-up samples, from 333 to 357. At 4066.558 the earlier retreat had gained separation to 497, but the final input-frame sample no longer had a readable pose and he reversed before launch. Those are different failures. The first already orders a retreat, while the second needs a reliable cue through release.
- **Slam.** Spent dashes, missing or unsampled warnings, and movement along or back towards the wave share the damage. At live148 4071.784 he reversed straight back toward the Shade after release, dropping from 562 to 413 units by the final pre-hit order. At live145 1745.488 and 1745.590 the wind-up was in view on captured frames, with no logged input frame sampling it.
- **Spin.** Five blows landed after the dash was already spent across the nominal reaction window. Four had no captured primary cue in view. Two of those, live145 1765.558 and 1765.658, had the direct short pose 0.142 and 0.242 s before impact. The first leaves less than 0.2 s to react, and the recorded decision before the second was still less than 0.2 s after that short pose first appeared. At live146 1756.899 and 1756.999 there were nominal dash opportunities and the recorded orders held inside the spin. The logs do not establish a clear landing there.

### Cost of widening the late punch dash

The current code checks for the drawn punch, pose age of at least 0.45 s, a distance of at most 280 units and a clear landing. The following fixed-record calculation substitutes a dash at the first eligible logged decision in the additional range. It requires a readable pose, at least 0.2 s since the first in-view sample and an input-history estimate of a free dash. A punch is timing-covered if it lands 0.06 to 0.23 s after that decision. This is a generous estimate for the proposed rule. It assumes the dash can be sent immediately, ignores terrain and competing threats, and holds both trajectories fixed.

| Dash reach | Added triggers, hit / miss | Punch blows timing-covered / HP | Recorded follow-up dashes within recharge | Later sword attack orders in that interval |
| ---: | ---: | ---: | ---: | ---: |
| 360 | 13 / 11 | 9 / 75 | 16 | 2 |
| 420 | 18 / 25 | 14 / 116 | 28 | 4 |
| 490 | 21 / 50 | 16 / 133 | 42 | 5 |
| 560 | 21 / 59 | 16 / 133 | 44 | 5 |

The triggering orders contain zero direct sword attack replacements in each band. The later attack column measures exposure to a changed trajectory or dash recovery, so it cannot establish how many swings would actually be lost. A follow-up dash may also be redundant if the new landing clears the spin, which the fixed record cannot establish. Even the largest gross timing-covered amount, 133 HP, falls short of a third of either damage total, before any cost to the follow-up or other enemies. The 242 wave guard, 258 spin guard, 361 punch reach and dash timing, and 385 short-pose recovery address distinct parts of these chains.

## Change

No policy change. The strongest repeated symptom accounts for 90 HP. The wider late dash fails the damage gate even under favourable assumptions and competes with recorded follow-up dodges. The slam and spin losses do not show a single replacement order supported across their cases.

## Checks

- Under `runtime/analysis/353/run hades-407` with stdin closed, ran `cut.py`, `ledger.py` and `audit.py` from `runtime/analysis/407/` once per archived session for the final counts, then `report.py` across the cuts. The ledger and reconstruction reconciled all 60 blows and 586 HP. Only the five completed sessions were read. The camera filter used observation fields. Projectile and damage ledgers were used for offline measurement.
- `-m pytest -q -p no:cacheprovider tests/test_shield_spin.py tests/test_shield_slam.py tests/test_sword_shades.py` passed all 228 tests. `-m pyflakes scripts agent` passed. The task runs focused checks under the shared lock.
- The timing calculation reads recorded orders. The task gate did not warrant a branch policy replay or a change to the existing tests.

## Live check

There is no patch to pass or revert. Keep this sample as a baseline. A future proposal should identify its specific trigger on independent recorded wind-ups and check whether punch damage saved survives counting spin damage, spent follow-up dashes and sword attack orders in the same chains. No live validation was run for 407.

## Report

The per-hit table follows. `P` is the punch, `S` the slam wave and `F` the spin. Times and leads are game seconds. The cue column gives the first raw export, first in-view sample, first in-view sample at a logged input frame, and, for spins, first in-view short spin pose, each measured back from impact. An input frame is the snapshot associated with sending the order and is a proxy for the sampled decision. A dash time in the table is an order time. The star flags a dash state inferred from the input history, using the policy's nominal 0.85 s recharge and requiring a released dash button. It does not certify engine readiness.

Geometry is from the nearest captured frame to impact and lists distance, bearing from Shade to hero and signed offset from the Shade's facing, in game units and degrees. The recent swing column gives the age of the last logged sword swing release within 0.25 s of impact. A frame in the reaction column is a logged input with the inferred dash free and 0.06 to 0.23 s until the hit, at least 0.2 s after the first captured in-view primary cue. It indicates a potential order slot. Clearance, roots, other dangers and execution can remove it. A dash may also avoid by changing position earlier. The measurements cannot certify those alternative paths.

Source attribution is timing-based where several Shades' attacks overlap. The live144 slam at 4142.334 follows the nearer recorded wave path of two candidates. The live146 punch at 4664.409 and spin at 4664.861 are matched to the closest release and strike timing with geometry. All three remain uncertain at the individual Shade level. Full per-frame traces, candidate owners, orders and inferred dash windows are in `runtime/analysis/407/`.

| Live | Room and depth | Attack | Hit time | HP | Cue leads | Distance, bearing, offset | Last order before hit | Recent swing age | Reaction frames | Circumstance |
| --- | --- | --- | ---: | ---: | --- | --- | --- | ---: | --- | --- |
| 144 | C_Combat12:29 | P | 3604.315 | 9 | 0.554 / 0.554 / 0.554 | [237, 184, -17] | up/dash @3604.298, ready* | - | 67822/67824 | dash order |
| 144 | C_Combat03:34 | P | 4117.670 | 8 | 0.600 / 0.600 / 0.600 | [361, 239, -14] | up_left/idle @4117.594, ready* | - | 77358/77360 | other walk |
| 144 | C_Combat03:34 | P | 4120.035 | 8 | 0.588 / 0.588 / 0.538 | [332, 235, -22] | down_left/idle @4120.028, ready* | - | 77402/77404 | other walk |
| 144 | C_Combat03:34 | P | 4128.248 | 6 | 2.402 / 2.402 / 2.351 | [309, 204, -1] | up_right/idle @4128.138, ready* | - | 77558/77560 | inward walk |
| 144 | C_Combat03:34 | F | 4135.688 | 10 | 1.974 / 1.974 / 1.922 / 0.273 | [64, 177, 12] | right/idle @4135.680, spent* (0.32) | - | - | dash spent |
| 144 | C_Combat03:34 | P | 4136.265 | 6 | 0.645 / 0.645 / 0.585 | [345, 190, -9] | left/idle @4136.194, spent* (0.83) | - | - | dash spent |
| 144 | C_Combat03:34 | S | 4142.334 | 12 | 1.015 / - / - | [581, 262, -23] | right/idle @4142.265, spent* (0.74) | - | - | no visible primary cue |
| 144 | C_Combat03:34 | F | 4143.798 | 10 | 0.866 / 0.866 / 0.814 / 0.145 | [298, 143, -65] | up_left/idle @4143.705, spent* (0.31) | - | - | dash spent |
| 144 | C_Combat03:34 | F | 4146.580 | 7 | 0.975 / 0.975 / 0.922 / 0.128 | [236, 201, 13] | right/idle @4146.504, ready* | - | 77905/77907 | inward walk |
| 144 | C_Combat03:34 | F | 4146.907 | 11 | 1.140 / 1.140 / 1.140 / 0.245 | [197, 21, -131] | up_right/idle @4146.840, spent* (0.23) | - | - | dash spent |
| 145 | C_Combat10:34 | S | 1745.488 | 13 | 1.069 / 1.069 / - | [817, 25, -21] | up_right/idle @1745.388, spent* (0.64) | - | - | no decision sampled primary cue |
| 145 | C_Combat10:34 | S | 1745.590 | 13 | 1.170 / 1.170 / - | [890, 26, -20] | right/idle @1745.504, spent* (0.76) | - | - | no decision sampled primary cue |
| 145 | C_Combat10:34 | P | 1749.941 | 9 | 0.502 / 0.502 / 0.502 | [199, 21, 4] | up/idle @1749.850, spent* (0.73) | - | - | dash spent |
| 145 | C_Combat10:34 | F | 1765.558 | 11 | 0.881 / - / - / 0.142 | [186, 280, 64] | hold/attack @1765.467, spent* (0.84) | 0.034 | - | no visible primary cue |
| 145 | C_Combat10:34 | F | 1765.658 | 11 | 0.981 / - / - / 0.242 | [193, 287, 71] | right/idle @1765.574, ready* | 0.134 | - | no visible primary cue |
| 145 | C_Combat10:34 | P | 1776.426 | 6 | 0.563 / 0.563 / 0.289 | [351, 13, -22] | right/idle @1776.351, ready* | - | 33215/33217 | retreat, other |
| 145 | C_Combat04:29 | P | 3996.371 | 9 | 0.603 / 0.603 / 0.553 | [344, 261, 10] | up/cast @3996.355, ready* | - | 75077 | cast order |
| 146 | C_Combat13:29 | F | 1469.186 | 11 | - / - / - / - | [299, 354, 138] | hold/idle @1469.148, ready* | 0.089 | - | no visible primary cue |
| 146 | C_Combat13:29 | F | 1469.294 | 11 | - / - / - / - | [318, 354, 138] | hold/idle @1469.251, ready* | 0.197 | - | no visible primary cue |
| 146 | C_Combat04:34 | P | 1756.628 | 9 | 0.629 / 0.629 / 0.569 | [261, 269, 2] | up/idle @1756.595, ready* | - | 33060 | inward walk |
| 146 | C_Combat04:34 | F | 1756.899 | 11 | 0.900 / 0.900 / 0.841 / 0.148 | [154, 270, 3] | hold/idle @1756.803, ready* | 0.148 | 33064/33066 | hold |
| 146 | C_Combat04:34 | F | 1756.999 | 11 | 1.000 / 1.000 / 0.940 / 0.247 | [165, 270, 3] | hold/idle @1756.905, ready* | 0.247 | 33066/33068 | hold |
| 146 | C_Combat04:34 | S | 1760.023 | 9 | 0.866 / 0.866 / 0.866 | [301, 255, -15] | down/idle @1759.920, spent* (0.33) | - | - | dash spent |
| 146 | C_Combat04:34 | F | 1759.920 | 8 | 0.973 / 0.973 / 0.973 / 0.219 | [201, 249, -25] | down/idle @1759.811, spent* (0.22) | - | - | dash spent |
| 146 | C_Combat04:34 | S | 1811.238 | 13 | 0.968 / - / - | [612, 119, -1] | down_right/idle @1811.161, ready* | - | - | no visible primary cue |
| 146 | C_Combat04:34 | S | 1833.576 | 9 | 0.589 / 0.589 / 0.589 | [308, 154, 22] | hold/idle @1833.520, spent* (0.42) | - | - | dash spent |
| 146 | C_Combat04:34 | S | 1833.680 | 13 | 0.692 / 0.692 / 0.692 | [308, 154, 22] | hold/idle @1833.621, spent* (0.53) | - | - | dash spent |
| 146 | C_Combat04:34 | P | 1833.815 | 9 | 0.506 / 0.506 / 0.506 | [188, 179, 23] | up_left/idle @1833.730, spent* (0.63) | - | - | dash spent |
| 146 | C_Combat09:33 | P | 4568.605 | 9 | 0.571 / 0.571 / 0.571 | [309, 27, 0] | up_right/idle @4568.555, ready* | - | 86076 | retreat, above dash distance |
| 146 | C_Combat01:34 | P | 4624.848 | 9 | 0.569 / 0.569 / 0.569 | [312, 180, -12] | up_left/idle @4624.804, ready* | - | 87119 | other walk |
| 146 | C_Combat01:34 | P | 4664.409 | 9 | 0.556 / 0.556 / 0.556 | [201, 40, 2] | down_left/idle @4664.389, ready* | - | 87855 | inward walk |
| 146 | C_Combat01:34 | F | 4664.861 | 11 | 1.008 / 1.008 / 1.008 / 0.211 | [264, 336, -62] | up_right/idle @4664.812, spent* (0.21) | - | - | dash spent |
| 146 | C_Combat01:34 | P | 4680.395 | 9 | 0.680 / 0.680 / 0.680 | [310, 220, 7] | down/idle @4680.339, ready* | - | 88150 | other walk |
| 146 | C_Combat01:34 | F | 4680.684 | 11 | 0.969 / 0.969 / 0.969 / 0.137 | [121, 213, -1] | up/idle @4680.651, ready* | - | 88156 | inward walk |
| 146 | C_Combat01:34 | F | 4680.790 | 11 | 1.075 / 1.075 / 1.075 / 0.243 | [103, 182, -31] | up/idle @4680.757, ready* | - | 88158 | other walk |
| 147 | C_MiniBoss02:30 | P | 4212.080 | 9 | 0.567 / 0.567 / 0.515 | [313, 275, -23] | down/idle @4211.988, ready* | - | 79358/79360 | retreat, above dash distance |
| 147 | C_MiniBoss02:30 | P | 4221.253 | 9 | 0.553 / 0.553 / 0.495 | [298, 131, 20] | up_right/idle @4221.203, ready* | - | 79528 | other walk |
| 147 | C_Combat10:31 | S | 4311.172 | 13 | 0.811 / 0.811 / 0.811 | [382, 76, -2] | hold/idle @4311.105, ready* | - | 81210/81212 | hold |
| 147 | C_Combat10:31 | P | 4325.674 | 6 | 0.587 / 0.587 / 0.529 | [296, 71, 3] | left/idle @4325.570, ready* | - | 81482/81484 | other walk |
| 147 | C_Combat10:31 | P | 4328.924 | 9 | 0.596 / 0.596 / 0.596 | [328, 69, -1] | up_left/idle @4328.856, ready* | - | 81544/81546 | retreat, above dash distance |
| 148 | C_Combat08:31 | P | 1292.601 | 9 | 0.587 / 0.587 / 0.587 | [295, 270, -15] | down/idle @1292.558, ready* | - | 24294 | retreat, above dash distance |
| 148 | C_Combat09:33 | P | 1452.665 | 9 | 0.505 / 0.505 / 0.454 | [288, 140, 28] | up_left/idle @1452.649, ready* | - | 27264 | retreat, other |
| 148 | C_Combat08:31 | P | 4001.591 | 9 | 0.578 / 0.578 / 0.578 | [315, 216, 5] | down/idle @4001.541, ready* | - | 75463 | retreat, above dash distance |
| 148 | C_Combat08:31 | P | 4005.058 | 6 | 0.519 / 0.519 / 0.462 | [329, 215, 3] | up_right/cast @4005.041, ready* | - | 75529 | cast order |
| 148 | C_Combat08:31 | P | 4019.952 | 9 | 0.551 / 0.551 / 0.494 | [297, 191, 0] | left/idle @4019.869, ready* | - | 75811/75813 | retreat, above dash distance |
| 148 | C_Combat08:31 | P | 4028.473 | 9 | 0.568 / 0.568 / 0.511 | [283, 340, 1] | up_right/idle @4028.389, ready* | - | 75973/75975 | retreat, above dash distance |
| 148 | C_Combat08:31 | P | 4040.312 | 9 | 0.552 / 0.552 / 0.502 | [286, 321, 0] | right/idle @4040.222, ready* | - | 76197/76199 | retreat, above dash distance |
| 148 | C_Combat08:31 | P | 4059.651 | 9 | 0.535 / 0.535 / 0.485 | [332, 221, -8] | left/idle @4059.585, ready* | - | 76565/76567 | retreat, above dash distance |
| 148 | C_Combat08:31 | P | 4066.558 | 9 | 0.595 / 0.595 / 0.595 | [309, 275, -7] | up/idle @4066.508, ready* | - | 76697 | inward walk |
| 148 | C_Combat08:31 | S | 4071.784 | 13 | 1.823 / 1.823 / 1.766 | [347, 88, -15] | down/idle @4071.684, ready* | - | 76795/76797 | inward walk |
| 148 | C_Combat08:31 | P | 4085.299 | 9 | 0.504 / 0.504 / 0.454 | [286, 28, 10] | up_right/idle @4085.274, ready* | - | 77051 | retreat, above dash distance |
| 148 | C_Combat08:31 | S | 4102.318 | 13 | 1.065 / 1.065 / 1.014 | [536, 279, 13] | down_right/idle @4102.267, ready* | - | 77363 | other walk |
| 148 | C_Combat08:31 | F | 4108.464 | 11 | 0.873 / 0.873 / 0.873 / 0.160 | [229, 282, -10] | hold/attack @4108.371, ready* | - | 77477/77479 | attack order |
| 148 | C_Combat09:33 | P | 4260.530 | 9 | 0.574 / 0.574 / 0.574 | [277, 356, 3] | left/cast @4260.495, ready* | - | 80339 | cast order |
| 148 | C_Combat09:33 | P | 4262.097 | 6 | 0.597 / 0.597 / 0.597 | [336, 311, 4] | down/idle @4262.072, ready* | - | 80367 | other walk |
| 148 | C_Combat09:33 | S | 4269.607 | 13 | 0.846 / 0.846 / 0.794 | [560, 353, 4] | hold/idle @4269.540, ready* | - | 80505/80507 | hold |
| 148 | C_Combat09:33 | S | 4269.714 | 13 | 0.953 / 0.953 / 0.902 | [628, 353, 4] | up_right/idle @4269.652, ready* | - | 80507/80509 | other walk |
| 148 | C_Combat09:33 | S | 4271.203 | 13 | 1.069 / - / - | [676, 241, -24] | up_left/idle @4271.169, ready* | - | - | no visible primary cue |
| 148 | C_Combat09:33 | P | 4274.542 | 9 | 0.581 / 0.581 / 0.581 | [314, 269, 6] | up/idle @4274.484, ready* | - | 80597 | inward walk |
| 148 | C_Combat09:33 | F | 4274.821 | 11 | 0.859 / 0.859 / 0.859 / 0.117 | [242, 269, 6] | up_right/idle @4274.811, ready* | 0.036 | 80603 | inward walk |

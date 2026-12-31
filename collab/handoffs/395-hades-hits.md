# 395: What still hits him in the fight with Hades
Status: DONE, reviewed by two fresh Claude sessions (merge after fixes, taken); live check open
Owner: Codex
## Goal
The fight with Hades costs clearly less health. It decides a run: 12 wins in 17 fights, one of them (live144, first attempt) with 2 of 300 HP left.
## Context
- HP lost in the latest eight fights (`episodes.jsonl`, `D_Boss01`): live138 362, live139 230, live141 754 (lost), live142 402, live143 334, live144 298 and 522; live136 325 before them, in two parts.
- By weapon over live130 to live144 (`hittop.py`): the stones' rings `HadesAmmoWeapon` 832 HP in 42 hits, the turning beams `HadesCastBeam360` 657 in 36, his own cast `HadesCast` 531 in 24, `HadesBidentSpin` 432 in 11, the urns' hands `HadesGraspingHands` 204 in 7, `HadesBidentArcCombo2` 114 in 5.
- `agent/policy/styx.py` (with `wrath.py`, `fetch_stones.py`) has the rules. Read these handoffs before anything else and do not repeat what they tried and dropped: 281, 285, 301, 311, 316, 328, 329, 336, 338, 375, 381. Chasing stones is settled (dropped).
- First live sessions: 311 and 316 live127, 328 and 329 live129, 336 and 338 live132, 375 live139, 381 live140. So hits before these say little about the present code.
- Logs `runtime/logs/liveNNN.jsonl` (parse the JSON; field order varies), older ones `.jsonl.zst`; decisions `runs/*liveNNN/inputs.jsonl`, joined by `frame`. Earlier cuts: `runtime/analysis/316/`, `328/`, `381/`. Offline model: `tests/offline_hades_fight.py`.
## Wanted
1. Every hit of 10 HP or more in the fights of live141, live142, live143 and live144 (five fights), with its cause: what `obs` showed and from when, what the policy knew and ordered, which rule had the last word, whether the dash was free, what had spent it, a safe move or none. For each weapon also the attacks that missed him, so that a rate can be given.
2. The faults in the policy that explain several hits, ranked by HP. Say how much of the loss is timing (stalls, a dash spent on something lesser) and how much is a wrong way or a missing rule.
3. Then the smallest change for the one or two best of them, if the evidence carries it. "No good change" is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`; no unseen enemy's present place. No gate for estimated shots may change. Nothing outside `D_Boss01` may change.
## Scope
`agent/policy/styx.py`, `heuristic.py` only where it calls it, tests, this handoff. Not the mod, the environment or other handoffs. Scripts and cuts in `runtime/analysis/395/`.
## Acceptance
Tests that fail without the change; a replay over recorded fights kept aside (live131 to live139) as well as the ones worked on, with the count of changed decisions; a what-if with its assumptions; damage a second to Hades not lower; time per decision; live marks (base, pass, revert).
## Report

### Finding and change

Across five fights, the bridge recorded **107 damage events and 2,310 HP lost**. There were **101 hits of at least 10 HP, costing 2,266 HP**. The clearest fix concerns two beam casts whose launches fell outside Hades' cue box. They cost **216 HP in 12 hits**. The candidate reduced simulated beam contacts for these two casts from **54 to 3**. The mixed-fight model also lost less health. Its damage output estimate was slightly lower, with uncertainty on both sides of zero. The damage-output condition remains open.

| Session and fight | Result | Seconds | HP lost | Hits of at least 10 HP | Logged damage to Hades/s |
|---|---|---:|---:|---:|---:|
| live141 | Died | 251.40 | 754 | 30 | 113.89 |
| live142 | Cleared | 227.50 | 402 | 21 | 148.49 |
| live143 | Cleared | 209.55 | 334 | 14 | 159.59 |
| live144, first | Cleared | 178.25 | 298 | 13 | 190.31 |
| live144, second | Cleared | 300.75 | 522 | 23 | 111.29 |

Outgoing damage sums distinct logged hero hits on Hades, divided by episode game seconds. Exact HP, enemy IDs and launch probes were used for offline scoring. Configuration came from each archived run. The replay used the visible observation, the existing gated shot view and the recorded inputs as feedback. It reproduced 10,410 of 10,754 live movement and button pairs. Archived inputs take precedence where the replay differs. Actual dash activation and remaining game charges were unavailable. The audit distinguishes ordered presses, nominal protection and policy recharge.

**Selected fault.** In live141 at 2724.092 and live142 at 2582.056, the policy saw the charge but missed the launch. In the tracking loop, only a usable look at Hades could mark the attack as launched. Past the estimate, the beam guard put the middle beam on the hero at every decision because it was still using wind-up geometry. A dash changed the bearing and the next forecast put the beam on him again. In live142 this track also expired early. The policy used the timing of a strike out of hiding after reacquiring a beam pose already 0.78 s old. Its first unseen look was about 0.07 s before launch, yet the launch estimate was already 0.40 s in the past. See runtime/analysis/395/beam-truth.txt.

**Other faults.** The largest repeated timing pattern was a skull dash already spent before contact, 14 hits and 297 HP. The reconstructed skull guard sometimes dropped between samples and reappeared after movement had changed. The evidence did not establish a single safe delay across turning skulls, changing movement and roots. Early spin and arc sequences accounted for 210 and 171 HP. Some ring callbacks never produced an active policy zone and other rings arrived during recharge. Two visible-beam clock failures, live141 at 2751.839 and 2760.936, cost 40 qualifying HP. The generic firing cue picked up Dionysus puddle launches about 0.43 and 0.48 s before the real emitters. A third cast made the same mistake without health loss. That fire attribution remains open. The live142 and first live144 late burn chains followed hands hits. The hero barely moved despite directional orders, so these sequences cannot show that a different beam heading would have cleared the hazard while he was pinned.

Of the 2,266 qualifying HP, 943 followed early or already spent dashes, 274 followed beam clock or state faults, 376 involved missing or late cues or coverage, and 673 involved guarded movement, failed landings, helpers or overlapping hazards. Each hit is assigned once. The groups describe the observed sequence and do not assume preventability. No qualifying hit fell in a gap of more than 0.20 s between archived decisions. Delays between an order and movement remain possible, especially while rooted or against a wall.

In agent/policy/styx.py a tracked beam starts turning from the last drawn facing at its scheduled launch when Hades is outside the cue box. Reacquiring a beam wind-up uses the beam pose's usual timing. The smaller wind-up of a strike from hiding still applies to his melee and cast. The estimator uses the existing rotation rate and observed hero position. It keeps the last drawn origin until an observation supplies another. No hidden enemy row or changed shot gate is involved. Three regressions are in tests/test_styx_fights.py.

### Verification and what-if

Fixed-observation replay compared the branch with db378c73. The held-aside period, live131 to live139, contains boss encounters in the five sessions listed below. Live131, live134 and live136 each have two episode records from one encounter. The replay follows the combat frames across the records. Live132, live133, live135 and live137 have no recorded boss episode.

| Session | Decisions | Changed triples | Changed movement or button | Median CPU ms, base / candidate | P95 CPU ms, base / candidate |
|---|---:|---:|---:|---:|---:|
| live141 | 2508 | 14 | 14 | 0.318 / 0.317 | 0.670 / 0.662 |
| live142 | 2045 | 22 | 22 | 0.313 / 0.314 | 0.802 / 0.786 |
| live143 | 1869 | 0 | 0 | 0.325 / 0.309 | 0.638 / 0.488 |
| live144 | 4332 | 0 | 0 | 0.323 / 0.333 | 0.648 / 0.654 |
| live131 | 1790 | 0 | 0 | 0.330 / 0.331 | 0.535 / 0.520 |
| live134 | 1247 | 0 | 0 | 0.330 / 0.358 | 0.773 / 0.928 |
| live136 | 2122 | 0 | 0 | 0.325 / 0.326 | 0.690 / 0.682 |
| live138 | 2218 | 0 | 0 | 0.330 / 0.348 | 0.577 / 0.802 |
| live139 | 1928 | 0 | 0 | 0.327 / 0.327 | 0.627 / 0.608 |

All 36 differences were during the two target casts. One dash became a walk. Every attack and cast button was identical on fixed observations. CPU is measured per policy call on the shared Mac. Changes in timings for identical decisions show the spread of those measurements.

The what-if starts at 0, 0.4 and 0.8 s after each callback, then lets each policy move the hero through the recorded decision schedule. It uses the terrain map, 540 units/s walking, 30 ms to turn, and a dash of 117, 179 and 24 units over three decisions with protection from 0.05 to 0.29 s after the order. It holds the caster at the launch point when available and rotates the beams after the simulated hero at the existing rates. It scores a contact every 0.1 s from 0.8 to 3.25 s after launch within 31 units of a spoke. Stun, pillars blocking beams, Calls and damage feedback are absent. This supplies a possible escape for the two target casts. Other alternative headings in the audit remain unverified.

| Window group | Beam contacts, base / candidate | Attack or cast presses | Dash orders |
|---|---:|---:|---:|
| Worked fights, all casts, 540 units/s | 108 / 57 | 30 / 30 | 65 / 56 |
| Two target casts, 540 units/s | 54 / 3 | | |
| Held-aside fights, all casts, 540 units/s | 32 / 26 | 26 / 26 | 42 / 39 |
| Two target casts, 290 units/s | 79 / 51 | | |

At 540 units/s the live141 target went from 16 contacts to zero and live142 from 38 to three across the three starts. The modeled hands exposure fell by one decision in live141 and rose by one in live142. The two ring contacts in live142 were unchanged. The model found a different trajectory in one held-aside live134 cast although the fixed-observation replay changed no decision in that fight. Retaining the fade-in timing while adding the unseen transition and drawn facing gave 12 contacts in the live142 window, compared with three when using the beam's own clock.

The additional mixed second-bar simulation used 96 paired seeds, 39600 to 39695, in four bounded batches. Outgoing damage is measured in landed strikes of constant value. Pooled strikes per second were **0.86509 to 0.86284**. The mean paired change was **−0.00218 strikes/s**, with an approximate 95% interval of **−0.00797 to +0.00361**. Incoming damage went from **553.59 to 510.37 HP/min**, with a paired change of **−43.26 HP/min** and interval **−76.55 to −9.97**. Beam damage went from **223.08 to 184.37 HP/min**. An initial 24-pair beam-only run gave 0.6271 to 0.6318 landed strikes/s and 110.06 to 104.31 incoming HP/min. The mixed model point estimate fell slightly, so equivalent damage output has not been established.

Verification ran under `runtime/analysis/353/run hades-395` with stdin closed. `-m pytest -q -p no:cacheprovider tests/test_styx_fights.py` passed **210 tests**. With `tests/test_shot_view.py tests/test_camera_view.py tests/test_cue_view.py` added, **447 passed**. The three new cases failed against the base revision under `395/test_baseline.py`. `-m pyflakes agent/policy/styx.py tests/test_styx_fights.py` and `git diff --check` passed. The full suite was excluded by the live-session brief. Working scripts, room cuts, launch joins, traces and model output are under `runtime/analysis/395/`.

### After the first review (lead)

The first review (a Claude session: merge after one fix) found that a launch reckoned while Hades was unseen could no longer be corrected when he came back. Now a launch he is seen to have made up to 0.3 s after the reckoned time replaces it, once, and beams whose launch was never seen are remembered 0.3 s longer. What he fires more than 0.1 s before the wind-up's time is not taken for the beams any more, whether he is in the picture or not: that was the fault behind the two late hits of live141 (Dionysus' puddles). Eight new test cases. The what-if above over all casts of the worked fights, same starts: 57 contacts before, 40 now (live141 18 to 1, the others unchanged), 30 presses and 56 dashes in both.

Limits the review named: the model turns its beams by nearly the rule the policy uses, so its counts show that the two agree, not how many hits are saved. Against his real facing the tracked axis stayed within 2.4 degrees in live141 and 3.0 after the launch in live142. If he leaves the picture 0.3 s or more before the launch, the axis was off, because he goes on turning (corrected after the second review, below). Damage to Hades: -0.9% to +0.4% (interval), accepted by the lead, to be watched live.

### After the second review (lead)

The second reviewer was a Claude session, as Codex had run out of usage. It confirmed the first review's finding and added one that had to be mended: in all 17 recorded casts of live141 to live144 Hades fired within 3 degrees of the bearing to the hero, while a facing drawn 0.3 s sooner was up to 65 degrees off. So a launch nobody saw now starts from the hero's bearing at that moment, not from Hades' last drawn facing. It uses his last drawn place and the hero's own.

What-if, contacts over all casts of live141 to live144, before and after this change:

| Hades | Before | Now |
|---|---:|---:|
| taken out of the picture 0.3 s before each launch (starts 0 and 0.4 s) | 238 | 205 |
| taken out 0.6 s before | 244 | 203 |
| as recorded (starts 0, 0.4 and 0.8 s) | 40 | 44 |
| live131 to live139, as recorded, against Codex's version | 26 | 27 |

As recorded he was last seen 0.17 s or less before both unseen launches, so that row hardly tests it; the four more are all in live141's first cast. The report's 54 to 3 holds for starts at 0, 0.4 and 0.8 s; the review found 48 to 9 at 0.2, 0.6 and 1.0 s.

Known and left: with Demeter's chill on him the launches come 0.08 to 0.27 s later than the wind-up's time (13 of 14 casts in live141, live142 and live144); a slower clock while the chill is drawn on him could be a later task.

### Proposed live marks

Count every 360-degree cast with a visible wind-up and Hades outside the cue box at release. Match its whole burn window, including the return into view. The base was two qualifying casts in 15 full-circle casts. Both hit, for 12 ticks and 216 HP total. Also record Hades-only DPS, the other beam casts, overlapping hands or rings, and whether an estimated clock ends before a real late burn.

- Pass after five qualifying casts if at most one inflicts damage and they cause at most two beam hits combined. Check that matched whole-fight DPS has not fallen before calling the result a pass.
- Revert if two qualifying casts each inflict at least four beam hits, or if a repeated false early turn or expiry exposes him to damage. Investigate a DPS fall of more than 5% across five fights with weapon and boon differences recorded.
- The sample of two qualifying base casts and untested hand or ring interactions leave the live effect open. The branch is an offline candidate.

### Individual hits

Times use the game clock. Visit numbers follow the combat starts. The final input before each hit is archived / the rule is the current-policy replay on that frame. A tilde marks a replay mismatch. Cues give the lead from the first reconstructed look in the current attack track, and lack of a cue time means the source or onset was not established in replay. Dash ages are before contact, with the rule/attack at the last recorded dash when within 1.3 s. The availability column is the policy’s one-dash model, not the game’s charge count. The raw logs do not record successful dash activation. An available heading is unproven unless the candidate model tests it.

#### live141

| Visit/time | HP | Weapon | Cue and last decision | Dash state and preceding press | Finding |
|---|---:|---|---|---|---|
| 1/2565.011 | 20 | AmmoWeapon | no attack-track lead, launch 0.87 s (callback), 1 timed ring(s), matching ring tracked 0.83 s before hit / down-right, combat/approach | unavailable / 0.51 s, urgent dash via shared boss reflex (cast) | ring followed the early dash, and the projected ring was absent again before contact |
| 1/2566.279 | 17 | Cast | 0.60 s track, launch 0.17 s (callback) / down-right, hazard escape | unavailable / 0.60 s, urgent dash via shared boss reflex (cast) | stood and swung before a second skull registered with the combo |
| 1/2588.932 | 25 | Cast | 0.64 s track, launch 0.20 s (callback) / hold + attack, combat/approach | unavailable / 0.34 s, urgent dash via shared boss reflex (cast) | dashed on the charge, then approached the stationary firing point again |
| 1/2590.181 | 20 | AmmoWeapon | no attack-track lead, launch 0.10 s (callback), 0 timed ring(s), HadesSpinPreview, source stone in memory 3.03 s before hit / down-left, hazard escape | unavailable / 0.31 s, urgent dash via shared boss reflex (spin) | dashed out from near the source, ring still caught him |
| 1/2590.532 | 80 | BidentSpin | 0.76 s track, launch 0.14 s (callback), 0 timed ring(s) / left, hazard escape | unavailable / 0.66 s, urgent dash via shared boss reflex (spin) | ring retreat had spent the dash, spin still reached him as he walked out |
| 1/2597.871 | 25 | Cast | 0.67 s track, launch 0.20 s (callback) / down-left, hazard escape | unavailable / 0.35 s, urgent dash via shared boss reflex (cast) | charge took the dash, the visible release came later and the walk reversed |
| 1/2606.126 | 10 | SwarmerMeleeSuperElite | no attack-track lead, launch 0.04 s (callback) / hold, combat/approach | ready / none recent | no urgent lane while attacking / charger reached the hero during the hold |
| 1/2611.079 | 20 | AmmoWeapon | no attack-track lead, launch 0.10 s (callback), 1 timed ring(s), matching ring tracked 0.07 s before hit / up-right, combat/approach | ready / none recent | stone count fell but the remembered ring supplied no active zone at contact / pressed walk with dash ready |
| 1/2614.187 | 13 | ShadeHunkerDownElite | no attack-track lead, launch 0.01 s (callback), Hades off-screen / hold + attack, combat/approach | ready / none recent | no urgent lane while the close shield hit, last input was attack |
| 1/2617.727 | 20 | AmmoWeapon | no attack-track lead, launch 0.59 s (callback), 1 timed ring(s), matching ring tracked 0.57 s before hit / up-left, combat/approach | unavailable / 0.15 s, urgent dash via shared boss reflex | first ring step ordered a dash in predicted time, but the recorded trajectory still intersected it |
| 1/2632.160 | 20 | AmmoWeapon | no attack-track lead, launch 1.36 s (callback), 1 timed ring(s), source stone in memory 3.17 s before hit / right, hazard escape | reserved / 0.39 s, urgent dash via shared boss reflex (spin) | recent dash covered a different earlier hazard / followed the walking guard |
| 1/2632.470 | 40 | BidentSpin | 0.70 s track, launch 0.13 s (callback), 1 timed ring(s) / down-right, hazard escape | unavailable / 0.70 s, urgent dash via shared boss reflex (spin) | dash spent at the preceding ring, still short of leaving spin range |
| 1/2637.985 | 28 | BidentSpin | 0.70 s track, launch 0.15 s (callback) / up-right, hazard escape | unavailable / 0.60 s, urgent dash via shared boss reflex (spin) | dash spent while the spin attack was tracked / the subsequent walk stayed in its lunge |
| 1/2668.475 | 35 | RubbleClear | no attack-track lead, launch 0.73 s (callback), matching ring tracked 0.72 s before hit / down, combat/approach | unavailable / 0.19 s, urgent dash via shared boss reflex | phase-ring dash was ordered within the nominal protection window / actual protection or landing could not be established |
| 1/2678.073 | 20 | AmmoWeapon | no attack-track lead, launch 1.13 s (callback), 0 timed ring(s) / up, hazard escape | ready / 0.87 s, urgent dash via shared boss reflex (cast) | no ring defence at contact, cast-root flag raised and hero unable to move in time |
| 1/2678.172 | 30 | GraspingHands | no attack-track lead, launch 0.62 s (callback), 3 known blast(s), break seen 0.54 s before hit / up, hazard escape | ready / 0.96 s, urgent dash via shared boss reflex (cast) | no hands zone at contact, still rooted by cast during overlapping ring retreat |
| 1/2686.637 | 20 | AmmoWeapon | no attack-track lead, launch 1.50 s (callback), 0 timed ring(s) / hold, combat/approach | ready / none recent | stationary in ordinary combat, no timed ring / source may have been out of the picture |
| 1/2688.997 | 21 | BidentArcCombo2 | 1.14 s track, launch 0.20 s (callback) / hold, combat/approach | ready / 1.25 s, urgent dash via shared boss reflex (arc) | dashed on first swing / arc tracking had already ended before the second contact |
| 1/2701.137 | 30 | GraspingHands | no attack-track lead, launch 0.45 s (callback), 3 known blast(s), break seen 0.38 s before hit / down-left, hazard escape | ready / none recent | hands zone supplied a walk only / footprint remained over hero |
| 1/2701.472 | 40 | BidentSpin | 0.82 s track, launch 0.15 s (callback) / down, hazard escape | unavailable / 0.29 s, hazard escape (spin) | prior dash spent while the spin and hands overlapped / two exits still in reach |
| 1/2710.736 | 12 | Cast | 0.71 s track, launch 0.22 s (callback) / down-right, hazard escape | unavailable / 0.38 s, urgent dash via shared boss reflex (cast) | first dash spent before skull contact / approach intervened between guarded frames |
| 1/2712.876 | 30 | BidentArcCombo2 | 1.13 s track, launch 0.05 s (callback) / hold, hazard escape | unavailable / 0.59 s, urgent dash via shared boss reflex (arc) | wall-dash spent on first swing, then no improving walk found at the second |
| 1/2725.283 | 20 | CastBeam360 | 2.48 s track, launch 1.19 s (callback), Hades off-screen / down-left, hazard escape | unavailable / 0.48 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2725.392 | 20 | CastBeam360 | 2.58 s track, launch 1.30 s (callback), Hades off-screen / down-left, hazard escape | unavailable / 0.59 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2725.502 | 20 | CastBeam360 | 2.69 s track, launch 1.41 s (callback), Hades off-screen / up-right, hazard escape | unavailable / 0.70 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2725.620 | 20 | CastBeam360 | 2.81 s track, launch 1.53 s (callback), Hades off-screen / down-left, hazard escape | ready / 0.81 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2726.432 | 30 | GraspingHands | no attack-track lead, launch 0.49 s (callback), 3 known blast(s), break seen 0.40 s before hit, Hades off-screen / down, hazard escape | unavailable / 0.74 s, urgent dash via shared boss reflex (beam) | beam dodge and recharge kept priority / hand blast followed overlapping hazards |
| 1/2738.076 | 20 | AmmoWeapon | no attack-track lead, launch 0.53 s (callback), 0 timed ring(s), source stone in memory 3.24 s before hit / hold + attack, combat/approach | ready / none recent | no ring zone while standing and attacking, dash was ready |
| 1/2751.839 | 20 | CastBeam360 | 3.41 s track, launch 3.22 s (callback) / down-left, combat/approach | ready / none recent | Dionysus puddle fire was taken for the beam launch. Real beam was still active after the estimate ended. |
| 1/2760.936 | 20 | CastBeam360 | 3.46 s track, launch 3.10 s (callback) / up-left, combat/approach | ready / none recent | Dionysus puddle fire was taken for the beam launch. Real beam was still active after the estimate ended. |

#### live142

| Visit/time | HP | Weapon | Cue and last decision | Dash state and preceding press | Finding |
|---|---:|---|---|---|---|
| 1/2404.713 | 30 | BidentSpin | 0.81 s track, launch 0.15 s (callback) / down-left, hazard escape | unavailable / 0.48 s, urgent dash via shared boss reflex (spin) | wind-up dash spent, then three walks still inside lunge reach |
| 1/2425.342 | 21 | Cast | 0.75 s track, launch 0.25 s (callback) / up, hazard escape | unavailable / 0.44 s, urgent dash via shared boss reflex (cast) | dash on charge spent before projectile contact / briefly stopped as the zone disappeared |
| 1/2434.835 | 20 | AmmoWeapon | no attack-track lead, launch 1.30 s (callback), 1 timed ring(s), Invisibility, matching ring tracked 1.26 s before hit / hold, combat/approach | unavailable / 0.20 s, urgent dash via shared boss reflex | dash issued with ring due, ended in the ring before the next useful order |
| 1/2438.916 | 19 | Cast | 0.98 s track, launch 0.32 s (callback) / down, hazard escape | unavailable / 0.57 s, urgent dash via shared boss reflex (cast) | dash was already spent, ordinary approach preceded skull zone appearing again |
| 1/2439.343 | 20 | AmmoWeapon | no attack-track lead, launch 0.93 s (callback), 1 timed ring(s), matching ring tracked 0.89 s before hit / hold + attack, combat/approach | ready / 1.00 s, urgent dash via shared boss reflex (cast) | ring due twice but no improving escape / swing followed on next look without zone |
| 1/2522.969 | 23 | Cast | no attack-track lead, launch 0.45 s (callback), Hades off-screen / up, combat/approach | ready / none recent | skull release outside tracked cue sequence while the hero remained cast-rooted |
| 1/2537.110 | 20 | AmmoWeapon | no attack-track lead, launch 1.08 s (callback), 1 timed ring(s), matching ring tracked 0.99 s before hit / hold, guarded hold | ready / 0.89 s, urgent dash via shared boss reflex (beam) | beam had spent dash earlier / it was eligible again but a ring-safe landing was not selected |
| 1/2583.020 | 17 | CastBeam360 | 1.46 s track, launch 0.96 s (callback), Hades off-screen / down-left, hazard escape | unavailable / 0.39 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2583.469 | 17 | CastBeam360 | 1.91 s track, launch 1.41 s (callback), Hades off-screen / up-right, hazard escape | ready / 0.84 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2584.257 | 17 | CastBeam360 | 2.70 s track, launch 2.20 s (callback), Hades off-screen / down-left, hazard escape | ready / 0.79 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2584.698 | 17 | CastBeam360 | 3.14 s track, launch 2.64 s (callback), Hades off-screen / up-right, hazard escape | unavailable / 0.38 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2584.806 | 17 | CastBeam360 | 3.24 s track, launch 2.75 s (callback), Hades off-screen / up-left, combat/approach | unavailable / 0.49 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2584.929 | 17 | CastBeam360 | 3.37 s track, launch 2.87 s (callback), Hades off-screen / up-left, combat/approach | unavailable / 0.61 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2585.037 | 17 | CastBeam360 | 3.48 s track, launch 2.98 s (callback), Hades off-screen / up-left, combat/approach | unavailable / 0.72 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2585.154 | 17 | CastBeam360 | 3.48 s track, launch 3.10 s (callback), Hades off-screen / up-left, combat/approach | ready / 0.84 s, urgent dash via shared boss reflex (beam) | Knew the wind-up, never promoted it to launched after Hades left the cue box. Beam guard centred a spoke on the hero every look until the estimate expired. |
| 1/2601.821 | 30 | GraspingHands | no attack-track lead, launch 0.75 s (callback), 2 known blast(s), break seen 0.67 s before hit / down, hazard escape | ready / none recent | hands footprint generated turns but a walk did not leave it before contact |
| 1/2602.300 | 15 | CastBeam360 | 3.47 s track, launch 2.77 s (callback) / down-left, hazard escape | unavailable / 0.39 s, hazard escape (beam) | After the hands hit, the hero barely moved through the late burns. A beam dash had been ordered and the remaining turns did not produce visible escape. |
| 1/2602.407 | 15 | CastBeam360 | 3.46 s track, launch 2.88 s (callback) / up, hazard escape | unavailable / 0.49 s, hazard escape (beam) | After the hands hit, the hero barely moved through the late burns. A beam dash had been ordered and the remaining turns did not produce visible escape. |
| 1/2602.508 | 15 | CastBeam360 | 3.46 s track, launch 2.98 s (callback) / up-right, hazard escape | unavailable / 0.59 s, hazard escape (beam) | After the hands hit, the hero barely moved through the late burns. A beam dash had been ordered and the remaining turns did not produce visible escape. |
| 1/2602.631 | 15 | CastBeam360 | 3.49 s track, launch 3.10 s (callback) / up-left, hazard escape | unavailable / 0.72 s, hazard escape (beam) | After the hands hit, the hero barely moved through the late burns. A beam dash had been ordered and the remaining turns did not produce visible escape. |
| 1/2602.746 | 15 | CastBeam360 | 3.50 s track, launch 3.21 s (callback) / down-right, hazard escape | ready / 0.83 s, hazard escape (beam) | After the hands hit, the hero barely moved through the late burns. A beam dash had been ordered and the remaining turns did not produce visible escape. |

#### live143

| Visit/time | HP | Weapon | Cue and last decision | Dash state and preceding press | Finding |
|---|---:|---|---|---|---|
| 1/3521.139 | 25 | Cast | 0.61 s track, launch 0.15 s (callback) / up, hazard escape | unavailable / 0.50 s, urgent dash via shared boss reflex (cast) | dash spent on charge / walked after release and then back into active dodge |
| 1/3539.619 | 25 | Cast | 0.66 s track, launch 0.23 s (callback) / up, hazard escape | unavailable / 0.35 s, combat/approach (cast) | recorded dash spent before contact, replay chose a swing on its frame |
| 1/3585.933 | 13 | ShadeHunkerDownElite | no attack-track lead, launch 0.01 s (callback), AttackRange_StartHold / hold, guarded hold | reserved / none recent | held at a guarded step, no urgent shield lane before contact |
| 1/3586.805 | 25 | Cast | 1.28 s track, launch 0.80 s (callback) / down-left, urgent dash via shared boss reflex | ready / none recent | tracking arrived late / a dash counted as ready but no improving dash selected |
| 1/3597.634 | 20 | AmmoWeapon | no attack-track lead, launch 1.03 s (callback), 1 timed ring(s), matching ring tracked 0.93 s before hit / hold, hazard escape | ready / 0.83 s, urgent dash via shared boss reflex (cast) | dash recharged by last look, projected ring due and no improving move selected |
| 1/3610.760 | 25 | BidentStrikeCombo2 | no attack-track lead, launch 0.09 s (callback) / down-right, hazard escape | ready / none recent | second throw hit before the first response to the combo lane |
| 1/3638.352 | 40 | BidentArcCombo3 | 0.14 s track, launch 0.13 s (callback) / up-left, combat/approach | ready / 0.78 s, urgent dash via shared boss reflex (arc) | closed arc ended, new wind-up was still predicted several tenths away when the real spin hit |
| 1/3643.893 | 20 | AmmoWeapon | no attack-track lead, launch 1.67 s (callback), 0 timed ring(s) / hold, combat/approach | ready / none recent | no ring guard and standing despite ready dash |
| 1/3653.129 | 30 | GraspingHands | no attack-track lead, launch 0.65 s (callback), 3 known blast(s), AttackArcOne_Start, break seen 0.63 s before hit / up, hazard escape | unavailable / 0.31 s, urgent dash via shared boss reflex | dash spent on another projected hazard / hands zone returned a walk afterwards |
| 1/3653.740 | 30 | BidentArcCombo1 | 0.71 s track, launch 0.08 s (callback) / up-left + dash, urgent dash via shared boss reflex | ready / 0.06 s, urgent dash via shared boss reflex (arc) | due dash ordered very close to first swing after a preceding hazard spent it / protection at impact unclear |
| 1/3654.050 | 30 | BidentArcCombo2 | 1.02 s track, launch 0.04 s (callback) / right, hazard escape | unavailable / 0.37 s, urgent dash via shared boss reflex (arc) | first-swing dash spent, second swing collided during attempted escape |
| 1/3675.833 | 20 | CastBeam360 | 2.38 s track, launch 1.26 s (callback) / hold, hazard escape | unavailable / 0.39 s, urgent dash via shared boss reflex (beam) | active spokes and recharge left a hold or short turns inside the field |
| 1/3678.190 | 11 | AmmoWeapon | no attack-track lead, launch 0.37 s (callback), 1 timed ring(s), matching ring tracked 0.32 s before hit / down-left, combat/approach | unavailable / 0.54 s, urgent dash via shared boss reflex (beam) | no ring guard during return from beam dodge, dash had been spent |
| 1/3698.094 | 20 | AmmoWeapon | no attack-track lead, launch 1.66 s (callback), 0 timed ring(s), source stone in memory 2.87 s before hit / down-left, combat/approach | ready / 1.18 s, urgent dash via shared boss reflex (spin) | source outside remembered ring windows, stand with dash ready |

#### live144

| Visit/time | HP | Weapon | Cue and last decision | Dash state and preceding press | Finding |
|---|---:|---|---|---|---|
| 1/2037.555 | 25 | Cast | 0.64 s track, launch 0.17 s (callback) / down-left, hazard escape | unavailable / 0.33 s, urgent dash via shared boss reflex (cast) | dash to moving skull was too early / subsequent turns stayed exposed |
| 1/2050.708 | 10 | BloodlessPitch | no attack-track lead, launch 0.08 s (callback) / right, combat/approach | ready / none recent | ordinary movement, no forecast pitch lane |
| 1/2090.586 | 10 | BloodlessPitch | no attack-track lead, launch 0.00 s (callback), AttackRange_StartHold / left, combat/approach | ready / none recent | ordinary movement, no forecast pitch lane |
| 1/2110.791 | 25 | Cast | 0.82 s track, launch 0.23 s (callback) / up, hazard escape | unavailable / 0.40 s, urgent dash via shared boss reflex (cast) | charge used dash / late contact after walking in the skull guard again |
| 1/2121.613 | 25 | BidentStrikeCombo2 | no attack-track lead, launch 0.11 s (callback) / down-right, hazard escape | ready / 0.85 s, urgent dash via shared boss reflex (cast) | second throw hit before the first response to the combo lane |
| 1/2148.274 | 25 | Cast | 0.70 s track, launch 0.17 s (callback) / right, hazard escape | unavailable / 0.38 s, urgent dash via shared boss reflex (cast) | dash spent on charge, approach resumed when the skull guard dropped momentarily |
| 1/2158.024 | 30 | BidentArcCombo1 | 0.72 s track, launch 0.12 s (callback) / down-left, hazard escape | unavailable / 0.30 s, urgent dash via shared boss reflex (arc) | pre-launch wall-dash, then hold and walking inside swing reach |
| 1/2158.251 | 30 | BidentArcCombo2 | 0.95 s track, launch 0.00 s (callback) / down-left, hazard escape | unavailable / 0.53 s, urgent dash via shared boss reflex (arc) | first-swing dash still recharging at the second swing |
| 1/2169.203 | 30 | GraspingHands | no attack-track lead, launch 1.15 s (callback), 4 known blast(s), break seen 1.05 s before hit / up-left, hazard escape | ready / none recent | guarded stand, then two turns remained within the hand footprint |
| 1/2169.688 | 20 | CastBeam360 | 2.91 s track, launch 2.77 s (callback) / up-left, hazard escape | unavailable / 0.44 s, hazard escape (beam) | After the hands hit, the hero barely moved through the late burns. A beam dash had been ordered and the remaining turns did not produce visible escape. |
| 1/2169.808 | 20 | CastBeam360 | 2.82 s track, launch 2.89 s (callback) / down, hazard escape | unavailable / 0.56 s, hazard escape (beam) | After the hands hit, the hero barely moved through the late burns. A beam dash had been ordered and the remaining turns did not produce visible escape. |
| 1/2169.922 | 20 | CastBeam360 | 3.03 s track, launch 3.01 s (callback) / down-right, hazard escape | unavailable / 0.68 s, hazard escape (beam) | After the hands hit, the hero barely moved through the late burns. A beam dash had been ordered and the remaining turns did not produce visible escape. |
| 1/2170.043 | 20 | CastBeam360 | 3.05 s track, launch 3.13 s (callback) / right, hazard escape | ready / 0.80 s, hazard escape (beam) | After the hands hit, the hero barely moved through the late burns. A beam dash had been ordered and the remaining turns did not produce visible escape. |
| 2/5029.316 | 23 | Cast | 0.63 s track, launch 0.16 s (callback) / up, hazard escape | unavailable / 0.32 s, urgent dash via shared boss reflex (cast) | charged skull used dash, subsequent downward walk in the same guard missed timing |
| 2/5051.427 | 10 | SwarmerMeleeSuperElite | no attack-track lead, launch 0.06 s (callback), HadesSpinPreview / up, hazard escape | reserved / none recent | reserved dash for Hades even with close chariot guard / walked |
| 2/5051.947 | 10 | SwarmerMeleeSuperElite | no attack-track lead, launch 0.05 s (callback) / up-right, hazard escape | unavailable / 0.38 s, hazard escape (spin) | dash spent on overlapping spin/charge guard, continued dodging on foot |
| 2/5056.485 | 10 | SwarmerMeleeSuperElite | no attack-track lead, launch 0.00 s (callback) / down-right, hazard escape | reserved / none recent | reserved dash for Hades, improving chariot walk insufficient |
| 2/5058.420 | 40 | BidentSpin | 0.64 s track, launch 0.14 s (callback) / down-right, urgent dash via shared boss reflex | ready / none recent | timed spin and recharged dash, but last word was walking guard |
| 2/5062.704 | 20 | AmmoWeapon | no attack-track lead, launch 0.67 s (callback), 1 timed ring(s), matching ring tracked 0.61 s before hit / hold, guarded hold | unavailable / 0.51 s, urgent dash via shared boss reflex (cast) | after a skull dash, approach refused and no matching active ring zone at hit |
| 2/5064.282 | 13 | Cast | 0.62 s track, launch 0.11 s (callback) / up-right, hazard escape | unavailable / 0.62 s, urgent dash via shared boss reflex (cast) | first dash spent on skull guard, next charge arrived before recharge |
| 2/5071.335 | 20 | AmmoWeapon | no attack-track lead, launch 1.82 s (callback), 0 timed ring(s), Hades off-screen / hold, combat/approach | ready / none recent | stationary without ring guard / last buttons alternate attack and idle |
| 2/5072.723 | 25 | Cast | no attack-track lead, launch 0.50 s (callback), Hades off-screen / hold, combat/approach | ready / none recent | stopped without any remembered skull lane, despite available dash |
| 2/5115.170 | 18 | AmmoWeapon | no attack-track lead, launch 0.63 s (callback), 2 timed ring(s), matching ring tracked 0.57 s before hit / down, combat/approach | unavailable / 0.69 s, urgent dash via shared boss reflex | earlier dash spent and ring veto refused the escape / went back to walk on next look |
| 2/5117.245 | 27 | BidentStrikeCombo3 | 0.65 s track, launch 0.10 s (callback) / down-left, hazard escape | unavailable / 0.44 s, urgent dash via shared boss reflex (combo) | dash spent from combo forecast, earlier tracking dropped and then resumed too late |
| 2/5133.656 | 20 | Cast | 0.69 s track, launch 0.21 s (callback) / down-right, hazard escape | unavailable / 0.37 s, urgent dash via shared boss reflex (cast) | dash spent on charge / several walking choices remained in the skull forecast |
| 2/5138.680 | 20 | AmmoWeapon | no attack-track lead, launch 1.24 s (callback), 1 timed ring(s), matching ring tracked 1.17 s before hit, Hades off-screen / hold, hazard escape | unavailable / 0.64 s, urgent dash via shared boss reflex | recent ring dash and next ring due, with no escape selected |
| 2/5139.127 | 20 | AmmoWeapon | no attack-track lead, launch 0.84 s (callback), 1 timed ring(s), source stone in memory 3.08 s before hit, Hades off-screen / up, combat/approach | ready / 1.09 s, urgent dash via shared boss reflex | next ring lacked an active zone as dash recharged |
| 2/5147.786 | 27 | RubbleClear | no attack-track lead, launch 0.40 s (callback), matching ring tracked 0.31 s before hit / hold, combat/approach | unavailable / 0.31 s, urgent dash via shared boss reflex | dash for phase ring, then stationary inside actual sweep when protection was over |
| 2/5161.436 | 20 | AmmoWeapon | no attack-track lead, launch 0.87 s (callback), 1 timed ring(s), matching ring tracked 0.78 s before hit / up, combat/approach | unavailable / 0.36 s, urgent dash via shared boss reflex (arc) | dash spent with arc tracked / projected ring walking was insufficient |
| 2/5197.895 | 14 | Cast | 0.64 s track, launch 0.33 s (callback) / down-right, combat/approach | unavailable / 0.64 s, urgent dash via shared boss reflex (cast) | late skull after previous dash, another cast rooted hero across contact |
| 2/5199.060 | 24 | GraspingHands | no attack-track lead, launch 1.08 s (callback), 1 known blast(s), HadesSpinPreview, break seen 0.97 s before hit / up, hazard escape | ready / none recent | unguarded approach until hand zone led to a late turn |
| 2/5199.570 | 40 | BidentSpin | 0.75 s track, launch 0.16 s (callback) / down, hazard escape | unavailable / 0.43 s, hazard escape (spin) | dash spent during overlapping spin and hands, then walking in the spin zone |
| 2/5233.787 | 18 | CastBeam360 | 3.41 s track, launch 3.38 s (callback) / down-left, combat/approach | ready / none recent | beam estimate already dropped while late beam damage was still possible |
| 2/5241.363 | 36 | MobilityCombo4 | 0.78 s track, launch 0.27 s (callback) / hold, guarded hold | unavailable / 0.27 s, urgent dash via shared boss reflex (spin) | dash preceded the mobility spin contact by about its full protection window / wall stop or hitbox timing unresolved |
| 2/5264.744 | 11 | GraspingHands | no attack-track lead, launch 1.30 s (callback), 4 known blast(s) / up-left, hazard escape | ready / none recent | hands guard walked without dash, but stayed inside the active area |
| 2/5280.752 | 36 | BidentSpin | 0.68 s track, launch 0.24 s (callback) / down, hazard escape | unavailable / 0.27 s, urgent dash via shared boss reflex (spin) | charged spin dash preceded hit / walking follow-up did not clear its swept footprint |

### Damage assignment for the qualifying hits

| Finding | Hits | HP |
|---|---:|---:|
| skull early | 14 | 297 |
| beam unseen | 12 | 216 |
| spin early | 6 | 210 |
| ring spent | 6 | 198 |
| ring missing | 10 | 191 |
| arc early | 6 | 171 |
| beam overlap | 9 | 155 |
| hands late | 5 | 125 |
| helper | 8 | 86 |
| skull second | 3 | 67 |
| phase | 2 | 62 |
| hands overlap | 2 | 60 |
| ring veto | 3 | 60 |
| skull missing | 2 | 48 |
| ring early | 2 | 40 |
| beam cue | 2 | 40 |
| arc chain | 1 | 40 |
| spin veto | 1 | 40 |
| hands missing | 1 | 30 |
| thrust early | 1 | 27 |
| skull veto | 1 | 25 |
| ring near | 1 | 20 |
| ring landing | 1 | 20 |
| beam turn | 1 | 20 |
| beam expiry | 1 | 18 |
| Total | 101 | 2266 |

### Attack base rates

Launch counts deduplicate the attack probe sequence within each session. Matching uses a same-visit time window, with the nearest plausible front for rings, skulls and hands. Combo skulls are included in HadesCast, which accounts for two hits whose damage rows say HadesBidentStrikeCombo2. HadesAmmoDrop creates a stone and HadesWrath spawns urns. Their downstream damage appears under HadesAmmoWeapon and HadesGraspingHands. The unpaired column represents recorded attacks with no attributed damage. A callback can be missing, a close pair of sources can be ambiguous, and a single cast can inflict several ticks.

| Weapon or projectile family | Callback launches | Launches paired with damage | Launches without paired damage | Damage events |
|---|---:|---:|---:|---:|
| BloodlessPitch | 2 | 2 | 0 | 2 |
| HadesAmmoDrop | 122 | 0 | 122 | 0 |
| HadesAmmoWeapon | 63 | 21 | 42 | 21 |
| HadesBidentArcCombo1 | 18 | 2 | 16 | 2 |
| HadesBidentArcCombo2 | 18 | 4 | 14 | 4 |
| HadesBidentArcCombo3 | 18 | 1 | 17 | 1 |
| HadesBidentSpin | 84 | 8 | 76 | 8 |
| HadesBidentStrike | 45 | 0 | 45 | 0 |
| HadesBidentStrikeCombo3 | 23 | 1 | 22 | 1 |
| HadesCast | 126 | 20 | 106 | 20 |
| HadesCastBeam | 2 | 0 | 2 | 0 |
| HadesCastBeam360 | 15 | 8 | 7 | 26 |
| HadesGraspingHands | 91 | 8 | 83 | 8 |
| HadesMobilityCombo4 | 11 | 1 | 10 | 1 |
| HadesRubbleClear | 5 | 2 | 3 | 2 |
| HadesWrath | 99 | 0 | 99 | 0 |
| PunchingBagUnitWeapon | 27 | 2 | 25 | 2 |
| ShadeHunkerDownElite | 26 | 2 | 24 | 2 |
| ShadeSpearTouchdown | 3 | 1 | 2 | 1 |
| SwarmerMeleeSuperElite | 47 | 5 | 42 | 6 |

### A third review, late (Codex, of the first version 8624fe68, read on 31 December after the merge)
- *The beam clock depends on whether an unseen enemy's row was sent* (`camera_view.py`: an enemy without a row at the look before counts as having stayed in view, meant for spawns). True of made-up input, but no such case in five sessions' Hades fights nor in all of live145 (`runtime/analysis/400/gaps.py`): a row goes missing only while Hades is invisible, and he is back within 0.17 s of the wind-up's start. The one longer case (live142, 0.73 s into a beam pose) shows him drawn all the time in the clip. No change.
- *A reckoned launch blocks the real one, or leaves beams that never came*: the first part was mended before the merge (a launch seen up to 0.3 s later replaces it). Open, never seen live: a fan of three taken for eighteen beams if his health passes half while he is out of the picture after the reckoned launch, and beams reckoned for a wind-up that was broken off unseen (they end by themselves after 3.3 s).
- *The what-if starts at the recorded place*, so decisions changed before the launch are not in it: right; the live check decides.

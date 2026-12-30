# 367: Leave the Hydra Summoner's boulder footprint

Status: DONE, merged 30 December 2026; live check open

## Goal

Reduce hits from the main Hydra's aimed boulders while preserving dry footing, Roar and Slam defence, side-head defence and attacking time.

## Evidence and change

- The independent audit joined unique probe launches to damage by weapon and time. In live134, 21 boulders caused 13 hits and 149 HP lost. All 13 hits were inside the 380 by 228 ellipse centred at the hero's launch position. Six misses were outside and two were inside at the nominal impact time. Death Defiance protection is consistent with the two inside misses. Of the 21 launches, 17 had a dash order 0.01 to 0.15 s after launch.
- Live133 had 15 launches, 11 hits and 132 HP lost. All 11 hits were also inside the ellipse at their measured impact time. A hit arrived 0.653 to 0.974 s after launch across live129, live133 and live134. The shorter impacts in live133 make a fixed 0.91 s dash unsafe as a general rule.
- The installed animations identify the Summoner by its green head. Its boulder has the Roar wind-up. Its ordinary Slam starts from idle and its summon opens its mouth. The recogniser runs before combat selection and uses the elapsed decision interval to admit a fresh fire cue after a slow decision. A subsequent cue 1.18 to 1.60 s from the preceding release can arm another footprint within the throws allowed by the visible health-bar phase. A cadence match also keeps the Slam model because an unposed fire cue is ambiguous.
- The policy remembers its own interpolated position at release. It starts a dry walk immediately from idle, keeps the footprint closed through the impact window and redirects a reflex walk that goes deeper when a checked exit exists. It can dash to a checked landing if the walk is too slow. Existing lava escapes and urgent attacks retain priority. The boulder asks for a rescue Call only on a late decision inside the footprint, when the dash is recharging and no checked walk clears in time.
- Changed walks check the route to the edge and at least 0.50 s of travel. When all longer exits fail, a shorter dry exit uses the existing timed island walk. The combat environment releases the movement key after 0.10 game seconds at normal speed. The extended held-walk path applies to Asphodel combat and miniboss rooms. The Hydra room uses the timed path for that fallback.

## Offline verification

| Capture | Launches and recorded hits | Recognised | Hits outside the footprint in the movement model | Launches that missed with changed departure | Same-observation decisions changed |
| --- | --- | ---: | ---: | ---: | ---: |
| live128 | 0 launches | 0 | 0 | 0 | 0 |
| live129 | 4 launches, 1 hit, 12 HP | 3 | 1 | 2 | 13 |
| live130 | 0 launches | 0 | 0 | 0 | 0 |
| live131 | 0 launches | 0 | 0 | 0 | 0 |
| live132 | 0 launches | 0 | 0 | 0 | 0 |
| live133 | 15 launches, 11 hits, 132 HP | 13 | 9 | 3 | 102 |
| live134 | 21 launches, 13 hits, 149 HP | 21 | 13 | 8 | 174 |
| Total | 40 launches, 25 hits, 293 HP | 37 | 23 | 13 | 289 |

- Each changed departure on a recorded miss counts as potentially unnecessary, including cases where the original action already cleared the boulder. Zero non-boulder releases were classified as boulders. Three unmatched launches include one hit. At 1322.223 in live133 the main head was outside the cue box when it fired. The replay called `_hydra_threats` on the surrounding looks, and the visibility filter withheld the new `firedAgo` even on re-entry. The recogniser leaves that launch alone. At 3410.457 in live134 elapsed-time freshness recovers the cue, and at 4798.307 in live133 the wider cadence range recovers the repeat.
- On the same observations, 289 of 25,871 Hydra decisions changed, with zero changed steps crossing lava in the checked segments. There were zero differences across 9,429 control decisions. The policy lost 0.97 s of attack, special or cast button time and gained 1.32 s elsewhere. These are observed decision intervals, independent of whether the attacks would connect. Integration ordered two Calls within 1 s of launches, the revised replay ordered one and the recorded inputs sent two.
- The movement model feeds the chosen motion back during each boulder window while the rest of the room recording stays fixed. It uses 540 units/s walking, a 300-unit dash over 0.165 s, 0.20 s of attack root and the observed decision intervals. Both the 105-unit capped model and the uncapped model had zero lava-intersecting steps and put the hero outside at 23 of 25 recorded hits, covering 269 recorded HP. Both models bound an explicitly timed walk to 0.10 s. This remains an inference from fixed enemy motion and recorded hazards.
- Reproduction under the shared analysis lock uses `runtime/analysis/367/audit.py liveNNN`, `movement.py liveNNN [uncapped]` and `score.py [uncapped] live129 live133 live134`. Add live128, live130, live131 and live132 to the capped replay and score to reproduce all controls. The scratch directory holds the room cuts, score files and the visibility trace for 1322.223. Measurement joins use probe and damage labels. Both policies receive the same source observations after the usual visible shot and warning adapters.
- `python -m pytest -q tests/test_hydra*.py tests/test_roar_rows.py tests/test_asphodel_crusher.py tests/test_protective_dash.py tests/test_megagorgon_shots.py tests/test_call.py` passed 433 tests. Mutations that removed either visibility check or shortened the freshness cutoff to 0.10 s each failed the corresponding regression tests. Pyflakes passed for the three changed Python files.

## Live check and open questions

At normal speed, count every measured Summoner boulder launch in the denominator, including launches the policy does not recognise. Join hits by weapon and impact time. Count actual Call orders within 1 s after a launch, including unrecognised launches, and check the clip to see whether the Call was a rescue or another use. Match weapon and heat when comparing attack rate and other damage per Summoner visit.

- Interim pass at 6 or fewer boulder hits out of 18. Full pass at 14 or fewer out of 40. Both require zero confirmed rule-induced lava entries.
- Revert at 24 or more boulder hits out of 40 or on a confirmed new lava entry caused by the rule. Continue collecting between the limits. Changes in attack rate, Roar, Slam or side-head damage, or Calls are prompts to review the relevant clips and check for an attributable change in defence.
- The replay held enemy motion and attack times fixed. Net damage from Roars, Slams and side heads, and the effects of reframing, input hold variation, interrupted movement or a different dash cooldown remain open until the live check. No live session was started for this task.

## Second reviews (30 December) and the lead's fixes

A fresh Codex session: fix first (one finding). A Claude session: merge after one small fix. The lead's fixes were tested, not re-reviewed.

- A dash meant for one of the Hydra's darts was replaced by standing still, because the landing lay nearer the footprint. Such a dash now keeps its way (`_hydra_dart_dodge`).
- The 0.50 s lava check preferred an exit that is dry for long but too slow to one that gets him out in time (live133 at 4795.48, still inside at the hit). A short exit in time is now taken, as a timed walk.
- Outside the footprint he stood 489 to 614 units off, because the same look-ahead stopped his walk. A single timed step that stays outside is now allowed.
- In the reviewer's closed-loop model without a start delay 13 of 13 scored launches of live133 and 20 of 20 of live134 clear (before the fixes 32 of 33).
- **Kept for the first live session, to be judged by it:** the Slam's defence stays up at the second and third boulder. In the model with a 0.08 s start delay the presses of swing and cast in those windows fall from 13 to 2, and the dashes rise from 3 to 13. No recorded follow-up was a Slam. Count the attacking time after follow-ups apart; if they stay clean, take that zone away there.

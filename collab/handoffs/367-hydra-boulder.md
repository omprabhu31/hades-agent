# 367: Leave the Hydra Summoner's boulder footprint

Status: Ready for offline review. Live check open.

## Goal

Reduce hits from the main Hydra's aimed boulders while preserving dry footing, Roar and Slam defence, side-head defence and attacking time.

## Evidence and change

- The independent audit joined unique probe launches to damage by weapon and time. In live134, 21 boulders caused 13 hits and 149 HP lost. All 13 hits were inside the 380 by 228 ellipse centred at the hero's launch position. Six misses were outside and two were inside at the nominal impact time. Death Defiance protection is consistent with the two inside misses. Of the 21 launches, 17 had a dash order 0.01 to 0.15 s after launch.
- Live133 had 15 launches, 11 hits and 132 HP lost. All 11 hits were also inside the ellipse at their measured impact time. A hit arrived 0.653 to 0.974 s after launch across live129, live133 and live134. The shorter impacts in live133 make a fixed 0.91 s dash unsafe as a general rule.
- The installed animations identify the Summoner by its green head. Its boulder has the Roar wind-up. Its ordinary Slam starts from idle and its summon opens its mouth. A recent visible Roar wind-up and a fresh visible fire cue from this variant start the first footprint. A fresh cue near the observed repeat interval can start another footprint within the number of throws allowed by the visible health-bar phase. Unclassified fire cues still use the existing Slam handling.
- The policy remembers its own interpolated position at the release. It looks for a dry exit on foot and keeps the footprint closed through the measured impact window. It can dash to a checked landing if the walk is too slow. Existing dashes, Calls, lava escapes and moving reflexes have priority. A replacement is checked against terrain, pits, lava, nearby attacks and drawn shots. The policy reads only observations after the visibility filter.

## Offline verification

| Capture | Launches and recorded hits | Recognised | Hits outside the footprint in the movement model | Launches that missed with changed departure | Same-observation decisions changed |
| --- | --- | ---: | ---: | ---: | ---: |
| live128 | 0 launches | 0 | 0 | 0 | 0 |
| live129 | 4 launches, 1 hit, 12 HP | 3 | 1 | 2 | 19 |
| live130 | 0 launches | 0 | 0 | 0 | 0 |
| live131 | 0 launches | 0 | 0 | 0 | 0 |
| live132 | 0 launches | 0 | 0 | 0 | 0 |
| live133 | 15 launches, 11 hits, 132 HP | 12 | 9 | 3 | 100 |
| live134 | 21 launches, 13 hits, 149 HP | 20 | 12 | 8 | 191 |
| Total | 40 launches, 25 hits, 293 HP | 35 | 22 | 13 | 310 |

- Each changed departure on a recorded miss counts as potentially unnecessary, including cases where the original action already cleared the boulder. Zero non-boulder releases were classified as boulders. The five unmatched boulders include three recorded hits. The phase and cadence rule leaves gaps when a repeat cannot be confirmed by a visible cue.
- On the same observations, 310 of 25,871 Hydra decisions changed, with zero changed steps crossing lava in the checked segments. There were zero differences across 9,429 control decisions in pre-boss, post-boss and separate B_Combat01 replays. Differences include foregoing the immediate Slam dodge, starting a dry walk and holding position outside the footprint. The policy spent 0.97 s less on attack, special or cast decisions that turned into other actions, and gained 1.32 s of those decisions elsewhere. This uses the observed intervals after each changed decision and measures button time.
- The movement model feeds the chosen motion back during each boulder window, leaving the rest of the room recording fixed. It uses 540 units/s walking with a 105-unit pulse cap, a 300-unit dash over 0.165 s, 0.20 s of attack root and the observed decision intervals. The 22 projected clearances account for 257 recorded HP. Two projected clears in live133 are within 2% of the ellipse edge. There were zero modelled lava steps with the pulse cap. An exploratory variant that held walks for up to 0.25 s without the cap had two adjacent lava-intersecting segments on the same escape. Long uninterrupted holds and crossed attack lanes still need live verification.
- Reproduction under the shared analysis lock uses `runtime/analysis/367/audit.py liveNNN`, `movement.py liveNNN` and `score.py live128 live129 live130 live131 live132 live133 live134`. The room cuts, traces and score are in the same scratch directory. See `score.txt` for individual launches. Measurement joins use the probe and damage labels. Both policies receive the same source observations after the replay's normal visible shot and warning adapters.
- `python -m pytest -q tests/test_hydra*.py tests/test_roar_rows.py tests/test_asphodel_crusher.py tests/test_protective_dash.py tests/test_megagorgon_shots.py` passed 262 tests. Loading the base policy with the new tests failed both action regressions and the six cases that exercise the new state or guard. Pyflakes passed for the three changed Python files. The full suite was outside the brief.

## Live check and open questions

At normal speed, collect at least 40 Summoner boulder launches and compare with these 40 recorded launches. Match weapon and heat when comparing attack rate and other damage per Summoner visit. Review the clips around changed escapes, especially any long input holds.

- Pass at 14 or fewer boulder hits out of 40, with zero rule-induced lava contacts and no increase in observed non-boulder damage per matched visit. Require at least 95% of the baseline attack rate.
- Revert at 24 or more boulder hits out of 40, on a confirmed new lava entry caused by the rule, on an attributable new Roar, Slam or side-head hit, or if the attack rate falls below 90% of baseline. Continue collecting if the result is between the limits.
- The replay held enemy motion and attack times fixed. Net damage from Roars, Slams and side heads, and the effects of reframing, input hold variation, interrupted movement or a different dash cooldown remain open until the live check. No live session was started for this task.

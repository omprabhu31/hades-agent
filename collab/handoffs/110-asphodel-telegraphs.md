# 110: Dodge the Wave-Maker's wave and the Bone-Raker's follow-up swing
Status: DONE for the Wave-Maker (merged 2026-12-16; live check pending); Bone-Raker swing not done
Owner: Codex

## Goal
In Asphodel the hero leaves the path of a Wave-Maker's wave once its charge is drawn, and reacts to the Bone-Raker's follow-up swing, without walking into lava or giving up attacks needlessly.

## Context
- Source: 109, `runtime/analysis/asphodel2/report.md` in the main checkout (first entry of `git worktree list`), with its scripts and `hits.jsonl`, `cues.jsonl`. live075 and live076: 400 Asphodel hits, 2,215 HP.
- Wave-Maker (`BloodlessWaveFist` and `BloodlessWaveFistElite`): 590 HP in 89 hits, the largest source. The pose `Enemy_BloodlessWaveAttacks_Start` is in obs and appears nowhere in `agent/` (lead checked). Drawn for a median 0.83 s (0.41 to 7.23 over 146 poses); facing changes by a median 0.6 degrees during it, p90 12.9. At 83 hits with a position and angle, the hero's lateral offset from the facing line was a median 25 units, p90 147.
- Game data, as cited in the 109 report: `PreAttackDuration = 0.8` (`Scripts/WeaponData.lua` `BloodlessWaveFistWeapon`); projectile speed 150, acceleration 1050, range 1300, start delay 0.08 s, rectangle about 120 by 160. The weapon also sets `AITrackTargetDuringCharge = true`, so a sidestep too early may be followed; check this against the recorded angles of a moving hero. The elite chains a second wave (`BloodlessWaveFistWeaponElite2`). The enemy recoils when it fires, so its later position is not the launch point.
- No projectile row exists for the wave: after release the policy must remember the launch pose, facing and age from what it has seen.
- Bone-Raker (`BloodlessNakedBerserker`): 208 of 243 HP with the follow-up pose `Enemy_BloodlessNakedBerserkAttacks_PreFire2` showing. Only the opening pose is in `_LUNGE_REACH` (`agent/policy/heuristic.py`).
- 109's "estimated saving" figures are ceilings, not predictions. Its facing convention was inferred from hits; verify it independently, e.g. against the enemy-to-hero direction at launch.
- 108 (branch `fix/108-asphodel-latency`, in review) changes `agent/env/navigation.py` and `agent/macro/planner.py`. Do not touch those files.

## Work
1. Wave-Maker: a timed corridor threat in `_asphodel_threats` (the Spreader lanes there are the closest precedent), covering the late charge, the flight and the elite's second wave. Choose the sidestep by existing lava, pit and hazard checks; if neither side is safe, do not force one. Drop the threat when the pose is cancelled or the enemy dies before release. Handle several Wave-Makers at once.
2. Bone-Raker: respond to `PreFire2` with the existing reflex if its timing allows; otherwise say what does.
3. Keep attacking where the wave cannot reach. Report how many attacks are lost.
4. Tests for both: charge, release memory, elite second wave, cancel, lava on one side and on both sides, no effect outside Asphodel enemies.

## Scope
May edit `agent/policy/heuristic.py`, tests, `docs/knowledge/enemies_bosses.md` (these two rows), this Report. Commit only on `fix/110-asphodel-telegraphs`, staging specific paths, trailer `Co-Authored-By: Codex <noreply@openai.com>`.

## Acceptance criteria
- Closed-loop projection over the recorded Wave-Maker and Bone-Raker hits: hits avoided against main, by enemy, with lava or pit entries counted. State the assumptions.
- Full live075 and live076 replay: changed decisions by room family (Tartarus and Fury 0), attacks lost, 180-degree reversals per minute in Asphodel against main (104 cut these; do not bring them back).
- Decision CPU p99 in Asphodel no worse than main by more than 10%.
- Full suite once at the end, `pyflakes scripts agent` and `git diff --check` clean.

## Hard rules
- The user is working on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and stream large logs line by line. Never launch the game, touch saves or install the mod.
- Visible information only (AGENTS.md rule 5): the policy reads obs, never `info`.
- Public repo: never commit clips, logs, frames or game files. Analysis output goes in the main checkout's `runtime/analysis/110/`. No absolute home paths or personal details in committed files.
- British English, no em-dashes. Every number traces to a command you ran; label inference; report negative results.
- Must not touch: `mod/`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents. Be economical with reading and output.

## Report
Implemented on `fix/110-asphodel-telegraphs` against main `64bbb47`. The Wave-Maker guard uses the current drawn facing through late charge, then projects the accelerating wave from the last pre-recoil position. Recent visible fire can give the final locked facing. It tracks overlapping releases separately and uses the existing terrain, lava and hazard checks for each dodge. The Bone-Raker follow-up uses the same guarded escape scorer with dash priority. No bridge changes or live game work.

The facing check used 22 release samples in which the hero moved at least 30 units between observations. The median facing error against the bearing to the hero was 2.0° with world Y opposite the sine and 65.8° with the other sign. Across those releases, the facing moved by a median 6.2° and the hero's relative bearing moved by 2.3°. The engine can track the hero, so the guard continues to read facing up to release. Across 38 sampled Bone-Raker follow-ups, the last drawn sample preceded release by a median 0.06 s. That gives a walking pulse too little time to clear the sweep at close range.

### Recorded decision replay

`compare_replay.py main live075 live076` and `compare_replay.py fix live075 live076` reused all matching action rows in the two 108 extracts. Both versions received the same observations and recorded input feedback. Counts compare the final movement, button and aim. An attack or cast is lost when its baseline button is replaced, and gained when the candidate supplies that button in a different decision.

| Extract | Asphodel combat changed | Asphodel mini-boss changed | Tartarus changed | Fury changed | Other changed | Attack lost / gained | Cast lost | Asphodel CPU p99 main → fix |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live075 | 129 / 3,650 | 0 / 0 | 0 / 23,873 | 0 / 6,680 | 0 / 1,876 | 13 / 6 | 5 | 24.12 → 23.97 ms |
| live076 | 355 / 3,847 | 0 / 272 | 0 / 21,631 | 0 / 6,570 | 0 / 1,822 | 28 / 0 | 14 | 41.83 → 36.16 ms |

CPU p99 includes policy and navigator thread CPU. No special presses changed. Following 104's A, B, A measure within about 0.6 game seconds, skipping stationary decisions, exact 180° reversals rose from 24 to 25 (2.19 to 2.28/min) in live075 and from 10 to 16 (0.60 to 0.96/min) in live076. The 135–180° rates rose from 4.20 to 4.29/min and 1.08 to 1.50/min. Rates use 0.054 s per bridge frame.

### Closed-loop projection

`project.py main live075 live076` and `project.py fix live075 live076` evaluated 125 hit rows from 109. There were 50 rows without an eligible final action window in the two 108 extracts and seven without a collision proxy. The closed loop starts from the same recorded hero position up to 33 frames before a wave hit and up to 28 before a Bone-Raker hit, after warming both policies on recorded feedback. It reuses measured movement when the movement and dash input match the recording. Changed inputs use 540 units/s walking and a 300-unit dash, with aligned terrain and observed lava checks. Enemies, cue timing, damage and other observations stay recorded. Waves use candidate drawn lanes with a 130-unit half-width and a 90-unit along-axis margin around the recorded impact. Bone-Raker uses a 325-unit radius around the nearest same-type attacker at impact. These proxies omit engine collision details, dash invulnerability and enemy re-aiming in response to projected movement.

| Attacker | Scored / recorded | Main → fix projected hits | Avoided / added vs main | Main → fix lava entries | Main → fix pit entries |
| --- | ---: | ---: | ---: | ---: | ---: |
| Wave-Maker | 51 / 71 | 5 → 5 | 0 / 0 | 7 → 8 | 0 → 0 |
| Elite Wave-Maker | 5 / 18 | 0 → 0 | 0 / 0 | 3 → 1 | 0 → 0 |
| Bone-Raker | 12 / 36 | 1 → 1 | 0 / 0 | 0 → 0 | 0 → 0 |

The main projection reproduced only six hits. This model and sample do not establish a damage reduction. Reversals rose in both replays and the standard Wave-Maker windows added one lava entry, despite fewer total lava entries. The replay results leave the movement and damage goals open.

A sensitivity run with `project-anchored.py` starts at the first changed movement or button in the preceding 24 frames for Bone-Raker and 28 for waves. It scored 48 windows and projected zero avoided hits, two added standard Wave-Maker hits and one added Bone-Raker hit. Elite Wave-Maker stayed at zero. It projected one lava entry in both variants and zero pit entries.

### Checks

`python -m pytest -q tests` in the `hades` environment passed 1,637 tests with 88 skipped. `python -m pyflakes scripts agent` and `git diff --check` were clean. The 16 new tests exercise late charge, release memory and expiry, simultaneous casters, both elite waves, missing elite pose samples, cancellation and death, terrain checks on single and double lava banks, stationary attacks outside the corridor, and Asphodel/enemy scoping.

The replay and projection commands ran under `nice -n 19` with a single heavy process at a time. The scripts, CSVs, projections and logs are in the main checkout under `runtime/analysis/110/`. The 108 and 109 extracts were read in place.

### Round 2

**Do not merge.** The fitted recorded-path model reproduced 47 of 48 holdout hits (97.9%). The first-deviation projection estimates six avoided hits and zero added on live076, with one additional lava entry. Exact 180° reversal frequency improved over round 1 and remains above main.

#### Recorded-path validation

The 108 extract opened the input and episode ledgers for the first live075 run only. All 50 missing action windows were later batches (35 in live075b, 15 in live075c). Reusing the 109 visit index to filter the raw logs recovered 5,441 action rows across live075b/c/d. All 125 hit windows now have action observations. The five missing elite-wave proxies had no lane passing the earlier pose-and-residual filter. One Bone-Raker row had no same-type unit present at the damage observation and the other had same-type units 1,983 and 2,412 units away. Earlier shot samples recovered the relevant releases for all seven. The fitted model reproduces six of these seven hits.

I streamed only the Asphodel visit frames into compact path extracts. The bridge's diagnostic shot events timestamp releases and distinguish the two Bone-Raker projectiles. They supply measurement labels only. Policy traces use the same visible observations as the original replay. Clock tolerance is ±0.15 s around the first logged damage observation.

The wave fit kept speed 150, acceleration 1,050, range 1,300 and the 85-unit barrel offset. The selected delay was 0.04 s with a 150-unit longitudinal half-length and a 120-unit lateral half-width, using the last drawn origin and angle. These are effective collision tolerances for the sampled path. The fitted Bone-Raker proxy uses a 180-unit reach from the visible moving owner, an 80° angular pad around the script's alternating arcs, and tests 0.025–0.17 s after release. I selected both on live075 using twice the reproduced-hit count minus unconfirmed overlaps and applied the same models to live076.

| Extract | Attack | Script-shaped model | Fitted model | Fitted overlaps without a hit / overlaps | Fitted overlaps without a hit / drawn releases |
| --- | --- | ---: | ---: | ---: | ---: |
| live075, fit | Wave-Maker, both variants | 40/48 | 48/48 | 6/54 | 6/80 |
| live076, holdout | Wave-Maker | 37/41 | 41/41 | 5/47 | 5/60 |
| live075, fit | Bone-Raker, both swings | 27/29 | 29/29 | 11/27 | 11/126 |
| live076, holdout | Bone-Raker, both swings | 6/7 | 6/7 | 2/4 | 2/33 |

For the unfitted wave misses, the median/p90 absolute lateral residual was 27/96 units in live075 and 9/30 in live076. Where a missed hit had a geometric contact outside the time tolerance, the median/p90 timing error was 0.205/0.258 s (4 of 8) and 0.199/0.199 s (2 of 4). The other misses had no predicted contact. The sole fitted miss was a holdout Bone-Raker hit with no geometric contact. The closest sampled footprint within tolerance was 24.5 units beyond reach and 0.02° off the axis. An unconfirmed overlap can include obstruction, invulnerability, or incomplete attack attribution. The Bone-Raker holdout is small.

#### Counterfactual and decision funnel

The primary comparison follows the recorded path until the first applied movement, button or aim difference between main and the candidate on the same observation. It applies only that changed input pulse, then translates subsequent measured displacement from the new position. Only movement or dash differences produce simulated displacement. Changed walks use 540 units/s and changed dashes use 300 units over 0.12 s. Terrain comes from the aligned room map and visible lava footprints. Enemies, aiming, timing and hit reactions remain recorded. Contacts within the original hit window count as retained hits. Added hits are new geometric contacts on drawn releases that had no modelled contact or attributed hit on the recorded path.

| Extract | Attacker | Applied-action / movement deviations in recorded hit windows | Projected avoided / added | Projected lava entries main → candidate |
| --- | --- | ---: | ---: | ---: |
| live075 | Wave-Maker | 23 / 20 | 3 / 1 | 0 → 2 |
| live075 | Elite Wave-Maker | 14 / 14 | 4 / 3 | 1 → 3 |
| live075 | Bone-Raker | 14 / 14 | 5 / 0 | 0 → 0 |
| live076 | Wave-Maker | 32 / 30 | 5 / 0 | 1 → 1 |
| live076 | Bone-Raker | 2 / 2 | 1 / 0 | 0 → 1 |

Lava totals include hit windows and deviating initially clear release windows. Counts are per projected window and may include repeated regions of a visit. There were zero pit entries. Simulating every changed movement or dash instead of only the first gave 12 avoided and zero added in live076, with lava entries rising from one to five. These are counterfactual model results. They omit live enemy re-aiming and dash invulnerability.

| Extract | Attacker | Flagged / recorded hits | Median lead when flagged | Walk / dash / no new escape input |
| --- | --- | ---: | ---: | ---: |
| live075 | Wave-Maker | 22/30 | 0.280 s | 16 / 1 / 13 |
| live075 | Elite Wave-Maker | 15/18 | 0.276 s | 12 / 1 / 5 |
| live075 | Bone-Raker | 9/29 | 0.244 s | 6 / 1 / 22 |
| live076 | Wave-Maker | 29/41 | 0.293 s | 23 / 3 / 15 |
| live076 | Bone-Raker | 2/7 | 0.246 s | 2 / 0 / 5 |

In live076, 12 wave hits and five Bone-Raker hits had no matching exposed footprint flagged by the policy before impact. No changed movement was emitted for one wave window with dash cooldown and one with no new escape. Two wave windows and one Bone-Raker window had under 0.12 s of lead. The live075 funnel also records a standard wave with lava or pit/wall constraining exits. The funnel records the limiting factor inferred from each replay, including when an earlier reflex owns the decision. It does not identify the game's true collision result. Frame 97930 is the held-out avoided Bone-Raker hit. Its recorded damage weapon was `BloodlessMeleeBerserker2`. The narrower follow-up is retained on this branch for that measured benefit despite the lava result elsewhere in its windows.

#### Changes, replay and checks

The wave guard now leaves safe actions alone, prefers an improving heading that does not reverse when one is available, and reserves wave dashes for the urgent escape check. The Bone-Raker follow-up now uses a 210-unit reach. On the recovered live075 actions, the narrow follow-up offered a benefit in the multi-deviation ablation. The wave-only variant projected zero avoided Bone-Raker hits and the narrow follow-up variant six, with one additional lava entry in the hit windows. A longer bank guard worsened the elite-wave projection in training and was dropped. The choices were made on live075 before evaluating round 2 on live076.

| Original 108 extracts | Asphodel decisions changed | Sword lost / gained | Cast lost | Asphodel 180° reversals/min | Asphodel 135–180° reversals/min | Decision CPU p99 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| live075 | 90/3,650 | 10 / 6 | 0 | 2.19 → 2.19 (24 → 24) | 4.20 → 4.20 | 23.85 → 24.09 ms |
| live076 | 254/4,119 | 23 / 0 | 5 | 0.60 → 0.78 (10 → 13) | 1.08 → 1.32 | 42.14 → 31.69 ms |

Tartarus, Fury and other rooms had zero changed actions. None of the 272 live076 Asphodel mini-boss decisions changed. The live076 reversal regression is smaller than round 1's 0.96/min and remains above main. The fitted model predicts a contact within 0.15 s on the recorded path for 3 of round 1's 42 lost presses and within 0.48 s for 6. Round 2 lost 28 presses, 3 within 0.15 s and 5 within 0.48 s. The check measures upcoming geometric exposure to either enemy type, so it does not prove that every suppressed press would have led to damage.

`extract_round2.py`, `recover_actions.py`, `validate_round2.py --fit`, `trace_round2.py`, `counterfactual_round2.py --first-only` and the full `compare_replay.py` runs wrote their outputs to the main checkout's `runtime/analysis/110/`. Per-hit rows are in `live075-round2-first-funnel.jsonl` and `live076-round2-first-funnel.jsonl`. No game process, install or save was touched.

`HADES_TEST_RUNTIME=<main checkout runtime> python -m pytest -q -rs tests` in the `hades` environment passed 1,710 tests, with 16 skipped in 40.83 s. Remaining skips require worktree-specific live032, agent3 or session 055 fixtures and geometry. `python -m pyflakes scripts agent` and `git diff --check` were clean.

### Round 3

**Park the branch.** The frozen live076 projection met the wave-hit target, with 30 of 41 avoided and zero added, but projected lava entries rose from one to ten. No policy tuning followed that result.

#### Why round 2 reacted late

I checked the 12 previously unflagged live076 hit rows against the saved decision snapshots, using the fitted model only to associate each hit with a release. Four had a launched wave in memory but the short footprint never flagged before the hit. Two had a stock flag only at the end of the decision sequence or failed the earlier funnel's release association. Four had no sampled charge and two lost the charge-to-fire handoff across a blank sample. All six had an early visible `firedAgo` sample by about 0.35 s after launch. Two records share a bridge frame and have distinct damage timestamps. The old flagged-wave median lead was 0.293 s. Matched release samples gave a median hit age of 1.13 s in both extracts. The 1.07 s earlier figure used attacker `firedAgo` at the damage observation, with a different sample and release-association rule.

The candidate uses the remaining corridor from visible release until the tail passes. Near-term fire observations can recover a missed charge-to-fire handoff from the most recent visible position or a bounded recoil correction when no pre-fire position is available. I kept the trigger at release. In live075 the last sampled charge and launch angles differed by a median 0.65° and p90 6.5° on matched hits, so earlier movement could commit to the wrong side of the final axis. A chosen path must clear the full lane on the same heading, including a terrain-checked pulse margin and up to 0.35 s of bank cadence when a short pulse applies. The policy keeps the normal action when neither side can be certified. It checks the ordinary approach for re-entry after it reaches safety and keeps stationary attack and cast inputs available. Existing higher-priority combat reflexes still run first. The proposed Bone-Raker follow-up and its tests were removed.

#### Frozen evaluation

The policy was tuned on live075 and frozen before this live076 evaluation. Sustained projection is primary. It replaces every changed movement or dash pulse with its projected displacement from the shifted hero position. The first-deviation projection replaces only the first changed pulse. Both use the validated recorded-path fit from round 2 and keep enemies and action decision observations recorded. A certified action on the recorded snapshot can still produce lava entry when replayed from a displaced position. A live policy would see that displacement and recheck terrain, so the projection measures a safety failure under the stated model without establishing a live damage count.

| Extract and projection | Wave hits avoided / added | Lava entries main → candidate | Pit entries main → candidate |
| --- | ---: | ---: | ---: |
| live075, sustained | 29 / 2 of 48 recorded hits | 1 → 4 | 0 → 0 |
| live075, first deviation | 14 / 2 of 48 recorded hits | 1 → 1 | 0 → 0 |
| live076, sustained | 30 / 0 of 41 recorded hits | 1 → 10 | 0 → 0 |
| live076, first deviation | 20 / 2 of 41 recorded hits | 1 → 4 | 0 → 0 |

On live076, 35 recorded wave-hit windows had a movement or dash difference. The candidate flagged 39 of 41 at a median lead of 0.893 s. It flagged all 12 previously unflagged rows, walked in 11 and projected eight avoids among them. Its two still-unflagged hits had sparse samples. The first matching fire ages in the replay trace were about 0.85 s and 0.76 s, older than the release inference window. By then the visible position can be post-recoil and the heading may no longer be the launch heading. The full wave funnel records 30 walks, four dashes and seven windows with no new escape input. There were zero changed actions in the seven recorded Bone-Raker hit windows.

Full replay against main (filled in by the lead from Codex's `replay-round3-summary.log`; Codex reached its usage limit first):

| Extract | Asphodel decisions changed | Sword lost / gained | Cast lost | 180-degree reversals/min | Decision CPU p99 |
| --- | ---: | ---: | ---: | ---: | ---: |
| live075 | 41 / 3,650 | 3 / 2 | 1 | 2.19 to 2.19 | 24.24 to 23.99 ms |
| live076 | 216 / 4,119 | 6 / 3 | 7 | 0.60 to 0.60 | 43.37 to 39.45 ms |

Tartarus, Fury and other rooms: 0 changed.

#### Verification and disposition

Suite with `HADES_TEST_RUNTIME` set: 1,706 passed, 16 skipped. Pyflakes and `git diff --check` clean.

Every bar on live076 is met except lava entries (1 to 10, bar 1). The branch is parked and unreviewed. Open question, not settled: the projection replays actions chosen at the recorded position from a displaced one, while the live policy rechecks lava at its real position every decision. Measuring that needs a closed loop in which the policy decides again from the displaced position.

### Round 4 (lead): closed loop

`runtime/analysis/110/closed_loop_lead.py` (git-ignored) lets each policy decide again from its own simulated position. Enemies, shots and lava stay recorded; the hero moves by per-frame medians measured on live075. The branch was first merged with main (108 included), so both arms share that code. The pass bar was written into the script before any live076 run.

The round 3 lava rise was largely a projection fault: it moved the hero up to 18 units on every frame of a bank pulse decision. The recorded median is 18 units per whole decision, which lasts about seven frames.

| live076 (holdout), 41 recorded wave hits | main | candidate | Bar |
| --- | ---: | ---: | --- |
| Loop from the first differing decision: hits | 39 | 15 (24 avoided) | half avoided: met |
| Loop from the window start: hits | 37 | 10 (27 avoided) | half avoided: met |
| Lava entries, both loops, with a 1 s tail | 0 | 0 | no more than main: met |
| Contacts on 13 previously clear releases, first / second loop | 0 / 4 | 2 / 6 | no more than main: **missed by 2** |

live075 (movement model fitted there, dodge tuned there): hits 45 to 26 and 43 to 18; lava 0 in both; clear-release contacts 6 to 3 and 14 to 9 of 26. Six live076 hit windows (14 in live075) had no differing decision and count as hits for both arms in the first loop.

Stress run (walks 20% longer, input one frame later), live076 lava entries including the tail: first loop main 0, candidate 2; second loop main 1, candidate 2. Hits: first loop main 39, candidate 19 (so 20 avoided, just under half); second loop main 35, candidate 11.

Both added contacts follow an earlier sidestep that brought the hero nearer the recorded axis of the next wave. The recorded enemy does not re-aim at the moved hero, so these may not be real hits; that is an inference. The same limit could flatter avoided hits, but 21 of the 24 had their first differing decision at or after the release. The detector was checked on recorded positions: 8 entries against 7 in the game's own lava flag (live075 15 against 10). It misses some flagged frames (114 of 156 in live076), so zero entries is not proof of zero lava contact. No knockback or dash invulnerability is modelled.

Merged branch: 1,716 passed, 16 skipped; pyflakes clean. Still unreviewed.

### Round 5 (lead): review fixes

Reviews of 7bd57e5: Grok and Antigravity both REQUEST CHANGES. Both found that a committed heading was never replaced once lava, a stall or a second lane closed it. Fixed here:

- Commitment: the kept heading is tried first, then all others; it is cleared when nothing is safe.
- Release seen late (Antigravity P1): a shot fired since the caster's last sample counts, even after a bank rest of more than 0.4 s.
- Bank timing (both): the sidestep is a held walk, so it uses the shortest recent decision step and a 105-unit guard. The 239-unit guard is gone.
- Overrides (Antigravity P2): walks substituted by the lava guard or stall recovery must not enter a lane or go deeper into one. The sidestep also uses the lava guard's own margin.
- Recoil axis order (Antigravity P3).
- Found by the lead while tracing vid 210: a certified heading equal to a planned bank pulse stayed an 18-unit pulse. It is now held.

Six new tests; each fails without its fix.

Correction to round 4: the added vid 210 contact was a policy fault. The vid 168 one was a scoring fault: the fit uses the caster's last drawn angle (178.2 degrees) while the shot left at 185.5. Both angles reproduce all 41 recorded hits, so both are reported. Antigravity also found that a late contact could fall outside the scoring window; the same wave now counts for 1 s longer, in both arms.

| live076 | Wave hits main / candidate, of 41 | Contacts on clear releases | Lava entries |
| --- | ---: | ---: | ---: |
| First differing decision, drawn axis | 39 / 9 | 1 / 1 of 13 | 0 / 0 |
| Window start, drawn axis | 37 / 6 | 4 / 4 of 13 | 0 / 0 |
| First differing decision, launch axis | 39 / 8 | 1 / 0 of 9 | 0 / 0 |
| Window start, launch axis | 37 / 4 | 3 / 1 of 9 | 0 / 0 |

All three pre-set bars are met. live076 is no longer a clean holdout, because two fixes came from tracing its windows. live075 hits (drawn axis): 46 to 17 and 43 to 15 of 48, clear-release contacts 7 to 5 and 14 to 8, lava 0.

Negative result: under stress (walks 20% longer, input one frame later) live076 lava entries are 0 to 4 and 1 to 3. The wider guard removed here had given 0 to 2 and 1 to 2.

Full replay against main: Asphodel changes 68 of 3,650 (live075) and 268 of 4,119 (live076); Tartarus, Fury and other rooms 0. Attacks lost / gained: live075 3 / 0, live076 8 / 5; casts lost 1 and 8. 180-degree reversals unchanged (2.19 and 0.60 per minute). Decision CPU p99, one run each: 17.5 to 16.9 ms and 42.4 to 42.9 ms. Suite: 1,722 passed, 16 skipped; pyflakes and `git diff --check` clean.

### Round 6 (lead): second review fixes

Re-reviews of 9550cef: both REQUEST CHANGES, earlier findings confirmed fixed. Changes:

- Outside the lanes, a move that would enter any live lane is held, not only the committed one (Grok P2).
- Near a lane, substituted walks are checked even when no dodge was needed (Antigravity P2). Inside a lane a substitute must gain at least 20 units sideways, so it cannot run along the wave (Antigravity P3).
- Held decision time is the median of held steps only; bank pulse rests are not counted (both).
- A dodge always takes over the decision, also when its heading equals the plan.
- Lava guard: 150 units, as Grok suggested. Compared with 105 in the closed loop, both lava entries under stress and clear-release contacts on live076 are equal or lower; hits are equal except one more (4 against 3) in one run.

| live076, guard 150 | Wave hits main / candidate, of 41 | Contacts on clear releases | Lava | Lava under stress |
| --- | ---: | ---: | ---: | ---: |
| First differing decision, drawn axis | 39 / 9 | 1 / 0 of 13 | 0 / 0 | 0 / 2 |
| Window start, drawn axis | 37 / 6 | 4 / 3 of 13 | 0 / 0 | 1 / 2 |
| First differing decision, launch axis | 39 / 8 | 1 / 0 of 9 | 0 / 0 | 0 / 2 |
| Window start, launch axis | 37 / 4 | 3 / 0 of 9 | 0 / 0 | 1 / 2 |

live075, drawn axis: hits 46 to 18 and 43 to 18 of 48; clear contacts 7 to 4 and 14 to 5 of 26; lava 0. The guard was chosen on these same recordings, so a live session is the real test.

Replay against main: Asphodel changes 76 and 247 decisions, other rooms 0; attacks lost / gained 3 / 0 and 8 / 5, casts lost 1 and 8; 180-degree reversals unchanged; p99 17.5 to 16.9 ms and 42.4 to 42.5 ms. Suite: 1,725 passed, 16 skipped; pyflakes and `git diff --check` clean.

### Round 7 (lead): approval and follow-ups

Grok and Antigravity both APPROVE f88eab0 with no blockers. Antigravity's two P3 follow-ups are fixed after that approval: a missing hero position during a wave no longer raises, and a dash substituted by the lava guard must not land in a wave lane. One test each, both failing without the fix. These two small edits were not reviewed again. The closed loop (drawn axis, both recordings, normal and stress) gives the same counts as round 6. The Bone-Raker follow-up swing was dropped in round 3 and is not covered.

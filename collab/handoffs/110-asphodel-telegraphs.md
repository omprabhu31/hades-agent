# 110: Dodge the Wave-Maker's wave and the Bone-Raker's follow-up swing
Status: OPEN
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

# 110: Dodge the Wave-Maker's wave and the Bone-Raker's follow-up swing
Status: BLOCKED (parked 2026-12-16 on fix/110-asphodel-telegraphs: round 3 missed the lava-entry bar)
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
(owner fills in)

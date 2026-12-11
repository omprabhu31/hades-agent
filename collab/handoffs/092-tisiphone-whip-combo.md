# 092: Tisiphone whip combo damage, analysis first
Status: OPEN
Owner: Grok (analysis)

## Goal
Explain, from the recorded Tisiphone fights, how the whip combo (`HarpyWhipCombo1`, `HarpyWhipCombo2`, `HarpyWhipCombo3`) hits the hero, and propose (do not implement) the smallest heuristic change, using only visible cues, that would avoid most of that damage. After lightning, the whip combo was the largest damage source in Tisiphone fights in session 071 (about 375 raw by the lead's deduplicated ledger count).

## Context
- Rules: AGENTS.md, especially rule 5 (visible information only: the policy may use drawn poses and positions, never hidden AI timers or unrevealed targets). Hidden values may be used in this analysis to explain hits, but a proposal may only rely on what is drawn.
- Recorded fights: session 071 run dir `runs/20261207T041858Z-heuristic-live071/` (three Tisiphone fights, episodes 57, 83 and 143; episode 143 was the first win). Session 070 Tisiphone fights in the older run dirs (search `episodes.jsonl` for `A_Boss03`). Per-decision inputs in `inputs.jsonl`; the raw bridge log and its `info.shots` and damage ledger in `runtime/logs/live071b.jsonl` (and `live070b`/`live070c`/`live070d`). Deduplicate ledger rows by (t, weapon, amount, hpAfter); the ledger repeats rows.
- Knowledge: `docs/knowledge/enemies_bosses.md` (Furies, Tisiphone section: lasso, lunge side beams, ring, the 085 behaviour), handoff 084 (Tisiphone analysis, its whip chain notes), 085 and 086 (what the heuristic does now). Game scripts (read only) in the Steam install `Contents/Resources/Content/Scripts/` (`EnemyData.lua`, `WeaponData.lua`, `EnemyAI.lua`) and `Game/Animations` (`CharacterAnim_EnemiesBosses_Furies.sjson`) for drawn poses and charge times.
- Current behaviour (085): `Fury3BeamCharge` keeps 520 units from her and holds fire; `TisiphoneWhipLassoCharge` is a sidestep cue. Check which whip combo poses are exported in `obs` and whether the heuristic reacts to any of them.
- Clips of the fights are in the run dir (15 fps) if a pose needs checking by eye.

## Scope
- Write only `collab/handoffs/092-tisiphone-whip-combo.md` (the Report section) and, if useful, a short knowledge note added to `docs/knowledge/enemies_bosses.md` (Tisiphone section). Scratch scripts go outside the repo.
- Do not edit code, tests, the mod, `collab/STATUS.md`, `collab/LOG.md` or other handoffs. Do not launch the game, touch saves or install the mod. No absolute home paths or personal details in committed text; British English, no em-dashes. Quote game scripts only as short cited excerpts.
- Commit only on branch `research/092-tisiphone-whip` (create it from `main`).

## Acceptance criteria
- A table of every whip combo hit in sessions 070 and 071 Tisiphone fights: time, weapon, damage, hero distance and bearing to Tisiphone, the drawn pose (name and age) in the preceding second, and what the policy did (move, button) in the 0.5 s before the hit.
- Combo mechanics from the scripts: each stage's charge pose, charge time, reach or radius, whether she tracks the hero through the charge, and the chaining between stages, with file:line citations.
- Which of those cues are drawn on screen and present in `obs` today, and which are not exported.
- A ranked proposal (smallest first) with, for each, the estimated hits it would have avoided in the recorded fights, and whether it needs a mod export.

## Report
(owner fills in: findings, tables, proposals, commands run, open questions)

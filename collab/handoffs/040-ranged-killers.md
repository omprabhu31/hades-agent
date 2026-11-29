# 040: Combat: survive the elite Witch volleys, the Doomstone and the Inferno-Bomber mini-bosses
Status: OPEN (starts after 039 is merged; both edit agent/policy/heuristic.py)
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
Cut the damage the heuristic takes from the two attacks that killed it most in live032: the elite Witch's volleys and the Doomstone mini-boss's rays. Keep the gains elsewhere.

## Context
- **Live032 deaths and damage** (`runtime/logs/live032.jsonl`; heroDamage rows de-duplicated; runs `heuristic-baseline-live032b` and `-c`):
  - A_Combat20 at depth 11 and again at depth 10. The room's damage was dominated by the elite Witch's `LightRangedWeaponElite`.
  - A_Combat08B at depth 9: 95 of 110 damage from `LightRangedWeaponElite` (19 hits).
  - A_MiniBoss04 at depth 7: `HeavyRangedWeaponSplitter` 110 (55 hits) and `HeavyRangedSplitterFragment` 27 (27 hits).
  - Earlier ledger (live029+030): elite Witch 480 and Doomstone 289 (`runtime/analysis/damage_by_attacker_029_030.txt`).
- **Elite Witch** (game data: `EnemyData.lua` LightRangedElite, `EnemyWeapons.sjson` LightRangedWeaponElite):
  - It inherits LightRangedWeapon, with Spread 20.
  - `PreAttackDuration` 0.25 s, then `AIFireTicksMin/Max` 3 shots at 0.15 s intervals; `PostAttackDuration` 0.5 s.
  - HealthBuffer 120 (an armour bar).
  - The charge pose `EnemyWretchCasterAttackCharge` is drawn. Today the heuristic answers it only in boss rooms (`_BOSS_ROOM_REACH`); in normal rooms it closes in (`_CLOSE_THREATS`).
- **Doomstone mini-boss** (`HeavyRangedSplitterMiniboss`):
  - Weapon `HeavyRangedWeaponSplitter`: 8 projectiles 45° apart, fired 0.25 s apart, so a ray sweeps around. `FireDuration` 3.75 s; `AIAttackDistance` 50.
  - Fragments (`HeavyRangedSplitterFragment`) break off. Their visible enemy entries (the fragments are enemies in `obs.enemies`) are in the log.
  - 037 deferred drawn-ray avoidance, because ray geometry is not readable from Lua. The attack onset is visible through the mod's fired-ago export.
  - Use the logged hero, Doomstone and fragment positions and the hit times to find where and when he was hit: distance, bearing relative to the stone, and time since fire onset. Derive a movement rule from that and the documented timing, and justify it.
- **Elite Inferno-Bomber mini-boss** (A_MiniBoss01, `BloodlessGrenadierElite`). Over its four live032 visits it took 24-219 HP per visit; once the hero ended on 3 HP and died in the next room.
  - Damage: `BloodlessGrenadierCluster` 300, `BloodlessGrenadierRangedElite` 132, `BloodlessGrenadierDeathDrop` 24.
  - The lob sidestep exists (`Enemy_BloodlessGrenadierAttack_Charge`, reach 1400), but the cluster bombs still land. Find the cluster attack's data and its visible cue in the game scripts, then handle it in the same way.
- **Hard rule 5:** policy input is visible information only. The fire onset, the drawn charge poses, positions and health bars are visible. AI timers are not.
- **The heuristic is the BC teacher.** Obs layout v4 must not change unless that is unavoidable and argued.

## Scope
- **May edit:** agent/policy/heuristic.py, agent/env/navigation.py if needed, tests/, docs/knowledge/enemies_bosses.md.
- **Must not touch:** mod/, scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch, and commit there only.
  - Never commit runtime/, runs/ or backups/.
  - No absolute home paths in committed files.

## Acceptance criteria
- An offline replay of the live032 frames named above (and of live029/030 frames with the same attackers) projects how many logged hits the new decisions would avoid, against today's heuristic. Label it as a projection.
- No regression on the existing combat tests. New tests run several decisions in a row, with position and facing updated each step, and fail on the parent.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `... python -m pyflakes scripts agent` are clean.

## Report
(Codex fills in.)

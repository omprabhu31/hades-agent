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
Implementation on `040-ranged-killers`, based on `43aecd0`. The heuristic crosses an elite Witch's initial firing line through the volley, looks for a gap in Doomstone's inferred spokes, and backs off from a nearby elite Bomber launch. The new responses check visible trap and fuse hazards. CombatApproach, the bridge and observation v4 were left intact. The game session was untouched.

In live032b/c, all 55 logged main Doomstone ray hits had a matching recent launch in the debug ledger. At impact, the median distance from the launch origin was 168 world units, the median bearing was 220° in world coordinates and the median angular distance from the nearest launch-pose spoke was 3.0°. Hits ranged from 0.89 to 3.24 s after the inferred onset. The eight spokes can coexist because each lasts up to 2.5 s and the final one starts 1.75 s after onset. At 168 units the midpoint between spokes is about 64 units from either ray, versus zero on the axis. The movement rule looks for at least 50 units of clearance and stays in the same gap when approaching. A fresh visible `firedAgo` can also come from a fragment spawn, so the rule retains the initial axis for the current stationary volley window. With the fragment itself as the source, the closest visible ally gave a median perpendicular error of 356 units at fragment hit frames. Individual fragment beams remain unresolved.

The cluster's Lua charge uses the ordinary idle graphic. The bridge rejects that pose and does not expose bomb reticle positions. The existing generic close fire cue supports a radial escape around the launch origin. Across live029/030/032, recorded cluster hits were within 407 units of the matching launch position and 1.29 s of launch on the replay clock. The heuristic uses 430 units and 1.3 s. A nearby ordinary lob can also trigger the escape.

### Offline projection against the parent heuristic

Cells show `avoided / newly exposed (scored of logged hits)`. The last column is a subset of live032. Deduplication uses the damage ledger fields. Both policies receive the recorded visible observations during warm-up, then each advances a simulated hero while enemies follow their logged positions. The replay uses 54 units per walk and 300 per dash on an approximately 0.1 s decision grid. It assumes a launch-pose spoke proxy for Doomstone, a contact line through the nearest visible Witch and the recorded hit, a launch-centred cluster circle and a lob ellipse centred on the logged hero position at launch. Source association, facing and projectile geometry are approximate. Walls, hitstun, attack interruptions, kills and changes to enemy targeting are absent from these projections.

| Damage weapon | live029 | live030 | live032 before 13:48:27 UTC | live032b/c |
|---|---:|---:|---:|---:|
| `LightRangedWeaponElite` | 12 / 1 (21 of 22) | 38 / 4 (76 of 78) | 33 / 0 (50 of 51) | 21 / 0 (31 of 32) |
| `HeavyRangedWeaponSplitter` | 42 / 8 (82 of 82) | 42 / 0 (83 of 85) | 113 / 2 (211 of 212) | 27 / 1 (54 of 55) |
| `BloodlessGrenadierCluster` | 1 / 0 (2 of 2) | 12 / 0 (18 of 18) | 30 / 0 (36 of 36) | 10 / 0 (12 of 12) |
| `BloodlessGrenadierRangedElite` | 0 / 0 (1 of 2) | 2 / 1 (11 of 23) | 7 / 0 (26 of 33) | 1 / 0 (2 of 5) |
| `HeavyRangedSplitterFragment` | unscored (47) | unscored (13) | unscored (159) | unscored (27) |
| `BloodlessGrenadierDeathDrop` | no hits | no hits | unscored (3) | unscored (1) |

The exact rendered fragment beams, death-drop centres and live damage response remain open. Doomstone spoke predictions can be wrong if a spawn provides the initial fire cue. A guarded approach can also wait in a gap when no checked walking step can get closer.

### Verification

```sh
git show 43aecd0:agent/policy/heuristic.py > runtime/040-parent.py
repo=$(git worktree list --porcelain | sed -n '1s/^worktree //p')
/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python tests/offline_ranged_replay.py \
  --until 2026-11-29T13:48:27Z runtime/040-parent.py \
  "$repo/runtime/logs/live029.jsonl" "$repo/runtime/logs/live030.jsonl" "$repo/runtime/logs/live032.jsonl"
/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python tests/offline_ranged_replay.py \
  --since 2026-11-29T06:16:22Z --until 2026-11-29T06:54:30Z \
  runtime/040-parent.py "$repo/runtime/logs/live032.jsonl"
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests -rs
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests
git diff --check
```

The three new movement regressions failed with the `43aecd0` heuristic and passed with the implementation. The full suite passed all 627 tests with read-only links to the local live032, A_Combat11 geometry and agent3 fixtures. Both replay commands completed. Pyflakes and the whitespace check passed. Independent review and gameplay validation are pending.

# 084: Why the agent loses to Tisiphone (A_Boss03), analysis first
Status: DONE
Owner: Grok

## Goal
Explain, from the recorded fights, what kills the hero against Tisiphone (`Harpy3`, A_Boss03), and propose (do not yet implement) the smallest changes to the heuristic and, if needed, the read-only mod's visible cues that would most improve the fight. Tisiphone is 0 of 2 in session 070 and has been the weakest Fury since 058.

## Context
- Fights (session 070, speed 1.0):
  - live070b, episode at 14:38:38 UTC: dead after 61.7 game s, 171 damage taken, 2,971 dealt. Run dir `runs/20261206T140111Z-heuristic-live070b`, clip `clips/room_0048.mp4`, observation log `runtime/logs/live070b.jsonl`.
  - live070d, episode at 16:01:26 UTC: dead after 22.9 game s, 95 taken, 1,736 dealt. Run dir `runs/20261206T154755Z-heuristic-live070d`, clip `clips/room_0019.mp4`, observation log `runtime/logs/live070c.jsonl` (live070d shared it).
  - Per-decision inputs: `inputs.jsonl` in each run dir. Earlier Tisiphone fights are in older run dirs under `runs/` (search `episodes.jsonl` for `A_Boss03`).
- Knowledge: `docs/knowledge/enemies_bosses.md` (Furies section), `docs/knowledge/lightning_warnings.md` (`HarpyLightningTisiphone`). History: handoffs 058 (Fury fights), 064/066/069/076 (Alecto cues; the same cue machinery applies). Game scripts (read only): the Steam install `Contents/Resources/Content/Scripts/` (`EnemyData.lua`, `WeaponData.lua`, `EnemyAI.lua`), and `Game/Animations` for drawn poses.
- Damage attribution: the bridge logs hits and damage by weapon name in `info` (see 076's Report on `info.shots` and the hit and damage ledgers).

## Scope
- May edit: `docs/knowledge/`, analysis scripts under `runtime/analysis/084/` (git-ignored) and this handoff's Report. No code changes in this task.
- Must not touch: anything else. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Proposals must use visible information only as policy input (drawn telegraphs, positions, HUD); hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files; quote game scripts only as short cited excerpts.
- British English, no em-dashes.

## Acceptance criteria
- Damage taken per fight broken down by Tisiphone weapon or attack (and other sources), with counts and timings, and the killing hits.
- For each top damage source: is its wind-up drawn (cite the script or animation), is it exported to the agent today (check the observation log), and what did the agent do in the 1 s before each hit (from inputs.jsonl)?
- A ranked list of proposed changes with expected effect, risk, and which files they would touch. Say plainly what cannot be determined from two fights.
- Commit the Report and any docs/knowledge update on branch `research/084-tisiphone` only. Do not push.

## Report

Grok, 2026-12-06. Branch `research/084-tisiphone`. No game launch and no policy or mod code changes. The breakdown is from the bridge logs and the two `inputs.jsonl` files. The scripts that produced it are git-ignored, under `runtime/analysis/084/`. The room clips were not frame-matched. Drawn cues are cited from the installed scripts and animations.

Both fights are sword, one Death Defiance (`LastStandHealTrait`), speed 1.0, attacker `Harpy3` only. No traps and no support sister. Raw `heroDamage` is the script amount. HP actually lost is raw minus overkill on the killing hit. That matches `episodes.jsonl` (171 and 95). Times below are game seconds from the first damaging hit. Pose ages advance at 0.050 s per bridge frame in both fights.

### live070b, episode 40

Entered 96/150. Boss bar 1.00 to 0.43. Raw 174, HP lost 171. Revive restored 75.

| Game s | Weapon | Raw | HP after | What the 1 s of inputs did |
| --- | --- | --- | --- | --- |
| 0.00, 1.35, 1.77 | `HarpySlowBeam360` | 4, 4, 4 | 92, 88, 84 | Walking, no buttons. No pose in that second. Charge had ended at age 0.47 about 1.1 s earlier (first hit only; the next two had no pose in the previous 2 s). |
| 4.04 | `HarpyWhipCombo1` | 10 | 74 | Idle, two attacks. `Fury3BeamCharge` in `obs` from age 0.03 to 0.62. |
| 4.96 | `HarpyWhipCombo2` | 10 | 64 | Idle, one dash, one attack. Charge only at age 0.03 to 0.08. |
| 5.46 | `HarpyWhipCombo3` | 11 | 53 | Still mostly idle. No new pose. |
| 8.30 | `HarpyWhipLasso` | 3 | 50 | Idle, two attacks, through a full `TisiphoneWhipLassoCharge` (age 0.02 to 1.00). |
| 9.76 | `HarpyLungeSurgeBeam` | 4 | 46 | Moved and dashed. `Fury3LungeCharge` until age 0.69, six frames before the hit. Distance 913. |
| 12.60 | `HarpyWhipCombo1` | 10 | 36 | Idle, two attacks. Charge age 0.05 to 0.61. |
| 13.88 | `HarpyWhipCombo3` | 11 | 25 | Walking. Combo2 did not connect. Charge only to age 0.07. |
| 16.84 | `HarpyWhipLasso` | 3 | 22 | Walking and attacking through the full lasso charge. |
| 18.50 | `HarpyLungeSurgeBeam` | 4 | 18 | Moved, one dash. Lunge pose to age 0.68. Distance 1050. |
| 22.39, 22.44 | `HarpySlowBeam360` | 4, 4 | 14, 10 | Idle, attacking. Pose had ended at age 0.50 about 1.4 s earlier. |
| 26.31 | `HarpyWhipLasso` | 3 | 7 | Idle, two attacks, through the full charge. |
| 27.75, 27.79 | `HarpyLungeSurgeBeam` | 4, 4 | 3, then 0 | Moved down and dashed during `Fury3LungeCharge` (to age 0.67). Distance 206. The second orb spends the Death Defiance (1 overkill). |
| 30.53 | `HarpyWhipLasso` | 3 | 72 | After the 75 HP revive. Idle, two attacks, full charge. |
| 32.09 | `HarpyLungeSurgeBeam` | 4 | 68 | Moved, one dash. Lunge pose to age 0.69. Distance 1131. |
| 40.03 | `HarpyWhipLasso` | 3 | 65 | Idle, two attacks, full charge. |
| 41.64 | `HarpyLungeSurgeBeam` | 4 | 61 | Moved. No dash. Lunge pose to age 0.66. Distance 465. |
| 44.55 | `HarpyWhipLasso` | 3 | 58 | Walking, no attack, full charge. |
| 48.92 | `HarpyWhipCombo1` | 10 | 48 | Idle, two attacks. Charge to age 0.61. |
| 49.69 | `HarpyWhipCombo2` | 10 | 38 | Mostly idle, one dash. Charge only to age 0.07. |
| 55.51 | `HarpyWhipLasso` | 3 | 35 | Walking and one attack, full charge. |
| 56.71 | `HarpyLassoLunge` | 13 | 22 | Moved and dashed through `Fury3LungeCharge` to age 0.70, the frame of the hit. Distance 233. |
| 57.18 | `HarpyLungeSurgeBeam` | 4 | 18 | Kept moving. Same lunge. Distance 784. |
| 60.63 to 61.19 | `HarpySlowBeam360` | 4, 4, 4 | 14, 10, 6 | Walking, some casts. Pose had ended at age 0.48 about 1.1 s before the first of these. |
| 61.66, 61.70 | `HarpySlowBeam360` | 4, 4 | 2, then 0 | Moved down-right, then one attack. No pose in the previous 2 s. The last orb is the kill (2 overkill, no pips left). |

Totals: ring 10 hits / 40, combo1 3 / 30, side beams 7 / 28, combo3 2 / 22, lasso 7 / 21, combo2 2 / 20, lunge body 1 / 13.

`HarpyLightningLine` published 5 strikes (`groundWarningDiagnostics`, source `510595:HarpyLightningLine`, `published` 5). None hit.

### live070d, episode 17

Entered on 7/175, so this is not a full-HP Tisiphone fight. Boss bar 1.00 to 0.67. Raw 105, HP lost 95. Revive restored 88.

| Game s | Weapon | Raw | HP after | What the 1 s of inputs did |
| --- | --- | --- | --- | --- |
| 0.00 | `HarpyLightningLine` | 9 | 0 | Walking, no buttons. No pose. A logged decal at age 0.70 s was inside the 300 by 150 ellipse (distance 218). Spends the Death Defiance (2 overkill; the hero had 7 HP). |
| 2.57 | `HarpyWhipCombo1` | 10 | 78 | Idle, two attacks. `Fury3BeamCharge` from age 0.02 through 0.84. |
| 3.49 | `HarpyWhipCombo2` | 10 | 68 | Mostly idle. Charge only at 0.02 to 0.07. |
| 7.04 | `HarpyWhipLasso` | 3 | 65 | Idle, two attacks, full lasso charge. |
| 8.47 | `HarpyLungeSurgeBeam` | 4 | 61 | Moved and dashed. Lunge pose to age 0.67. Distance 683. |
| 11.60 | `HarpyLightningLine` | 9 | 52 | Idle, two attacks. Decal age 0.75 s, ellipse distance 140. |
| 13.71 | `HarpyWhipCombo1` | 10 | 42 | Idle, attacks, one dash. Charge to age 0.62. |
| 14.68 | `HarpyWhipCombo2` | 10 | 32 | Idle, dash and attack. Charge to age 0.07. |
| 18.28 | `HarpyLightningLine` | 9 | 23 | Idle, two attacks. Decal age 0.70 s, ellipse distance 164. |
| 20.40 | `HarpyWhipCombo1` | 10 | 13 | Idle, two attacks. Charge to age 0.60. |
| 21.18 | `HarpyWhipCombo2` | 10 | 3 | Idle, one dash, attacks. Charge to age 0.06. |
| 21.69 | `HarpyWhipCombo3` | 11 | 0 | Idle, two attacks. No pose on the killing frame. Kill (8 overkill, no pips). |

Totals: combo1 3 / 30, combo2 3 / 30, lightning 3 / 27, combo3 1 / 11, side beam 1 / 4, lasso 1 / 3. The line source published 15 strikes and 3 hit.

### Cue and export, by source

Ring, `HarpySlowBeam360` (40 raw, the live070b kill). Wind-up is drawn: `PreAttackAnimation = "Fury3BeamCharge"`, 0.5 s (`Scripts/WeaponData.lua:5761`). The pose is in `obs`. In these logs it disappears by age 0.50, then the orbs connect 1.1 to 2.1 s later with no wind-up left. The orb graphic is `Blank` plus the attached `EnemyProjectileLightGreen` (`EnemyProjectiles.sjson:6972`), so the ring is on screen. Projectile positions are not in `obs`. `info.shots` names them `HarpySlowBeam`. Thirty-six spokes, 10 degrees apart, speed 475 (`EnemyWeapons.sjson:3473`). The heuristic does not treat `Fury3BeamCharge`.

Whip chain, combo1 / 2 / 3 (72 and 71 raw; combo3 is the live070d kill). Combo1 uses the same drawn `Fury3BeamCharge`, but for 0.65 s, and the pose was still in `obs` after 0.55 s on every opener. Combo2's charge is 0.1 s and barely appears. Combo3 has no pre-attack animation, only `Fury3WhipWhirlFire`, then a 450-radius burst whose detonate graphic is `FuryWhipWhirlTisiphone` (`EnemyProjectiles.sjson:6862`). The hitboxes themselves use `Graphic = "null"`. None of this is a heuristic case. The agent attacked in place through every opener.

Side beams, `HarpyLungeSurgeBeam` (28 and 4 raw; they spend the Death Defiance in live070b). No pose of their own. They are two `HarpyBeamTisiphone` projectiles fired with the lunge (`EnemyWeapons.sjson:3483`), graphic `FuryBeamEmitterTisiphone`, 4 damage, speed 800. The lunge pose `Fury3LungeCharge` is drawn (`CharacterAnim_EnemiesBosses_Furies.sjson:670`) and is in `obs`, and it is already a generic dodge out to 1200 (`agent/policy/heuristic.py`, `_LUNGE_REACH`). The agent did move and often dashed, and the beams still hit, including past 900 units. Shot positions are logging-only.

Lightning line (0 and 27 raw; the live070d first life). No drawn pre-attack pose. `FireAnimation = "Fury3Lightning"` is not a wind-up field, and it never appeared in `obs`. The decal `FuryHellfirePreviewDecalDarkTisiphone` is drawn, fuse 0.75 s, 9 damage, radius 300 by 150 (`EnemyProjectiles.sjson:7081`, inheriting `HarpyLightning`). The bridge logs it as `info.groundWarnings` kind `HarpyLightningTisiphone`. That block is not in `obs`, and the heuristic only looks for `HarpyLightningAlecto`. Each hit had a row at fuse age sitting on the hero. Five published strikes in live070b hit nothing, so a circle in the log is not itself a hit.

Lasso (21 and 3 raw). `TisiphoneWhipLassoCharge` is drawn for 1.0 s (`WeaponData.lua:4796`, animation at `CharacterAnim_EnemiesBosses_Furies.sjson:2605`) and was in `obs` for the whole second before every hit. The strike graphic is `null`; `EnemyHeavySlashLasso` plays as the fire effect. It is not in the dodge tables, and the agent stood and attacked. The 0.75 s root (`ZagreusStun`, `DionysusStunnedFx`) is drawn and is not an observation field. After each live070b lasso the hero moved 8 to 36 units in the next 0.75 s, including when a dash was pressed during the root.

Lunge body, `HarpyLassoLunge` (13 and 0). Drawn charge `Fury3LungeCharge`, 0.7 s, then graphic `TisiphoneLunge`, 13 damage, range 1200. Exported, and the generic dodge ran. The one hit landed on the last frame of the pose, at distance 233, after a dash.

### Proposals

Ranked by what these two deaths, plus the weapon totals from the other heuristic logs, support. All of 1 to 4 use cues already in `obs`, or a pattern timed from those cues the way Meg's fan is timed. None of them read `info`.

1. Leave `Fury3BeamCharge` instead of attacking. `agent/policy/heuristic.py` only. Expected effect: the whip chains (72 and 71 raw). Combo3 killed live070d about 1.3 s after an opener that had been on screen for 0.6 s, so getting off her during that charge is what clears the 450 radius. It also starts the hero moving before a ring. Risk: the same pose starts the ring, and a dash that returns to her centre walks into orbs a second later. A charge still showing after 0.55 s was the whip in every sample here; one that ended by 0.50 s was the ring. That split is from these logs, not a guarantee. Smallest change that touches both kills' setups.

2. After a ring-length charge, keep the 36-spoke ring as a hazard until the ticks have passed. `agent/policy/heuristic.py` only, same idea as Meg's reconstructed fan: boss position and facing when the pose ends, 10 degree spacing, speed 475, three ticks 0.9 s apart. Expected effect: the 40 raw and the live070b kill, which arrived with no pose left. Across the 058, 059 and 069 heuristic fights the ring is the usual largest source. Risk: later ticks may re-centre if she moves, and the orientation was not checked on the clip. Do not feed `info.shots` to the policy.

3. Sidestep `TisiphoneWhipLassoCharge` out to about 1100 during the 1.0 s it tracks the hero. `agent/policy/heuristic.py` only. The pose is already exported and was ignored on all eight hits. Expected effect: the 24 raw, and the root that preceded the side-beam Death Defiance in live070b. Lowest risk of the four, and not enough on its own. The ring and the lightning do not go through this pose.

4. Extend the existing `Fury3LungeCharge` dodge so the perpendicular side beams are part of the escape, for about 0.4 s after the pose ends. `agent/policy/heuristic.py` only. The current 1200-reach dodge already runs and still took every side-beam hit, including the first-life kill. Expected effect: 32 raw and the one 13-damage body hit. Risk: retuning a reflex that does fire. Beam positions stay out of `obs`; time them from the pose, as with Meg.

5. Only after the live check in `docs/knowledge/lightning_warnings.md`: put `HarpyLightningTisiphone` centres where the policy can read them, and dodge along the short axis the way Alecto lightning is meant to. `mod/AgentBridge.lua`, `agent/env/observations.py`, `agent/policy/heuristic.py`. Expected effect: the 27 raw and live070d's first life. The rows already exist in `info` (5 published and missed in live070b, 15 published and 3 hits in live070d). Risk: the drawn radius is still unverified, and live070b overlapped the damage ellipse without taking a hit, so a padded circle will dodge air. Do not point the heuristic at `info`.

### What two fights cannot settle

The opening roll is one or the other: live070b was the ring, live070d the line. Two fights do not give the rate. Neither fight reached the 0.33 cardinal stage (bars ended at 0.43 and 0.67), and no support sister spawned. Both were the sword with one Death Defiance and unmitigated script damage, so other weapons and boons are untouched. live070d started on 7 HP, so most of that run was lost before the room. The ring's on-screen spacing and the decal's drawn edge were not measured on the clips. The older heuristic fights confirm the same weapon names dominate, and nothing finer.

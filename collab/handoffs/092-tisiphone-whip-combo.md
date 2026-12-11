# 092: Tisiphone whip combo damage, analysis first
Status: DONE (analysis merged 2026-12-11; implementation in 093)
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

Grok, 2026-12-11. Branch `research/092-tisiphone-whip`. No game launch, and no policy or mod code. Times are bridge frames from the first `A_Boss03` observation of that visit, at 0.05 s a frame. Hits are deduplicated by (t, weapon, amount, hpAfter). Distance is her position to the hero on the hit frame. "Off facing" is degrees from the line she faces to the hero (0 means he stands on that line). "Beam" in the pose column is `Fury3BeamCharge`; no other pose appeared in the second before a whip hit. The policy column is the logged actions in the previous 0.5 s (movement counts, then button counts). Two killing frames had already dropped the hero or the boss, so distance is blank there.

Session 071's three fights (episodes 57, 83 and 143) took 376 raw whip damage on 41 hits. That matches the lead's deduplicated figure of about 375. Session 070's two fights (live070b episode 40, live070d episode 17) took 143 raw on 14 hits. Thirteen of episode 143's sixteen whip hits are 7 or 8 instead of the script's 10 and 11; the last chain in that fight is the full 10, 10 and 11. The reduction is not identified here.

### How the combo hits

She does not swing in place. Combo1 and combo2 are one attached trapezoid, graphic null, 460 units forward and 210 to either side at the far end, fuse 0.1 s (`EnemyProjectiles.sjson` `HarpyWhipCombo1`, inheriting `HarpyWhipRage`; combo2 inherits combo1). Damage is 10, and the hit applies `MeleeAttackVictimGrip` for 0.3 s at a 0.05 speed modifier. Combo3 inherits `HarpyWhipWhirl`: damage 11, radius 450, detonate graphic `FuryWhipWhirlTisiphone`.

The chain, from `Scripts/WeaponData.lua`:

| Stage | Charge pose | Charge | Aim | Then |
| --- | --- | --- | --- | --- |
| Combo1 (`:4638`) | `Fury3BeamCharge` | 0.65 s | Once, at the start. No `AITrackTargetDuringCharge`. `AIAttackDistance` 200. | Fire 0.1 s, post 0.3 s, chains to combo2. |
| Combo2 (`:4691`) | `Fury3BeamCharge` | 0.1 s | `AttackOnce` angles toward the hero because `SkipAngleTowardTarget` is false (`Scripts/EnemyAI.lua:1390`). `InstantAngleTowardsTarget` is set, but that flag is only read for attack slots (`EnemyAI.lua:2524`); the same flag is marked as doing nothing at `WeaponData.lua:3377`. `SkipMovement`. | Fire 0.1 s, post 0.1 s, chains to combo3. |
| Combo3 (`:4741`) | none | 0.3 s with no pose | `SkipAngleTowardTarget`, so the facing stays where combo2 left it. `SkipMovement`. | `Fury3WhipWhirlFire`, then 1.5 s recovery. |

`AttackOnce` stops her at the start of the charge (`EnemyAI.lua:1375` and again at `:1515`) and turns her only when `AITrackTargetDuringCharge` is set (`:1469`). It is not set on this chain.

In these five fights that is what she did. On every long charge (age still past 0.55 s) her displacement during the charge was 0, and her facing did not move, except one 0.84 s charge in live070d whose facing spanned 12 degrees. In the 0.4 s after the charge she travelled 410 to 610 units along that facing (a few lunges stopped near 210 to 360, consistent with a wall). The box is attached, so it travels with her. A hero who backed straight out to 500 units, and stayed on the line, is run over by the wide end of the box. That is the session 071 pattern: the 520 disc gets him out radially, and combo1 still connects at 215 to 515 units with him a few degrees off her facing. Session 070, before that disc existed, stood in the box (26 to 167 units) and attacked.

Combo2 is the same lunge after she has turned toward wherever the hero is. In the trace of episode 57 at 19.4 s she keeps one facing through the whole combo1 lunge, then turns over about 0.15 s, shows a 0.1 s charge, and lunges again. Combo3 does not turn. The burst landed 0.55 s after the short charge in every recorded combo3 hit. Several combo2 hits have no combo1 hit in front of them: the first lunge missed, she aimed again, and the second connected. Combo2 is the larger half of the session 071 whip damage (179 of 376).

The grip matters for the follow-ups. Two combo2 hits (episode 57 at 20.05 s, episode 83 at 17.35 s) have the hero's speed at about 0 over the next 0.3 s, after a combo1 hit. The other combo2 windows still show him moving.

### Cues in obs

Drawn, and in `obs` today:

- `Fury3BeamCharge` for the whole combo1 charge (ages up to 0.60-0.84 s, ending 0.05 to 0.10 s before the combo1 hit) and again for combo2 (one or two frames, age about 0.05 to 0.09, ending 0.05 to 0.10 s before the combo2 hit). Every one of the 55 hits had this pose in the previous second.
- Her position and facing. The lunge is visible as her position: about 100 units a frame along the facing she held through the charge. `firedAgo` flips to about 0.02 s as the lunge starts.

Drawn, and not exported:

- `Fury3WhipWhirlFire`, the fire pose on all three stages (`CharacterAnim_EnemiesBosses_Furies.sjson:2596`). The mod's wind-up list takes `PreAttackAnimation` only, and puts `FireAnimation` aside (`mod/AgentBridge.lua` around the wind-up name scan). The only wind-up names on her in these fights are `Fury3BeamCharge`, `Fury3LungeCharge` and `TisiphoneWhipLassoCharge`.
- `FuryWhipWhirlTisiphone`, combo3's detonate graphic.
- The hitbox itself (`Graphic = "null"`).

The heuristic already reacts to `Fury3BeamCharge`: a 520 disc while it is drawn, held 1.6 s after a long charge and 0.8 s after the short one, and it holds fire. It does not use her facing. The disc is why session 071's hero is at 300 to 530 units during the charge instead of standing in melee, and why the hits are still on her line.

### Every whip hit

| Fight | Game s | Weapon | Dmg | Dist | Off facing | Pose in the previous 1 s | Policy in the previous 0.5 s |
| --- | ---: | --- | ---: | ---: | ---: | --- | --- |
| 070b ep40 | 11.85 | Combo1 | 10 | 26 | 3 | Beam 0.03-0.62s | idle x4, up x1; none x4, attack x1 |
| 070b ep40 | 12.75 | Combo2 | 10 | 66 | 0 | Beam 0.57-0.62s; Beam 0.03-0.08s | up_left x2, idle x1, down x1, down_right x1; none x5 |
| 070b ep40 | 13.25 | Combo3 | 11 | 46 | -91 | Beam 0.03-0.08s | down x2, up_left x1, up x1, idle x1; none x3, dash x1, attack x1 |
| 070b ep40 | 20.10 | Combo1 | 10 | 120 | -9 | Beam 0.05-0.61s | idle x6; none x5, attack x1 |
| 070b ep40 | 21.35 | Combo3 | 11 | 224 | -175 | Beam 0.02-0.07s | down_right x4, idle x1; none x5 |
| 070b ep40 | 54.75 | Combo1 | 10 | 56 | -18 | Beam 0.03-0.61s | idle x5; none x4, attack x1 |
| 070b ep40 | 55.45 | Combo2 | 10 | 73 | 90 | Beam 0.4-0.61s; Beam 0.02-0.07s | idle x3, down x1, left x1; none x4, attack x1 |
| 070d ep17 | 10.10 | Combo1 | 10 | 167 | -38 | Beam 0.02-0.84s | idle x5, up_right x1; none x5, attack x1 |
| 070d ep17 | 10.95 | Combo2 | 10 | 88 | 23 | Beam 0.74-0.84s; Beam 0.02-0.07s | idle x4, down_right x1; none x4, attack x1 |
| 070d ep17 | 20.70 | Combo1 | 10 | 70 | -1 | Beam 0.04-0.62s | idle x5, down_right x1; none x4, attack x1, dash x1 |
| 070d ep17 | 21.60 | Combo2 | 10 | 81 | -44 | Beam 0.57-0.62s; Beam 0.02-0.07s | idle x3, up_left x2, left x1; none x4, attack x1, dash x1 |
| 070d ep17 | 27.00 | Combo1 | 10 | 156 | -5 | Beam 0.03-0.6s | idle x5, up_left x1; none x5, attack x1 |
| 070d ep17 | 27.75 | Combo2 | 10 | 94 | 55 | Beam 0.4-0.6s; Beam 0.01-0.06s | idle x4, down x1; none x4, attack x1 |
| 070d ep17 | 28.25 | Combo3 | 11 | - | - | Beam 0.01-0.06s | up_left x3, idle x2; none x4, attack x1 |
| 071 ep57 | 10.65 | Combo1 | 10 | 310 | -8 | Beam 0.03-0.65s | left x3, idle x2, down_left x1; none x6 |
| 071 ep57 | 19.45 | Combo1 | 10 | 401 | 17 | Beam 0.05-0.63s | down_left x4, left x1, up_left x1; none x6 |
| 071 ep57 | 20.05 | Combo2 | 10 | 408 | -2 | Beam 0.32-0.63s; Beam 0.01-0.06s | up_left x5, left x1; none x5, dash x1 |
| 071 ep57 | 45.55 | Combo1 | 10 | 406 | 24 | Beam 0.02-0.63s | up x5; none x5 |
| 071 ep57 | 63.35 | Combo1 | 10 | 215 | 13 | Beam 0.05-0.6s | idle x4, down_right x1; none x5 |
| 071 ep57 | 81.55 | Combo2 | 10 | 434 | 0 | Beam 0.4-0.61s; Beam 0.05-0.05s | idle x5, up_right x1; none x6 |
| 071 ep57 | 82.00 | Combo3 | 11 | 336 | 12 | Beam 0.05-0.05s | right x3, up_right x1, up x1; none x4, dash x1 |
| 071 ep57 | 89.25 | Combo1 | 10 | 515 | -18 | Beam 0.02-0.62s | left x2, down_left x2, down x2; none x6 |
| 071 ep57 | 89.95 | Combo2 | 10 | 435 | 10 | Beam 0.35-0.62s; Beam 0.06-0.06s | down_left x2, down x2, left x1, idle x1; none x5, dash x1 |
| 071 ep57 | 108.00 | Combo2 | 10 | 432 | -6 | Beam 0.45-0.61s; Beam 0.03-0.08s | idle x4, right x1; none x5 |
| 071 ep57 | 120.00 | Combo1 | 10 | 490 | -2 | Beam 0.05-0.62s | left x4, up_left x1; none x5 |
| 071 ep57 | 120.50 | Combo2 | 10 | - | - | Beam 0.15-0.62s; Beam 0.02-0.07s | left x5; none x4, dash x1 |
| 071 ep83 | 8.20 | Combo1 | 10 | 332 | -5 | Beam 0.02-0.64s | down_left x3, idle x2; none x5 |
| 071 ep83 | 8.80 | Combo2 | 10 | 296 | 8 | Beam 0.27-0.64s; Beam 0.03-0.08s | down_left x4, down x1; none x4, dash x1 |
| 071 ep83 | 16.75 | Combo1 | 10 | 477 | 16 | Beam 0.05-0.62s | up x4, left x1, up_left x1; none x6 |
| 071 ep83 | 17.35 | Combo2 | 10 | 424 | 7 | Beam 0.31-0.62s; Beam 0.03-0.08s | up_right x4, up x2; none x5, dash x1 |
| 071 ep83 | 25.60 | Combo1 | 10 | 499 | 27 | Beam 0.05-0.64s | idle x2, right x1, down_right x1, down x1; none x5 |
| 071 ep83 | 26.30 | Combo2 | 10 | 401 | 25 | Beam 0.37-0.64s; Beam 0.03-0.08s | down_left x4, down x1; none x5 |
| 071 ep83 | 43.80 | Combo1 | 10 | 431 | -4 | Beam 0.04-0.61s | idle x3, left x1, up_left x1; none x5 |
| 071 ep83 | 83.40 | Combo2 | 10 | 483 | 23 | Beam 0.53-0.64s; Beam 0.03-0.09s | idle x4, up_right x2; none x6 |
| 071 ep83 | 92.10 | Combo1 | 10 | 397 | -7 | Beam 0.05-0.62s | right x4, up x2; none x6 |
| 071 ep83 | 93.10 | Combo2 | 10 | 452 | -6 | Beam 0.05-0.05s | down_left x3, idle x2, up_left x1; none x5, dash x1 |
| 071 ep83 | 102.65 | Combo1 | 10 | 486 | 6 | Beam 0.01-0.65s | down_left x2, idle x2, up_left x1; none x5 |
| 071 ep83 | 103.20 | Combo2 | 10 | 244 | 1 | Beam 0.23-0.65s; Beam 0.03-0.08s | left x4, down_left x2; none x6 |
| 071 ep83 | 111.60 | Combo2 | 10 | 412 | 0 | Beam 0.43-0.63s; Beam 0.03-0.09s | idle x4, down_right x2; none x6 |
| 071 ep143 | 8.45 | Combo1 | 7 | 237 | -27 | Beam 0.05-0.63s | down_left x2, idle x2, down x1; none x5 |
| 071 ep143 | 9.40 | Combo2 | 7 | 480 | 0 | Beam 0.63-0.63s; Beam 0.05-0.05s | idle x5, right x1; none x5, dash x1 |
| 071 ep143 | 9.85 | Combo3 | 8 | 409 | -30 | Beam 0.05-0.05s | right x4, down_right x1; none x4, dash x1 |
| 071 ep143 | 32.85 | Combo1 | 7 | 493 | -25 | Beam 0.01-0.64s | down x3, idle x2; none x5 |
| 071 ep143 | 33.55 | Combo2 | 7 | 234 | 0 | Beam 0.39-0.64s; Beam 0.04-0.09s | idle x5; none x5 |
| 071 ep143 | 34.05 | Combo3 | 8 | 392 | -35 | Beam 0.04-0.09s | right x4, down_right x1; none x4, dash x1 |
| 071 ep143 | 50.75 | Combo2 | 7 | 449 | 8 | Beam 0.45-0.61s; Beam 0.05-0.05s | right x2, idle x2, up_left x1; none x5 |
| 071 ep143 | 62.90 | Combo2 | 7 | 463 | 0 | Beam 0.5-0.61s; Beam 0.01-0.06s | idle x5, down_right x1; none x6 |
| 071 ep143 | 79.90 | Combo2 | 7 | 442 | -10 | Beam 0.62-0.62s; Beam 0.04-0.09s | down_left x4, idle x1, up_right x1; none x5, dash x1 |
| 071 ep143 | 80.35 | Combo3 | 8 | 292 | 0 | Beam 0.04-0.09s | up_right x5; none x4, dash x1 |
| 071 ep143 | 87.55 | Combo2 | 7 | 462 | -12 | Beam 0.31-0.63s; Beam 0.04-0.09s | up_right x3, right x2; none x4, dash x1 |
| 071 ep143 | 95.85 | Combo2 | 7 | 476 | -5 | Beam 0.49-0.65s; Beam 0.02-0.08s | up_right x3, right x1, idle x1; none x5 |
| 071 ep143 | 130.60 | Combo1 | 7 | 420 | 12 | Beam 0.03-0.61s | down_left x4, up_left x1, left x1; none x6 |
| 071 ep143 | 141.20 | Combo1 | 10 | 463 | 5 | Beam 0.01-0.65s | right x3, idle x2, up_right x1; none x6 |
| 071 ep143 | 141.65 | Combo2 | 10 | 376 | -5 | Beam 0.11-0.65s; Beam 0.06-0.06s | right x3, up_right x2; none x4, dash x1 |
| 071 ep143 | 142.15 | Combo3 | 11 | 210 | -138 | Beam 0.65-0.65s; Beam 0.06-0.06s | up_left x3, up_right x2; none x5 |

### Proposals

Ranked smallest first. Both of the useful ones are a heading change in `agent/policy/heuristic.py`. They use her position, facing and `Fury3BeamCharge` age, which are already in `obs`. The counterfactuals move the hero and leave her recorded path alone: she does not track during the charge or the lunge, and combo3 does not re-aim. They are not a policy replay.

1. During a long `Fury3BeamCharge`, step off her facing instead of backing straight away. No mod export. The slash corridor is about 230 units off her line (210 plus the hero) and about 1100 long (the 460 box plus the measured 600 lunge). A sideways shift of about 220 units by the end of the charge, which 0.4 s of the hero's 540 walk covers, left him outside her recorded box on every combo1 hit: 6 in session 070 and 16 in session 071, 211 raw. A single 300 dash at the last charge frame was not enough for 2 of the 16 session 071 hits, both already near the wide tip; the earlier sideways walk did clear those two. This does not cover combo2 or combo3, because she aims again. It also must not spend the dash (see 2). Waiting until age 0.55 s to be sure it is the whip leaves only about 0.1 s, which is not enough to walk off the line, so the sideways step has to start while the charge could still be the ring. A pure sideways walk from the first sample finished inside the 460 ring core on 11 of 21 ring-length charges in these logs, all ones that started inside about 200. The sideways step has to keep the existing outward bias until the charge is known to be the whip. That combined heading was not replayed against the orbs.

2. On the short charge, dash off the new facing and keep walking that way. No mod export. All 25 combo2 hits had that one-to-two-frame pose. A 300 dash off its facing cleared the slash box on all 25 (229 raw). Stopping there still left him inside the 450 burst: the closest she came on her recorded path was about 300 to 370. Walking on at 540 for the 0.55 s until combo3 put all 8 bursts past 545 (79 raw). The dash cooldown is 8 decisions (`dash_cooldown_steps`), and episode 57's decisions were every 2 frames, so 0.8 s. The short charge arrives about 0.6 s after the long charge ends, so this dash is free only if proposal 1 did not dash. The two rooted combo2 windows were rooted by combo1's grip; a combo1 miss removes that.

3. Export `Fury3WhipWhirlFire`. It is the drawn lunge, and it is not in `obs`. It would not have marked any hit these logs did not already mark with `Fury3BeamCharge` in the previous second, and her position already shows the lunge. No additional hits in these recordings. Not worth a mod change on this evidence.

Together, 1 and 2 account for all 55 hits (519 raw) if the sideways walk clears combo1 without a dash and the short-charge dash is therefore available. The part not checked is the ring, for a sideways step taken before age 0.55 s.

### Commands

Scratch script outside the repo, reading `runtime/logs/live070b.jsonl`, `runtime/logs/live070c.jsonl` (live070d shares it) and `runtime/logs/live071b.jsonl`, joined to `inputs.jsonl` in `runs/20261206T140111Z-heuristic-live070b`, `runs/20261206T154755Z-heuristic-live070d` and `runs/20261207T041858Z-heuristic-live071`. No tests: docs and this Report only. Speed on every observation in these fights was 1.

### Open questions

- What cut episode 143's early whip hits to 7 and 8. It had worn off by the last chain.
- Whether a heading that gains side and still gains distance, for the first 0.5 s of every `Fury3BeamCharge`, misses the ring orbs. The pure sideways walk does not.
- Where the lunge is authored. It is not a `SelfVelocity` on the combo weapons. It is her position in the log, and on screen it is the whip-fire pose.
- The two short lunges (about 210 to 360 instead of 600) were not separated into wall hits.
- The dash-cooldown claim uses the decision spacing, not a replay of the policy.

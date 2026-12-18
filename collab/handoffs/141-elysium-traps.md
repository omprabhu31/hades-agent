# 141: Elysium trap and flame-wheel blasts

Status: DONE
Owner: Grok
Base: `ebc6aae` (integration, live086; includes 139)

## Goal

Take less damage from Elysium arrow traps, hoplite spears and flame-wheel death blasts, using only what is drawn.

## Measurements (live086)

`runtime/logs/live086.jsonl`, with applied controls from that run's `inputs.jsonl`. Damage rows are logging only. Positions are world units. Times are camera game time.

| Room | Depth | Source | Hits | HP lost |
| --- | ---: | --- | ---: | ---: |
| C_Combat14 | 33 | ArcherTrap / ArcherTrapWeapon | 4 | 80 (20 each) |
| C_Combat14 | 33 | ChariotSuicide / ChariotRamDeathWeapon | 6 | 54 (9 each) |
| C_Combat02 | 30 | PhalanxTrap / PhalanxTrapWeapon | 3 | 34 (12, 12, and 10 of a 12-damage hit) |
| C_Combat06 | 32 | PhalanxTrap / PhalanxTrapWeapon | 1 | 12 |
| C_Combat13 | 31 | ChariotSuicideElite / ChariotRamDeathWeapon | 2 | 18 (9 each) |
| C_Combat04 | 28 | BlastCubeFusedRegenerating / BlastCubeExplosionElysium | 1 | 15 |
| C_Combat12 | 29 | BlastCubeFusedRegenerating / BlastCubeExplosionElysium | 1 | 15 |

The log does not say why one spear hit removed 10 HP from a 12-damage row.

### Hoplite spears

Trap rows are position, `disabled` and sometimes `firedAgo`. No facing, no armed pose. Every statue was enabled. `firedAgo` was absent until the hit frame (0.03 to 0.06).

- 1510.44, C_Combat02: the hero walked into statue 521128 (343 away, then 80.9 at 0.56 s before the hit). At the hit the nearest statues were 90.4, 132.5 and 201.5, and several showed `firedAgo` 0.04 together. Applied input up-left.
- 1514.45: the hero stood at (6693.8, 8655.7) for the whole 2.5 s window, 76.6 from statue 521128. Applied input was no movement. `firedAgo` was empty until 0.06 on the hit.
- 1544.02: he stayed about 74 to 118 from that same statue. Applied input down on the hit frame. `firedAgo` empty until 0.04.
- 1676.27, C_Combat06: he walked down onto statue 526304 and was 145.7 away when it fired (spear range 150). Applied input down, then down with cast. `firedAgo` empty until 0.03.

The 0.5 s pre-attack is not in the observation, so these traces cannot show the flash a player sees before the spear.

### Ballistas

The four bolts hit while the hero was about 1,000 to 1,600 from every ArcherTrap. Trap rows have no facing and no wind-up. `firedAgo` and the logging-only shot list drop after 2 s.

Projecting those logged shots at 500 units/s with world Y downwards:

- 1792.91: statue 523558, facing 333.5, 3.18 s after the shot. The hero was 56 off the line and 56 from the projected bolt.
- 1808.64: the same statue and facing, 3.87 s after the shot. 52 off the line and 61 from the bolt.
- 1782.27: the closest line was 77.5 off statue 523558 at 2.55 s, but the projected bolt was still 185 short of the hero.
- 1807.33: 25.3 off statue 523570's line at 2.56 s, with the projected bolt 209 short.

Two hits match a logged bolt. Two sit near a logged line that a 500-speed projection has not reached. The trace cannot show the 2 s ballista shake, because that pose was not exported, and it cannot show the bolt graphic itself.

### Flame wheels

On the hit frame the wheel that blew was already gone, or only a farther wheel remained. The last frame that still had a charging wheel within 250, 0.02 to 0.07 s earlier:

| Game time | Wheel | Distance | Pose age | Bar |
| ---: | --- | ---: | ---: | --- |
| 1585.65 | ChariotSuicideElite | 57.6 | 2.94 | armour 1, no hp fraction |
| 1589.30 | ChariotSuicideElite | 72.0 | 3.29 | armour 1, no hp fraction |
| 1777.55 | ChariotSuicide | 70.4 | 1.23 | hp fraction 0.53 |
| 1779.64 | ChariotSuicide | 68.5 | 2.25 | hp fraction 1 |
| 1785.32 | ChariotSuicide | 116.0 | 2.54 | hp fraction 1 |
| 1791.37 | ChariotSuicide | 165.5 | 2.19 | hp fraction 0.53 |
| 1795.00 | ChariotSuicide | 54.2 | 4.06 | hp fraction 1 |
| 1796.12 | ChariotSuicide | 85.6 | 3.62 | hp fraction 1 |

`SuicideChariotAttackCharge` was the drawn pose on each of those frames. The wheels were not waiting on an empty health bar. The death blast is the ellipse of radius 220 with scales 0.9 and 0.5. The existing lunge sidestep stays inside that ellipse.

### Phoenix eggs

Both 15-damage hits arrived with no fusing egg inside 500. In the 2.5 s before them the nearest exported egg was about 790 (C_Combat04) and 958 (C_Combat12), and `fusing` was false. Earlier in C_Combat04, egg 481536 was fusing from 1365.40 while the hero stood at 269 to 301 until 1367.36; the damage is at 1375.68, eight seconds later. Across the visits the closest egg was 67.5 and 133.9, and `fusing` was true on 38 and 76 frames. This sample does not show a fusing egg inside the blast at the moment of the hit, so blast handling is unchanged. It also cannot show an egg that had already left the observation.

## Change

`mod/AgentBridge.lua` now exports `angle` and `windup` on ArcherTrap, PhalanxTrap and PhalanxTrapPassive, the same facing and pre-attack pose already used for enemies. Plates are unchanged. No new global table.

`_elysium_hazard_escape` in `agent/policy/heuristic.py` (its own function, so the Nemean ram work can merge beside it):

- While a ballista's pre-attack is drawn, or for 4.5 s after a fire that was visible, step off its facing if the hero is within 80 of the line and not already behind the bolt. The 4.5 s covers the logged arrivals at 3.18 s and 3.87 s, which outlast the 2 s fire memory. The bolt itself is still not in the observation.
- While a hoplite spear is in its pre-attack or within 1.5 s of firing, leave the trigger ellipse and, when the facing is known, the 150-unit spear.
- While `SuicideChariotAttackCharge` is drawn and the hero is inside the death ellipse, move out of it instead of sidestepping. Farther wheels still use the existing lunge.

## Verification

```sh
nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests/test_elysium_traps.py tests/test_elysium.py tests/test_chariot.py tests/test_bridge_mod.py tests/test_policy_heuristic.py tests/test_navigation.py
nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent
git diff --check
```

488 passed. Pyflakes and the whitespace check were clean.

Open-loop replay of logged action frames, stall inference off, policies reset on each room visit. The baseline is this same policy with `_elysium_hazard_escape` forced to return nothing. Navigation was not changed.

| Run | Biome | Room visits | Decisions | Changes |
| --- | --- | ---: | ---: | ---: |
| live084 | Tartarus | 33 | 12,760 | 0 |
| live084 | Asphodel | 13 | 8,349 | 0 |
| live085b | Tartarus | 22 | 7,556 | 0 |
| live085b | Asphodel | 7 | 5,082 | 0 |
| live085b | Elysium | 2 | 590 | 0 |
| live086 | Tartarus | 19 | 5,709 | 0 |
| live086 | Asphodel | 5 | 3,281 | 0 |
| live086 | Elysium | 8 | 3,225 | 131 |

live085b's two Elysium visits did not put the hero on a cue this reflex handles. live084 has no Elysium combat in this count.

## Review fixes

The ballista step now runs after the Nemean ram dodge. Its heading has to clear drawn ram bodies, the other live hazards and the room walls, and it yields when every heading is blocked. Flame-wheel and spear escapes still come first.

Facing, the pre-attack and `firedAgo` for a ballista or hoplite spear are exported only while the statue is inside the same 800 by 400 hero inset the magma landing uses. An off-screen launch is not stored. Flight memory starts only when a wind-up that was on screen ends in a fresh `firedAgo`. A wind-up that ends without a fire is dropped. The bolt is at 180 + 500·t and the line stops at the first wall. The spear's trigger ellipse is centred 120 in front of the statue, and the spear covers 50 to 200.

When the escape is the action, `escape_reason` is `(branch, id, hold seconds)` and the input log records it as `escape`.

Open-loop replay after these fixes, same method as above:

| Run | Biome | Decisions | Changes |
| --- | --- | ---: | ---: |
| live084 | Tartarus | 12,760 | 0 |
| live084 | Asphodel | 8,349 | 0 |
| live085b | Tartarus | 7,556 | 0 |
| live085b | Asphodel | 5,082 | 0 |
| live085b | Elysium | 590 | 0 |
| live086 | Tartarus | 5,709 | 0 |
| live086 | Asphodel | 3,281 | 0 |
| live086 | Elysium | 3,225 | 142 |

live086 recorded 88 escape actions. The longest hold was 4.01 s, a flame wheel (id 1000013). No escape fired outside Elysium. Related tests: 627 passed. Pyflakes clean.

## Re-check

A launch is recorded only when the statue is inside the inset at that moment, not because the previous snapshot listed it. The pre-attack is exported only while `GetAnimationName` still returns that graphic.

The ballista keeps one side of the line, and a walk is accepted when the dash distance is blocked. The flame-wheel step uses the point a stride further from the wheel and drops any heading that meets a wall.

Open-loop replay after this re-check:

| Run | Biome | Decisions | Changes |
| --- | --- | ---: | ---: |
| live084 | Tartarus | 12,760 | 0 |
| live084 | Asphodel | 8,349 | 0 |
| live085b | Tartarus | 7,556 | 0 |
| live085b | Asphodel | 5,082 | 0 |
| live085b | Elysium | 590 | 0 |
| live086 | Tartarus | 5,709 | 0 |
| live086 | Asphodel | 3,281 | 0 |
| live086 | Elysium | 3,225 | 119 |

live086 recorded 87 escape actions. The longest hold was still 4.01 s, flame wheel 1000013. Nothing outside Elysium changed. Related tests: 632 passed. Pyflakes clean.

## Round 2

If every step on the ballista's committed side is blocked, the other side is tried, and the commitment changes only when that step is clear. A launch from an invisible statue is not stored, even inside the inset.

The same open-loop replay still changes 0 decisions outside Elysium. live086 Elysium stays at 119 of 3,225, 87 escapes, longest hold 4.01 s (wheel 1000013). Related tests: 634 passed. Pyflakes clean.

## Open

The bolt graphic is still not exported, so a fire that was never on screen is not tracked. Two of the four logged bolts are not explained by a 500-speed projection of the shots that were still in the 2 s memory. The phoenix-egg hits are not tied to a fusing egg that was still in view. Whether the new tells actually reduce damage needs a live run. The `escape` field on the input log is what that run should use for ballista over-dodging.

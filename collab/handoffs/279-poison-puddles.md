# 279: out of the rat brutes' poison
Status: IN REVIEW
Owner: Claude (lead)

## Goal
In the Temple of Styx he does not stand in poison, and a dose costs him little.

## Context
- live118's deepest attempt (depth 49) ended in D_Combat02: he stood on one spot for four seconds, swinging at three rat brutes (`RatThug`) and then at nobody, while poison took 165 HP. The poisonings by brutes in live114 to live118 cost 339 HP in eight spells.
- Game data (`EnemyProjectiles.sjson` 9737 to 9840, `Enemies.sjson` 1554, `WeaponData.lua` 15298): a shake throws 4 to 6 small puddles (radius 75) 80 to 235 units off, a death leaves a large one (175). They lie for 15 s, 0.6 as high as wide. A dose is 1 HP each 0.13 s for 8 s, begins after 0.85 s and adds to those before, up to 10: about 60 HP a dose, and a puddle gives one about every half second (from the ticks of live118; the interval is not in the data as such).
- The puddles are drawn, but the bridge does not send them, and the game's scripts give no list of them. The policy had no rule for them, and went to a cure pool only within 900 units; in that room the nearest was 1,056 off.

## Change
- `agent/policy/puddles.py` (new): what he can know of them. A brute that fell before his eyes: the large puddle there. Poison that starts, or grows stronger by the HUD's health, with a brute that has shaken near: a small one where he stood when the dose was taken. While poisoned, also the ground within 200 units of each shake. All from what is drawn; nothing about units out of sight.
- `heuristic.py`: these are zones like any other (`_PuddleZone`): he walks out, or dashes if the way out is over 90 units, and steps into none. The shaken ground counts only while no cure pool is worth the walk.
- `_beside_puddles`: where a puddle bars the step he meant, he swings at whom he reaches from there, else goes round it, or over it with a dash.
- The way to a pool leads round known puddles, and a fresh dose is worth a pool up to 1,500 units off (as long as 1.5 s of it are saved).

## Evidence (models, not live play)
`runtime/analysis/279/closed.py`: the recorded poisonings, he moved by the policy, enemies as recorded, puddles by the game's data with ten random throws each. HP lost to poison, before and after:

| Visit | from | before | after |
|---|---|---|---|
| live114 D_Mini03 | 1928.5 | 50.8 | 17.8 |
| live116 D_Mini13 | 4082 | 74.7 | 22.0 |
| live116 D_Combat03 | 4177 | 43.0 | 20.5 |
| live117 D_Mini05 | 2086 | 60.4 | 13.6 |
| live118 D_Combat02 | 5596 | 65.9 | 11.9 |
| live118 D_Combat02 | 5597.5 (the poisoning that killed him) | 161.1 | 2.6 |

`runtime/analysis/279/sim.py`: whole fights in closed loop with brutes that chase, bite and shake; 6 seeds each, 45 s at most (60 s before the change). He does 160 HP a swing there, less than in live118, so these fights are long. Poison, bites, seconds, won:

| Room | brutes | before | after |
|---|---|---|---|
| D_Combat02 | 1 | 28.7, 29.2, 8.5, 6 of 6 | 24.3, 25.0, 9.8, 6 of 6 |
| D_Combat02 | 3 | 763.3, 54.2, 30.6, 6 of 6 | 205.5, 37.5, 39.4, 4 of 6 |
| D_Combat03 (no pool) | 3 | 778.5, 54.2, 29.5, 6 of 6 | 246.7, 37.5, 31.2, 5 of 6 |

The three fights not won were still going at 45 s with him alive on the model's 900 HP. The price is time: where a large puddle closes a passage he waits for up to 15 s, unless a dash leads over it. In the model a brute behind a wall then stands still; in the game it would come to him.

## Not done
- Gas traps (`PoisonTrapWeapon`, 7 HP in live118) and Satyrs' darts are not puddles; the longer way to a pool holds for them too.
- The mini-boss brute shakes more and farther (500 units a second); its puddles count by the same rules, its throws may land outside the 450 units allowed for.

## Acceptance criteria
- `tests/test_puddles.py`, whole suite, pyflakes.
- Live: HP lost to `RatPoisonShake` and `RatDeathPuddle` for each poisoning (base 339 HP in eight, live114 to live118): eight poisonings, pass at 15 HP or less each on average and no stand of over a second in poison; revert at 40 or more, or if he waits at a puddle for over 10 s under fire.

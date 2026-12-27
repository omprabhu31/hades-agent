# 279: out of the rat brutes' poison
Status: DONE (merged; live check open)
Owner: Claude (lead)

## Goal
In the Temple of Styx he does not stand in poison, and a dose costs him little.

## Context
- live118's deepest attempt (depth 49) ended in D_Combat02: he stood on one spot for four seconds, swinging at three rat brutes (`RatThug`) and then at nobody, while poison took 165 HP. The poisonings by brutes in live114 to live118 cost 339 HP in eight spells.
- Game data (`EnemyProjectiles.sjson` 9737 to 9840, `Enemies.sjson` 1554, `WeaponData.lua` 15298): a shake throws 4 to 6 small puddles (radius 75) some 80 to 235 units off (worked out from speed and angle, not measured). They lie for 15 s, 0.6 as high as wide, and dose about every half second (`Fuse = 0.5`, `MultiDetonate`). A dose is 1 HP each 0.13 s, begins after 0.85 s and adds to those before, up to 10. All of it ends 8 s after the first dose (`ExtendDurationOnReapply = false`; live114, D_Combat02).
- **The large puddle a brute leaves where it dies carries no poison** (`PoisonPuddle` has no effect; in live114, D_Mini03, he stood in one for 4.7 s without a dose, see the reviews). The first version, 9893929f, kept off it for 15 s; both reviews found this.
- The puddles are drawn, but the bridge does not send them, and the game's scripts give no list of them. The policy had no rule for them, and went to a cure pool only within 900 units; in that room the nearest was 1,056 off.

## Change
- `agent/policy/puddles.py` (new): what he can know of them. Poison that starts, or grows stronger by the HUD's health (two ticks running, so that a light blow is not taken for a dose), with a brute that has shaken near: a small puddle where he stood when the dose was taken. While poisoned, also the ground within 200 units of each shake, unless he stands in a puddle he knows of. All from what is drawn; nothing about units out of sight.
- `heuristic.py`: these are zones like any other (`_PuddleZone`): he walks out, or dashes if the way out is over 90 units, and steps into none. The shaken ground counts only while no cure pool is worth the walk.
- `_beside_puddles`: where a puddle bars the step he meant, he swings at whom he reaches from there, else goes round it, or over it with a dash.
- The way to a pool leads round known puddles, except those within 700 units of it, which he does not heed on the way there at all: a dose hurts only from 0.85 s on, and the pool takes it soon after. A pool without a free way is tried again after 1 s, not 5.
- Fresh poison is worth a pool up to 1,500 units off, as long as 1.5 s of it are saved.

## Evidence (models, not live play)
The tables of 9893929f are void: its models let large puddles poison and doses outlast the first. These are from the corrected ones.

`runtime/analysis/279/closed3.py`: the recorded poisonings, he moved by the policy, enemies as recorded, puddles by the game's data with ten random throws each. HP lost to poison, before and after:

| Visit | from | before | after |
|---|---|---|---|
| live114 D_Mini03 | 1928.5 | 2.8 | 2.2 |
| live116 D_Mini13 | 4082 | 20.0 | 18.5 |
| live116 D_Combat03 | 4177 | 39.2 | 18.7 |
| live117 D_Mini05 | 2086 | 53.1 | 8.6 |
| live118 D_Combat02 | 5596 | 34.4 | 11.1 |
| live118 D_Combat02 | 5597.5 (the poisoning that killed him) | 87.9 | 9.5 |

`runtime/analysis/279/sim3.py`: whole fights in closed loop against three brutes that chase, bite and shake; 40 seeds in each room, 45 s at most. He does 160 HP a swing there, less than in live118, so these fights are long. Mean poison, bites, seconds, won, with one part of the change switched off at a time:

| | D_Combat02 | D_Combat03 (no pool) |
|---|---|---|
| before | 300.6, 67.5, 36.6, 28 | 560.5, 75.6, 28.6, 40 |
| **after** | 159.8, 55.6, 35.6, 28 | 270.4, 56.2, 30.2, 40 |
| without `_beside_puddles` | 146.8, 48.1, 43.6, 7 | 310.8, 68.1, 43.7, 10 |
| without its dash over a puddle | 154.8, 53.8, 37.2, 28 | 270.1, 57.5, 31.0, 34 |
| without the dash out | 257.9, 63.8, 36.3, 30 | 331.9, 72.5, 30.5, 37 |
| without the shaken ground | 163.9, 53.1, 35.3, 29 | 372.7, 59.4, 29.7, 39 |
| puddles count as crowding | 169.3, 58.8, 37.8, 27 | 310.1, 62.5, 32.0, 36 |

The rows without `_beside_puddles`, without either dash and with crowding are from slightly earlier versions, whose "after" was 184 and 254 HP (the first three) and 179 and 248 (crowding). Stands of 1 s or more in a puddle: 4 and 7 in 40 fights, the longest 2.5 and 1.2 s (4.9 s before the last review). The fights not won were still going at 45 s. A fight still costs a lot of poison in the model, more than live so far.

## Not done
- Gas traps (`PoisonTrapWeapon`, 7 HP in live118) and Satyrs' darts are not puddles; the longer way to a pool holds for them too.
- The mini-boss brute shakes more and farther (500 units a second); its puddles count by the same rules, its throws may land outside the 450 units allowed for.
- Two doses before the first tick count as one. With decisions 0.3 s apart a third of further doses go unseen (review).

## Acceptance criteria
- `tests/test_puddles.py`: 18 of 19 changes to the new code, one at a time, make a test fail; that puddles do not count as crowding rests on the table alone. Suite: 1217, 1452, 1369 and 1182 passed, 10 skipped, 1 xfailed; pyflakes clean.
- Live: HP lost to `RatPoisonShake` for each poisoning (base 339 HP in eight, live114 to live118; 200 HP in six in live119, before the change): eight poisonings, pass at 15 HP or less each on average and no stand of over a second in poison; revert at 40 or more, or if he waits at a puddle for over 10 s under fire.

## Reviews (Grok, Claude; two rounds)
- 9893929f: death puddles are harmless (both); a mark near a pool stopped the cure; stacked doses end with the first; light blows left false marks; most branches untested; the models overstated the gain. All settled in fc215201.
- fc215201: he froze where a puddle beside the pool barred his step but not his plan (Grok), and between a known puddle and shaken ground (Claude); a pool given up stayed so for 5 s. Settled by the lead after it, tested, not reviewed again.
- Left: two light blows on neighbouring decisions still pass for a dose; decisions 0.3 s apart miss a third of further doses.

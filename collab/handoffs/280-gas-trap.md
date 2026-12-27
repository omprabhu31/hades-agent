# 280: the gas traps of the Temple of Styx
Status: IN PROGRESS (review)
Owner: Claude (lead)

## Goal
Keep the hero out of the green clouds of the Temple's gas traps. They cost 200 HP in two visits to D_Mini12 in live119 (129 and 71).

## Context
- The trap is `PoisonTrap`, a row of `obs.traps`; when it goes off in the picture, `firedAgo` tells for two seconds.
- Game data (`PoisonTrapWeapon`): the cloud grows by 75 units a second to 425 (up and down 0.58 of that), so it is gone after some 5.7 s.
  Whoever stands in it takes a dose of the same poison as from the brutes' puddles every 0.8 s; the poison ends 8 s after the first dose (279).
- Until now the policy knew the trap only as something not to step on. The cloud was unknown.
- In both visits he fought Snakestones (`HeavyRangedForked`). `_out_of_fans` (267), which picks the way out of their beams, runs after the
  ordinary choice and asked nothing about poison: it walked and dashed him into clouds, and puddles, that the choice before it had kept off.

## What it does
- `GasClouds` (`agent/policy/puddles.py`): where and when each trap he saw go off did so. Its zone is the cloud as large as it will be half a
  second later, and joins those of the puddles: he leaves it, does not enter it, and the way to a cure pool leads round it (its size rounded up
  to 100 there, so that the way is not planned anew at every decision).
- `_out_of_fans` counts the poison on each way: 10 burns (a burn is 2 HP) for each 0.8 s in a cloud or a puddle, except while a dash protects him.

## Scope
`agent/policy/puddles.py`, `agent/policy/heuristic.py` (`_puddle_zones`, `_lying_poison`, the way to a pool, `_out_of_fans`), `tests/test_gas_traps.py`.

## Evidence
Both visits replayed with the policy moving the hero for 8 s from just before the trap goes off (`runtime/analysis/280/closed.py`; the enemies and
their beams stay as recorded, beams are not counted; ten delays of 10 to 46 ms):

| visit | main: HP to poison, swings | zones only | zones and `_out_of_fans` |
|---|---|---|---|
| depth 42 | 80.2, 2.7 | 39.2, 1.5 | 15.4, 2.9 |
| depth 51 | 11.9, 6.6 | 45.6, 6.0 | 0.0, 8.3 |

A further price for entering a cloud made no difference beyond the spread of the ten and was left out.

## Live check
HP lost to `PoisonTrapWeapon`; base live119: 200 in two visits. Pass: under 30 a visit with a trap gone off. Revert if beams cost clearly more
in rooms with Snakestones and gas than before.

## Not done
A trap that goes off out of the picture is not known, even once its cloud reaches him. Luring enemies into the gas.

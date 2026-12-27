# 280: the gas traps of the Temple of Styx
Status: DONE (reviewed by Codex and Grok, merged; the live check is open)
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
- `_out_of_fans` counts the poison on each way: 10 burns (a burn is 2 HP) for each 0.8 s in a cloud or a puddle, except while a dash protects him,
  and 10 more for entering one: the first dose comes at once.
- Puddles within 700 of a cure pool do not bar the way to it (279). For gas this holds only if the cloud covers the pool itself: a cloud grows to
  several times a puddle, and live119's trap lay 667 from its pool.

## Scope
`agent/policy/puddles.py`, `agent/policy/heuristic.py` (`_puddle_zones`, `_lying_poison`, the way to a pool, `_out_of_fans`), `tests/test_gas_traps.py`.

## Evidence
Both visits replayed with the policy moving the hero for 8 s from just before the trap goes off (`runtime/analysis/280/closed.py`; the enemies
stay as recorded; ten delays of 10 to 46 ms). Beams: Grok's model, which turns the recorded Snakestones' beams after him, without walls:

| visit | main: poison HP, beams HP, swings | 280 |
|---|---|---|
| depth 42 | 80.2, 77.6, 2.7 | 12.0, 71.0, 5.1 |
| depth 51 | 11.9, 67.4, 6.6 | 1.5, 64.2, 8.1 |

With the zones alone, without `_out_of_fans`, depth 42 cost 39.2 HP and depth 51 45.6. On the map of D_Mini12, poisoned, from 32 places round the trap
(`280/poolmap.py`): no time in the cloud, and the pool reached as often as when the cloud beside it did not count. On floor without a map he may
stand at the edge of the cloud for up to a second, because the way to the pool is then a straight line.

## Reviews
Codex and Grok, both of `7cf17bad`, both "merge after fixes". Taken: the cloud beside a pool; a crash of `_out_of_fans` when every way is shut (as old as
267); the price for entering; the beams in the table; stronger tests (each of the four rules broken on purpose now fails one). A trap that goes
off out of the picture: `CueView` takes its `firedAgo` away before the policy looks, now tested through the whole policy. The fixes are
tested, not reviewed again. Unchecked: whether a dash also protects from a dose of gas, as it does from a puddle's (assumed here and in the model).

## Live check
HP lost to `PoisonTrapWeapon`; base live119: 200 in two visits. Pass: under 30 a visit with a trap gone off. Revert if beams cost clearly more
in rooms with Snakestones and gas than before.

## Not done
A trap that goes off out of the picture is not known, even once its cloud reaches him. Luring enemies into the gas.

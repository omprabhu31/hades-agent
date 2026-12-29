# 328: Hades' stones and casts
Status: IN PROGRESS
Owner: Antigravity (implementer)
## Goal
Fewer HP lost to Hades' stones (their rings) and to the casts that bring them, with no less damage a second to him. He has been beaten in 2 of 5 fights; this fight decides a run.
## Context
- Hits in his room (`runtime/analysis/307/hits/LIVE.jsonl`, `D_Boss01`; live119, live121, live124, live125, live126; 1,978 HP in all): `HadesAmmoWeapon` (a stone's ring) 428 HP in 25 hits, `HadesCast` 347 HP in 13 hits, `HadesBidentSpin` 267 in 9.
- The stones (`HadesAmmo` in `EnemyData.lua`): 250 health, drawn with a health bar and a countdown; after 5.1 s each sends out a ring (`HadesAmmoWeapon` in `EnemyProjectiles.sjson`: radius 1,600, half as far up and down, 875 units a second, 20 HP). Destroyed before that, there is no ring.
- `runtime/analysis/328/stones.py FILE..` on `runtime/analysis/316/live{119,121,124,125}.jsonl` (the four fights, already cut): 95 stones, 54 burnt out, 41 gone sooner; 23 ring hits, 407 HP. Many of those that burnt out had been within 300 units of him, and many had full health to the end; when they appeared most lay 200 to 1,700 units off (up and down counted double).
- What there is: `agent/policy/styx.py` (`_watch_ammo`, `_ring_ways`: a dash across the ring), handoffs 301, 311, 316. The policy seems to have no rule that sends him to a stone (look into this first).
## Questions, in this order
1. Stones: who destroys them now (swings, casts, boons), and what was he doing during the 5 s of those that burnt out: could he have reached and destroyed one with two or three swings between Hades' attacks? What did the ring hits have in common (dash spent, two rings at once, in a swing, out of view)?
2. The casts: from what distance, was the pose in view, did he dash or walk, was he held by a swing or a cast?
3. What would a rule save: going for a stone near him when Hades is out of reach, gone or guarded; or keeping the dash for a ring that is due; or leaving earlier? What would it cost in swings at Hades?
## Scope
`agent/policy/`, `tests/`, this file. Not the mod, not other handoffs, STATUS, LOG or README.
## Acceptance criteria
- Causes with counts before any change. No change if none is worth it: say so with the figures.
- A model or replay with numbers, tuned on two fights at most and checked on the others and on fresh seeds; damage a second to Hades.
- Hard rule 5: only what is on screen or was seen; the countdown is drawn, so a stone he saw appear has a known time.
- Nothing changes outside `D_Boss01`. Tests that fail without the change; pyflakes clean; p99 of a decision not more than 1 ms up.
- A live check with base, pass and revert bars.
## Report

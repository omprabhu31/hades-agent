# 399: Crush Shot at Theseus' shield
Status: IN PROGRESS (built by the lead; the first review taken, the second to come)
Owner: Claude (lead)
## Goal
Against Theseus alone he spends his time on blows that land, not on casts that burst on the shield or short of him.
## Found
- A cast roots the hero for about 0.6 s and its recoil throws him some 50 units back, away from Theseus (live145). Aphrodite's cast (Crush Shot) flies 200 units and bursts over 200 more; the shield stops all from the 140 degrees in front of him.
- Six fights with that cast, Theseus alone (`runtime/analysis/399/base.py`; live117, 126, 130, 133 and two in live145): 1,316 s, 600 casts, 70 of them hurt him, 322 swings, 1,594 HP lost. live145's first took 364 s, with 174 casts of which 15 hurt him.
- By the place at the order (`casts4.py`, 0.12 to 0.22 s before the launch; fights with that cast alone, 519 to 520 casts): from within 75 degrees of his facing 11 or 12 of 283 hurt him; from the open side below 400 units about half (33 of 62 or so); from 400 to 440, 14 or 15 of 94 to 134; beyond, none.
- The other gods' casts: from the front about a third did damage, from the open side more than half; some hurt by weapons that the log doesn't link. Left as they are.
- Elsewhere the reach of 440 is right (`allrooms.py live145`): ordered from 400 to 440 units, 53 of 138 casts in ordinary rooms and 22 of 47 at the other bosses hurt someone; at Theseus 5 of 132.
## Done
`heuristic.py`: `_crush_wasted`: with Crush Shot (`_cast_reach` below `cast_max`), in the Stadium, at Theseus: no cast from farther than `_SHIELD_CRUSH` 400, nor with his shield (75 degrees) towards the hero. Without the cast the ordinary approach goes on, and from 350 units the walk round the shield (231). His facing is read by `_shield_off`, which says nothing while he is out of the picture.
## Model
`runtime/analysis/399/sim.py` is 231's model of Theseus alone (open floor, no god's aid) with three stones, each back after 5.5 s, the root, the recoil, the shield and the reach. 20 seeds, 150 s each: damage a second 18 before, 33 after; swings 47 and 88, casts 60 and 29, casts that hurt 13 and 21; HP lost 7 and 8. Without the boon both checkouts play alike. The model's Theseus has no god's aid and hits less than the real one, so the HP lost there says little.
## First review (Claude, fresh session): merge
Measurements confirmed, also that the link misses no hit. Taken by the lead: the stall's own cast and the rail's keep to the same rule; tests for the edges, an unknown facing and the stall; the marks below. Its risk, open: in the six base fights he lost 1.7 HP a second between 100 and 400 units of Theseus and 0.8 between 400 and 600, so closing in pays only if the fight gets shorter, at 1.7 throughout to about 156 s. The model lets casts from 400 to 430 units hurt more often than the logs do, which flatters the old rule.
## Live marks
Theseus alone with Crush Shot, `base.py LIVE_C_Boss01.jsonl`, after four such fights: pass if at least a third of the casts hurt him (base 70 in 600), he loses at most 266 HP a fight on average (base 1,594 in six) and dies in none; revert if he loses more than 400 HP a fight, or dies in two of the first four; anything between: go on to eight fights, then the average decides against the base (266 HP). Report the seconds and the HP a second too (base 219 s, 1.21).

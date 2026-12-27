# 301: Hades' helpers before Hades
Status: IN REVIEW
Owner: Claude (lead)
## Goal
Fewer HP lost to the enemies Hades calls up. In live121's fight a single bow Shade of the strongest kind cost 177 HP: it stood 500 to 1,100 units off and shot for 35 s, while he went after Hades, as the rule for boss rooms says (an add only within 250 units).
286 found that dodging its nine arrows a salvo does not pay.
## Why them first
They have 330 to 2,800 health and armour (two to fifteen swings, `EnemyData.lua`; the bow Shade 1,750) and come only twice, when Hades' first bar falls to two thirds and to one third. Killing one ends its damage for good; Hades' health waits.
## Change (`agent/policy/heuristic.py`)
- `_hades_helper`: in `D_Boss01` he goes for the nearest of the ten kinds in `_HADES_HELPERS` and stays with it until it falls. One that has lost no health for 8 s is left for 10 s, so that nobody he cannot get at keeps him from Hades.
- Left out: the shield crystal, the Dracon and the hand (they hardly hurt, or hide).
- The dodges, the punish of an enemy that has just struck and the swings at whoever stands beside him are as before. With the Rail (295) nothing changes: `_rail_press` picks its own target.
- Only places on the screen or last seen are used, and health bars as drawn.
## Model (`runtime/analysis/286/fight.py`, whole fights against both bars, helpers by the game's own draw; HP lost a fight, standard error)
| seeds | before | helpers first |
|---|---|---|
| 300 to 323 | 3,366 (180) | 2,774 (159) |
| 324 to 347 | 3,004 (169) | 2,615 (141) |
| 348 to 371 | 3,003 (227) | 2,823 (187) |
| all 72 | 3,124 | 2,737 |

A fight takes 257 s instead of 250. Leaving a helper only after 16 s is no better (2,633 and 2,673 in the first two rows). By kind, 12 seeds each, first version without the 8 s: bow 5,028 to 3,842, Witch 3,512 to 2,938, sword 3,783 to 3,359, pitcher 2,645 to 2,481, spear 2,735 to 2,594, shield 2,832 to 2,361, Chariot 2,330 to 2,520.
The hero of the model cannot die and loses far more than the real one; only the comparison counts.
## Live check
HP lost to helpers in a fight with Hades (`runtime/analysis/hitsum.py LIVE D_Boss01 -v`), together with 286: base 91 in live119's fight, in live121 see STATUS. Two fights, pass at 60 or less each. Revert if a helper he goes for keeps him from Hades for over 20 s.
## Reviews
Open.

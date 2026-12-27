# 301: Hades' helpers before Hades
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Goal
Fewer HP lost to the enemies Hades calls up. In live121's fight two bow Shades of the strongest kind cost 177 HP: they stood up to 1,300 units off and shot for 35 s, while he went after Hades, as the rule for boss rooms says (an add only within 250 units).
286 found that dodging their nine arrows a salvo does not pay.
## Why them first
They have 280 to 2,800 health and armour (two to fifteen swings, `EnemyData.lua`; the bow Shade 1,750), and Hades calls them only twice, when his first bar falls to two thirds and to one third. Those still alive when his first bar is empty vanish.
A fallen Shade leaves a soul (250) that takes up its weapon again at full health if it is not caught. The shield crystal (1,000) makes Hades and the others within 650 units invulnerable for 5 s at a time.
## Change (`agent/policy/heuristic.py`)
- `_hades_helper`: in `D_Boss01` he goes for a soul first, then for a shield crystal, then for the nearest of the ten other kinds in `_HADES_HELPERS`, and stays with it until it falls or one of a higher rank is there. When one has lost no health for 8 s, Hades has 10 s, and another helper goes before that one.
- Left out: the Dracon and the hand (they hardly hurt).
- The dodges, the punish of an enemy that has just struck and the swings at whoever stands beside him are as before. Not with the Rail (295).
- Only places on the screen or last seen are used, and health bars as the bridge has always given them; nothing before the first picture of a visit.
## Model (`runtime/analysis/286/fight.py`, whole fights against both bars, helpers by the game's own draw; HP lost a fight, standard error)
| seeds | before | as merged |
|---|---|---|
| 300 to 323 | 3,366 (180) | 2,690 (205) |
| 324 to 347 | 3,004 (169) | 2,606 (101) |
| 348 to 371 | 3,003 (227) | 2,842 (160) |
| all 72 | 3,124 | 2,713 |

A fight takes 255 s instead of 250. By kind, 12 seeds each, first version without the 8 s: bow 5,028 to 3,842, Witch 3,512 to 2,938, sword 3,783 to 3,359, pitcher 2,645 to 2,481, spear 2,735 to 2,594, shield 2,832 to 2,361, Chariot 2,330 to 2,520.
Limits: the model's hero cannot die and loses far more than the real one, so only the comparison counts; it has no souls, no crystals and no Dracon; it credits swings by distance alone (with facing and walls asked for as well, Codex found 3,208 to 2,721 on 12 seeds, and the reverse on 4 others).
## Live check
HP lost to helpers in a fight with Hades (`runtime/analysis/hitsum.py LIVE D_Boss01 -v`), together with 286: base 91 in live119's fight, in live121 201 (177 by the bow Shades, 24 by a Numbskull). Two fights, pass at 60 or less each. Revert if a helper he goes for keeps him from Hades for over 20 s.
## Reviews
Both of `d9430fef`: merge after fixes. The fixes are the lead's, tested, not re-reviewed.

Codex: three helpers out of reach in turn, or one within 250 units, could keep him from Hades for good; a growing bar counted as progress; the first version went for rows before the first picture and kept its memory into another visit; the Rail took part. All fixed.
Not done: only helpers in the picture. One he has seen and that shoots from beyond the edge is worth the walk.

Antigravity: souls and shield crystals were left out, with the game's data for both; now in, and first. Corrected above: two bow Shades, not one, and the smallest has 280.
Left: while Hades cannot be seen he goes for whoever there is, also one he has just left; a shield Shade met from the front takes no harm, so the 8 s will often end that chase.

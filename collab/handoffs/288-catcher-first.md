# 288: the Soul Catcher before the other enemies
Status: DONE (merged 2026-12-27; not yet live)
Owner: Claude (lead)

## Finding
Soul Catchers (`FlurrySpawner`, the ordinary ones of Elysium) cost 743 HP in five of the six sessions live115 to live120 (745 by a recount), the second most after the Snakestones' beams.
One attack is 18 butterflies in 4.5 s, one attack every 11 s or so; each flies at 200 a second, turns after him by 50 degrees a second, lives 15 s and takes 3 HP (`EnemyProjectiles.sjson`, `FlurrySpawnerWeapon`). They die with their Catcher (`DieWithOwner`), which has 1,100 HP and moves at 205 a second at most (he: 540).

What a visit costs goes with how long a Catcher lives (`runtime/analysis/288/catch.py`): dead within 11 s, 0 to 27 HP in most visits; alive for 20 to 78 s, 48 to 169 HP (live115, live117 and live120 C_Combat06, live117 C_Combat13).
All of Elysium's enemies had the same rank in the kill order, so he took the nearest, and a Catcher keeps away from him.

## Change
`_SPAWNER_PRIORITY["FlurrySpawner"] = 3` in `agent/policy/heuristic.py`: he goes for a Catcher he knows of before the other enemies. As before, a neighbour in reach that winds up or has just struck is hit first (and any neighbour while he is stuck), and an unarmed Shade within 250 and a flame wheel come before it. An idle enemy in reach is passed. The mini-boss Catcher has its own rule (255).

## Model
`runtime/analysis/288/model.py` (open floor, one to three Catchers and sword Shades in two waves, butterflies by the game's data), HP lost a fight, change with standard error, paired seeds:

| Catchers, Shades | seeds | butterflies, before > after | Shades | all |
|---|---|---|---|---|
| 1, 4 | 100+40 | 103 > 48 | 5 > 7 | -53 (7) |
| 1, 6 | 100+40 | 120 > 42 | 20 > 18 | -79 (10) |
| 2, 4 | 100+40 | 193 > 91 | 7 > 8 | -102 (11) |
| 2, 6 | 200+40 | 216 > 118 | 20 > 22 | -95 (15) |
| 3, 3 | 200+40 | 293 > 181 | 6 > 11 | -107 (17) |
| 1, 6, Shades much harsher (`harsh.py`) | 400+30 | 102 > 37 | 82 > 127 | -20 (21) |
| 2, 4, Shades much harsher | 400+30 | 176 > 108 | 43 > 56 | -56 (19) |

**The gain live will be smaller.** In the model the Shades run at him, so one of them is always nearest. On the recorded frames (`target.py`) the choice changes in 97 of 724 decisions of live120's C_Combat06 (bow Shades at a distance), and in none of 1,169 (live115) and 470 (live117), where he went for the Catcher already whenever he saw it. The rest of the cost there has other causes: 289 (he paces in front of a spear trap in a gap) and three Catchers at once.
Leaving even the enemies in reach alone, as 255 does, was no better.

## Live check
HP lost to `FlurrySpawnerWeapon` for each visit with a Catcher (`runtime/analysis/288/catch.py`): base 748 HP in 16 visits without the mini-boss (live114 to live120), 47 a visit; ten visits, pass at 30 or less; revert if he loses clearly more to the other enemies in these visits.

## Reviews
**Grok and Codex (`1615e03c`): merge after fixes.** Both repeated the tables.
- *He walks past an idle enemy in reach (both; the text above said otherwise).* Tried: strike whoever is in reach first. It takes the whole gain away: with one Catcher and six sword Shades (14 seeds) butterflies 112 without the rank, 37 with it, 112 with it and this rule. With spear and shield Shades alone it does not pay either (48 seeds each, HP against no rank: spears +4 (7) with the rule and +7 (8) without, shields +18 (6) and +7 (7)). So the rule is not in, and the text is corrected.
- *Against spear or shield Shades alone the rank gains nothing* (Grok: +13 (7) and +10 (9) HP over 40 seeds; here +7 (8) and +7 (7) over 48 others). It gains against sword Shades (-79 (10)) and bow Shades (Grok: -68 (36)). The live check watches the other enemies' hits for this.
- *A Catcher that he only remembers* no longer has the rank (both).
- *Wavering between two* (both): he stays on one unless the other is 150 nearer.
- *No way to it* (Codex): after a failed route search he leaves it alone for 60 decisions. Codex's case in C_Combat02 (`gap.py`): the Shade is chosen from the second decision on, and struck at the 10th or 11th as without the rank.
- Left: an ordinary cast now goes to the Catcher, and Nova may catch fewer Shades (Codex).

## Checks
After the fixes: suite in six parts 5,342 passed, 10 skipped, 1 expected failure; `pyflakes scripts agent` clean; `tests/test_catcher_first.py` 10 passed.

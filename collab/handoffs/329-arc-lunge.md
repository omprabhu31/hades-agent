# 329: the second swing of Hades' arc combo
Status: DONE (merged 2026-12-29; live check open)
Owner: Claude (lead)
Branch on top of `fix/328-hades-stones`.
## Cause
live128: four arc-combo hits, 101 HP (five fights before: 86 HP, with one of the first swing). In all three combos (2341.3, 2345.7 and 2363.2, launch of the first swing) he was clear of the first swing, turned back towards Hades 0.18 to 0.35 s after it and was hit by the second at 0.45 and 0.48 s (the third at about the same). Replayed (`runtime/analysis/328/lead/arcdbg.py`), the policy did the same thing:
- `StyxFights._blows` counted on a lunge of 200 only until 0.05 s before the swing. Then the zone went back to where Hades stood and the hero, now "outside", walked in, while Hades lunged 200 units again.
- Both swings lunge, along the line of the first (`arcmove.py`, eleven combos: 144 to 192 units after about 0.24 s, one of 51 stopped short, 355 to 405 after both, unless something stops him; the second launch 0.31 to 0.36 s after the first). The rule put the end 200 units ahead of him, not 400, at the first launch.
- Where Hades left the picture before the first launch (2341.3: 483 units up), the combo was never taken as launched, so the second swing was forgotten.
## Change (`agent/policy/styx.py`)
- What is left of each swing's lunge is worked out from the time since its launch (`_arc_way_left`, 200 units over 0.28 s) and both are added up for the second.
- A combo whose wind-up he saw goes on in its known rhythm also when Hades has left the picture, from the place where he was last seen. Rule 5: it uses the drawn wind-up and memory only; one who would have to be in the picture and is not is still forgotten (`_missed`).
## Evidence
Model (`tests/offline_hades_fight.py`, same seeds, against 328, HP a minute):
| | Arc damage | All damage | Swings |
|---|---|---|---|
| Arc combos only, 60 seeds | 355.5, -233.6 (SE 9.7) | 560.4, -246.6 (11.8) | 41.5, -1.4 (1.1) |
| Second bar, 60 seeds | 77.3, -24.1 (7.1) | 891.6, -15.0 (48.3) | 48.4, +0.6 (0.8) |
| Second bar, 150 other seeds | 90.5, -43.1 (4.4) | 829.9, +9.5 (33.8) | 50.1, -0.5 (0.5) |

At the second bar the total does not show a gain: the beam is 478 of 830 there and went up by 58.7 (SE 33.6), about 1.7 standard errors. Live the beam cost 92 HP in five fights, so the model makes far too much of it; whether the rise is chance is open. The model has no arc combo at the first bar.
Tests: two (seen and out of the picture); both fail without the change.
## Live check
Second swings that hit, for each combo he saw begin: base 5 of 14 (live121 1 of 4, live125 1 of 5, live128 3 of 5, counted by the review's `analyze_arcs.py`; `arcmove.py` lists only eleven of them). Pass: at most 1 in the next 10 combos. Revert: 4 in 10, or more beam hits than before (7 in five fights) in the next two fights.

## Review by Antigravity (2026-12-29): merge after fixes
- Hard rule 5 clean: with Hades out of the picture, his row dropped, kept or changed gives the same output. All five recorded second-swing hits are now covered without a break.
- Fixed: Hades coming back into view just as the second swing left had that launch taken for the first, and a third swing was expected. Test added.
- Left: where a wall stops him the expected end lies too far on (small, behind him only).
- The beam's rise was chance: 100 fresh seeds -9.0 (SE 42.7) with the arc at -46.9 (5.6); beams and arcs only, 150 seeds, +27.4 (39.1) and -87.7 (5.1).

## Second review by a Claude session (2026-12-29): merge
All six recorded fights through the old and the new code: 9,171 decisions, no error, 36 changed by 329, all in arc combos; nothing changed in 13 other rooms of the Styx. In the model 26 of 112 second swings still hit (83 before), all within 0.8 s of a dash spent on the first. Small and left open: the end is up to 362 units off where something stops Hades (2 of 14 combos).

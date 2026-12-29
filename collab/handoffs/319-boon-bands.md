# 319: three boons ranked by what they did
Status: DONE, merged 2026-12-29 (small, not reviewed; the live check is open)
Owner: Claude (lead); the figures come from 317 (Antigravity, research)

## Finding
769 cleared rooms of 37 attempts with the sword (live112 to live121, live123, live125), damage a second and HP lost against what the same room usually gives (room and depth taken out, errors by attempt). Of 74 comparisons with at least five attempts behind them two hold after correcting for their number:
- **Trippy Shot** (`DionysusRangedTrait`): 13.5 HP a room less (5 attempts, 111 rooms; 11.8 less than with Zeus' cast). It had no band and scored 25, under every other cast (56).
- **Static Discharge** (`ZeusLightningDebuff`): 43 damage a second more, but 38 of its 41 rooms come from three attempts. No band either.

A third is no finding but the lack of one: Poseidon's attack boon was at 48 because nobody had measured it. In five attempts it is level with the other attack boons (12.9 damage a second above the average, not significant after the correction, and carried by the Temple rooms of two attempts).

Everything else (hammers, the order of the other attack boons, Divine Dash) shows no difference that the data can tell from chance, and stays.

The attempts were not drawn by lot: whoever has a boon late in a deep attempt also has others. The figures say what to try, not what to expect.

## Change
`agent/macro/rules.py`: Static Discharge 60, Trippy Shot 56 (level with the other casts, below every Call but the weakest), Poseidon's attack 72 (last of the attack boons). An exchange still needs 12 more than the boon it replaces, so none of the three is swapped in for another attack boon or cast.

## Also seen, not changed
- 212 Obols unspent at death in the median (26 deaths). Shops were on offer in 85 choices with other doors and taken in 29.
- 9.8% of the rooms are played without an attack boon, nearly all in Tartarus; with one he does 18% more damage a second.
- He enters Theseus' room with 64% of his HP in the mean, the Hydra's with 66%.

## Live check
`runtime/analysis/317/` (`extract_session.py`, `build_table.py`, `analyze_effects.py`) over the new sessions: after five further attempts with each, Trippy Shot goes back to 25 if the HP lost in Asphodel and Elysium is above the mean of 317 (52.8 and 90.2 a room), Static Discharge to 25 if damage a second is not above that of other attempts with Zeus, Poseidon's attack to 48 if it is a tenth below the other attack boons.

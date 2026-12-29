# 311: a weapon pressed during a dash ends its protection
Status: DONE (reopened 2026-12-29 on 316's evidence; built on the hold of 310; the live check is open)
Owner: Claude (lead)

## Goal
Dashes that are meant to carry him through a blow must do so.

## Finding
- live124's first attempt lost 100 of 231 HP to the rings of Hades' stones (five hits; one ring was dodged). Two of the five came 0.08 to 0.12 s after his dash had begun, right after he pressed the cast and the special (`runtime/analysis/311/{dec,fine}.py`).
- The dash's protection (`RushWeaponInvulnerable`, 0.24 s, `PlayerWeapons.sjson`) is marked `Cancelable = true`.
- Eight sessions (live115 to live121, live123; 6,695 dashes; `cancel.py`): hits 0.10 to 0.15 s after the order of a dash, without the `BloodMineBlast` hits, which came in long series in live117 whatever he did: nine or ten right after a weapon was pressed at the next decision and two without any press, though only about 22% of dashes are followed by a press so early. That the press is the cause is inferred from this and the game's data; it was not tried by itself.

- Reopened: 316 went through every hit in the Hades fights of live121, live124 and live125. Six hits came 0.11 to 0.21 s after the order of a dash, when it still protects (four rings of his stones, the ring at the change of bars, hands from an urn; 127 HP). After all six dashes a weapon had been pressed at the next or second decision; no hit so soon after a dash came without such a press.

## Change
`agent/policy/heuristic.py`: after a dash ordered while a blow was due that only a dash gets him through (`_styx_due`, `_spin_due`, `_bull_due`; `_rush_due` has it since 310) no attack, special or cast for 0.25 s after the order. Any other dash is as before: held back after every dash, presses would wait for about 35 s a session (estimated from the count of early presses) to save about two hits.

## Model
The made-up Hades fight of 281, first bar, with a dash's protection ended by a press (`runtime/analysis/311/fight.py`), HP lost a minute, main and new: 298 (16) and 270 (14) in 16 fights, 266 (13) and 274 (14) in 32 fresh ones; second bar 917 (51) and 896 (48) in 16. Rings of stones 76 and 60, then 69 and 58. Swings landed are the same (55 a minute). **So no gain in the total is shown**; the rule only does no harm there. The model fights with the sword.

## Not done
Of the other three rings one came from a stone that appeared just outside the area in which he can see one (no date, a limit of the rules), one hit at the end of a dash made for a spin, and one while his dash was spent on the blow before.

## Live check
Count every dash that crosses a ring of his stones in the fights with Hades, whether a weapon follows or not (`runtime/analysis/311/review-c/`): base 21 crossings in live119, live121, live124 and live125; 5 hits in 8 with an early weapon input, none in 13 without. Pass: at most one hit in the next 13 crossings. Revert at 4 hits in 13, or if swings landed or damage a second against Hades or against Theseus and Asterius fall by a tenth over three visits with no other cause.

## Reviews
Antigravity, of 3095edcd: merge after fixes. It counted: after 17.8% of the 225 dashes in the three fights a weapon was pressed within 0.21 s, so six of six by chance has a probability of 3e-5. In the replay five of the six dashes carry one of the flags; at live124 2221.3 the policy now does not dash at all. In the Hades fights 4 to 7% of the presses fall into the hold, an upper bound of what it costs. Fixed: a Call that is no rescue could go 0.21 s after such a dash; a dash that was never sent still held the weapons back.

Codex, of 3095edcd: merge after fixes. It found the same two gaps, already closed. Changed after it: the live check, which could have passed by construction, and a test close to the end of the hold. Its replay of seven sessions: 98 presses held back, 29 swings fewer in all; in the made-up fights no swings are lost. In three of the six hits the logged weapon went off in the same tick as the hit, and neither cast before it, so what exactly ends the protection stays open. Left for later: the same hold after dashes through the shield Shades' spin, the Hydra's and the Furies' blows.

# 218: a trial of three ways to use the sword
Status: IN PROGRESS (built, in review; trial planned for live112)
Owner: Claude (lead)
## Goal
More damage a second, and fewer gaps in which the enemies he is hitting recover and strike back.
## Context
- He lands the first swing only: one tap every 0.53 s, 20 base damage (177). The combo of 120 was merged switched off and never played; nor was the special.
- **What the gaps cost.** His swing stuns for 0.5 s (`OnHitStun`, `PlayerProjectiles.sjson`), so an enemy recovers just before each next tap. In the first three `ShadeSwordWeapon2` hits of live110 without a drawn wind-up the blow came 0.52 s after his last swing had landed: the wind-up had been cut short, but the script keeps the second swing queued (`ChainedWeapon`), and it has no wind-up of its own.
- **The special** (`SwordParry`, Nova): 50 damage to everything in an ellipse of about 446 by 213, a stun of 0.7 s, 0.3 s of charge, 14 frames of lock, ready again 0.5 s after it fires; it also resets the sword to swing 1. 177 modelled it as a replacement for 1.4 swings (+6%), not with a swing between two specials.
## The arms (base damage a second at his pace of about 0.105 s a decision, worked out from the data, not measured)
| Arm | What he does | One enemy |
| --- | --- | --- |
| `tap` | swing 1 every 0.53 s, as now | 38 |
| `combo` | swings 1 and 2 over again (45 in 0.95 s); the thrust only with Cruel Thrust, as it roots him for over half a second and deals less | 48 |
| `weave` | special, one swing, special (70 in 0.95 s) | 74, and 50 more for each further enemy in the blast |

`run_agent.py --sword-trial` takes them in turn from room to room; a retried room keeps its arm; `episodes.jsonl` names it (`sword_arm`). `--sword-combo` and `--nova-weave` switch one on throughout. Without a switch nothing changes.
## Rules
- Both new arms start only when no enemy winds up, nobody within 300 units has struck in the last 0.3 s, he has not just been hit, and he stands clear of traps, lanes and fuses. The old combo rule also refused after a shot from any distance: that blocked 16 to 28% of the frames with an enemy within 200 (live108 and live110, `openings.py`).
- A dodge always comes first and lets go of the button. A special let go before 0.3 s is lost and may start again at once.
- The combo now also starts between 200 and 240 units: swing 2 landed in 48 of 58 cases there (Flurry fights of live110, `dist2.py`), and 26% of his swings start there.
- The blast is an ellipse along the axes of the ground, not along his aim as `_nova_worthwhile` has it.
## Live check (live112, `--sword-trial`; `runtime/analysis/218/arms.py`)
By arm: damage a combat second, HP lost a combat minute, fires and hits by weapon.
- It works if in the combo rooms swing 2 lands at least 0.4 times per swing 1, and in the weave rooms the special fires and hits.
- **Turn the better arm on for good** if its damage a combat second is at least 10% higher than the taps' and HP lost a minute is no more than 10% higher, over two sessions.
- Drop an arm at 25% more HP lost a minute after two sessions, or if damage is not higher.
## Report
- Tests: `tests/test_sword_combo.py` (44), `tests/test_step_limit_rescue.py`.

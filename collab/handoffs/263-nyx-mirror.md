# 263: talk to Nyx, and Family Favourite on the Mirror's second side
Status: IN REVIEW
Owner: Claude (lead)
## Finding
- Every row of the Mirror has a second talent. The game lets a player turn a row once Nyx has granted it in a conversation (`NyxGrantsRespec`, NPCData.lua:10522-10545: one earlier talk with her and 300 Darkness collected in all). The agent only walks to characters it wants to give Nectar to, and has never spoken with her in the logs looked at. In live116 the Mirror's rows carry no `selected`, so the swap is not unlocked in slot 2.
- Every planned rank on the first side is bought; 10,624 Darkness lies idle.
- **Shorter fights are worth much.** A model that draws whole attempts room by room from the recorded health events of live109 to live116 (`runtime/analysis/263/rooms.py`, `sim.py`, `sim_scale.py`; not evidence, he fights no differently in it, and rooms he died in are cut short): share of attempts past Theseus and Asterius with the health lost in every room times 1, 0.9, 0.8 and 0.7: 0.28, 0.44, 0.64, 0.83; to the end of the longest recorded route (48 rooms, before Hades): 0.09, 0.17, 0.30, 0.48.
- **Family Favourite** (`GodEnhancementMetaUpgrade`, MetaUpgradeData.lua:380-397, Combat.lua:521): 2.5% more damage a rank for each different god in his build, two ranks, 50 and 150 Darkness. Different gods in his builds over live114 to live116 (`gods.py`, a sample a second of combat): Tartarus 1.9, Asphodel 2.8, Elysium 3.1, Styx 3.9, so about 10, 14, 15 and 19% more damage at least: the count leaves out Hermes, whom the game counts as a god here, and boons whose row on the tray names no god (Antigravity's recount: 2.2, 3.7, 4.6 and 5.0 gods, 11 to 25%). It takes the place of Privileged Status, which needs two different curses on one enemy.
- **Not taken: Stubborn Defiance** (one revival at 30% in every room for three at 50% an attempt). In the same model it gets 0.18 past Theseus and Asterius against 0.27, and 0.09 against 0.08 to the end of the route. Look again when Elysium's rooms cost less.
## The change
- `agent/macro/house.py` `talk_to`: walks to a character in the House, presses use only if the talk prompt is drawn, clicks through the dialogue, waits for the presentation to end. No gift is given.
- `scripts/run_agent.py`: in the great hall, once a visit, he goes to Nyx, until the Mirror has shown that it can be swapped.
- `mod/AgentBridge.lua`: a Mirror row that draws the swap control also gives the control's place on the screen (`swap`), as other rows give their buttons'. Read-only.
- `agent/macro/mirror.py`: with every other planned rank bought, he turns the row of Privileged Status (one click a visit, confirmed by the new row showing) and buys both ranks of Family Favourite.
## Live check
- `house.jsonl`: `talk` with status `talked` in the first visits, then a `mirror` entry with `swapped_from` and two ranks, no visit to Nyx after that (two talks at the least: other lines of hers with the same priority can come first, so allow several visits); no visit to the House longer than before by over 60 s.
- Damage a second in fights before and after (`runtime/analysis/218`'s way of counting), over two sessions: reported, no limit to pass, as the effect is the game's own.
- Revert the talk if it ends a session or leaves a screen open.
## Reviews
- **Antigravity** (Gemini Helium, on `041a0b48`): merge after fixes. (1) A press that opened no dialogue was waited out for 45 s, and tried again: 90 s in one visit. Fixed: the dialogue has 5 s to open. (2) The handoff left out Hermes and boons without a god's name on the tray, and Nyx's competing lines: corrected above. (3) The walk to her is a straight line of about 3,200 units with 10 s; his way back to the Contractor passes a corner where he already loses up to 16 s in a visit: left, watched live. (4) A prompt that does not show was not tried again: fixed. Its checks of the mod, the swap click, buying both ranks and the talk's safety found nothing.

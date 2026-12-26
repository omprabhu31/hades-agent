# 218: try the sword combo live
Status: IN PROGRESS (built, in review; trial planned for live112)
Owner: Claude (lead)
## Goal
More damage a second at the enemies he already stands beside, and fewer gaps in which they recover and strike back.
## Context
- He lands the first swing only: one tap every 0.53 s, 20 base damage (177). The combo of 120 was merged switched off and never played.
- **What the gaps cost.** In live110 three of three `ShadeSwordWeapon2` hits without a drawn wind-up came 0.52 s after his last swing had landed on that Shade. Its wind-up had been cut short, but the script keeps the second swing queued (`ChainedWeapon`, no wind-up of its own), so it struck as soon as it recovered.
- At the pace he decides (about 0.105 s): swings 1 and 2 over again 45 base damage in 0.95 s (48 a second), with the thrust 75 in 1.7 s (45), today's tap 20 in 0.53 s (38). Worked out from the weapon data, not measured.
## Changes
1. No thrust, except with Cruel Thrust (triple damage on the thrust). It roots him for over half a second and deals less.
2. The opening no longer refuses because an enemy more than 300 units away fired in the last 0.3 s. That blocked 16 to 28% of the frames with an enemy within 200 (live108 and live110, `openings.py`: open 47 to 62%). Drawn wind-ups and shots at him still stop the chain.
3. `run_agent.py --sword-combo-trial`: the combo is on in every second room; a retried room keeps its arm; `episodes.jsonl` names it (`sword_combo`). Without the switch nothing changes.
## Live check (live112, `--sword-combo-trial`)
Compare the arms by game seconds with an enemy within 200, and by room:
- it works if `SwordWeapon2` lands at least 0.4 times per first swing in the combo rooms (0.02 before);
- **turn it on for good** if sword damage a second with an enemy in reach is at least 10% higher and HP lost a combat minute is no more than 10% higher, over two sessions;
- drop it if HP lost a minute is 25% higher after two sessions, or damage is not higher.
## Report
- Tests: `tests/test_sword_combo.py` (31), `tests/test_step_limit_rescue.py`.

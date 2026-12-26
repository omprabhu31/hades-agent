# 218: the special between the swings, tried live against the taps
Status: IN PROGRESS (merged, off by default; trial from live112 on)
Owner: Claude (lead)
## Goal
More damage a second, and fewer gaps in which the enemies he is hitting recover and strike back.
## Context
- He lands the first swing only: one tap every 0.53 s, 20 base damage (177). The special was never played.
- **What the gaps cost.** His swing stuns for 0.5 s (`OnHitStun`, `PlayerProjectiles.sjson`), so an enemy recovers just before each next tap. In the first three `ShadeSwordWeapon2` hits of live110 without a drawn wind-up the blow came 0.52 s after his last swing had landed: the wind-up had been cut short, but the script keeps the second swing queued (`ChainedWeapon`), and it has no wind-up of its own.
- **The special** (`SwordParry`, Nova): 50 damage to everything in an ellipse of about 446 by 213, a stun of 0.7 s, 0.3 s of charge, 14 frames of lock, ready again 0.5 s after it fires. 177 modelled it as a replacement for 1.4 swings (+6%), not with a swing between two specials.
## The change
- `--nova-weave`: special, one swing, special: 70 base damage in 0.95 s (74 a second) against 38 a second for the taps, and 50 more for each further enemy in the blast. Worked out from the data at his pace of about 0.105 s a decision, not measured.
- It starts only when no enemy winds up or has struck in the last 0.3 s, he has not just been hit, and he stands clear of traps, lanes and fuses. A dodge always comes first and lets go of the button; a special let go before 0.3 s is lost and may start again at once. A hit, a trap, lightning or a lane that appears during the charge breaks it off.
- He taps as before with Arthur, Dash Nova, Flayed, World Splitter or Cursed Slash (`_WEAVE_TAP_TRAITS`).
- The blast is an ellipse along the axes of the ground, not along his aim as `_nova_worthwhile` has it. The rule keeps a margin: 340 by 165.
- `run_agent.py --sword-trial`: taps and the weave in turn from room to room; a retried room keeps its arm; `episodes.jsonl` names it (`sword_arm`); an odd seed starts with the weave. Without a switch nothing changes.
- Replay of 6,000 logged decisions of live110 (his moves as logged, enemies do not react): 365 swings with the taps; 186 specials fired, 30 broken off and 208 swings with the weave.
## Dropped: the sword combo of 120 (swings 1 and 2)
In the same replay 128 chains started and 6 reached swing 2; 67 broke because he steps after the first swing. It needs him to stand still. The code stays as it was, off.
## Live check (live112 on, `--sword-trial`; `runtime/analysis/218/arms.py`)
The first review showed how noisy rooms are: with no difference at all, two sessions split by turns give a standard error of about 15% for damage a combat second and 22% for HP lost a minute (`arms_null.py`, live108 and live110: 0.80, 90% 0.64 to 0.98, for damage). So:
- first the mechanism: the special fires and hits in the weave rooms, and damage a combat second rises by a third or more;
- **turn it on for good** when the 90% interval (bootstrap over rooms) of the damage ratio lies above 1.1 and the estimate of HP lost a minute is not above the taps';
- drop it if damage is not higher after two sessions, or if HP lost a minute is 1.25 times the taps' or more after three.
## Report
- Tests: `tests/test_sword_combo.py`, one each in `test_elysium_traps.py` and `test_interruption_pause.py`. With the switches off, 12,000 decisions of live110 are the same as before the change.
- **Open until played:** the push (1,500) may carry ordinary enemies 140 to 250 units off, out of reach of the next swing (reviewer's estimate); armour and bosses other than the Furies are not stunned; the lock after the blast is 0.23 s in which he cannot dash, against 0.08 s after a swing; the special gets no backstab bonus.
- Review of the final version (Antigravity): merge after fixes. Fixed and tested: the traits above, a charge carried on into a new danger, every second swing lost at 0.2 s a decision, a wider margin on the charge (0.36 s), both special rules at once, a replaced swing, the bootstrap in `arms.py`.
- Review of the final version (Codex): merge after fixes. Fixed and tested by the lead, not re-reviewed: a charge no longer holds back the dodge from the Megagorgon's shots; while the special locks him no attack, cast or dash is pressed or booked, and the way out from under a spear counts the lock; being turned to stone ends a charge; Theseus' free swing and Unstick's sidestep leave a charge alone, and a guard that moves him lets go of it; the arm follows the room itself (a pause before the first decision, or an episode cut short, no longer repeats or changes it) and interrupted episodes name theirs. Left as it is: a fuse that appears during the charge does not break it off (0.36 s at most).
- Review of a first version (Antigravity): no change to the rule on recent shots, as some follow-ups are never drawn; two arms instead of three; the noise above.

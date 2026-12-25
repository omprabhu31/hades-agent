# 213: no duo boon that takes the ranged cast away
Status: IN REVIEW
Owner: Claude (lead)
## Goal
He keeps a cast that reaches enemies across the lava.
## Evidence
- live109, first attempt: at the shop before the Fury he took Curse of Drowning (`PoseidonAresProjectileTrait`), because `rules.py` did not name it, so it had the default band (25) and won on rarity. "Your Flood Shot becomes a pulse that damages foes around you": range 0, following him, radius 500 x 0.65 = 325 by 195 units (`TraitData.lua:35275`, `PlayerProjectiles.sjson:564`).
- The policy casts at 280 to 550 units. In that attempt's Asphodel rooms with Spreaders 5 of 60 casts were followed by a loss of an enemy's bar within 1.2 s (B_Combat05: 4 of 44). With other casts in live104, live107, live108 and live109: 112 of 126 (`runtime/analysis/212/casts.py`). The pulse lasts 2.4 s; within 3 s it is 10 of 60. In B_Combat05 all three Spreaders hovered over lava throughout, out of the sword's reach, and he died there after 160 s.
- It is in no log of live096 to live108.
- Cold Embrace (`SelfLaserTrait`, "your crystal fires its beam directly at you") has the same fault by its text. Never seen in play.
## Change
`agent/macro/rules.py`: band 3 for both, under every other card. They are still taken if nothing else can be.
## Not done
If he holds one of them, the policy still casts as usual.
## Verification
`tests/test_macro_rules.py`.

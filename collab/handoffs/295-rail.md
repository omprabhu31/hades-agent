# 295: the Adamant Rail, tried live
Status: IN PROGRESS
Owner: Claude (lead); courtyard, flag and hammers: a Claude subagent on `fix/295-rail-courtyard`
## Goal
More damage a second, from farther off. A trial behind a flag; without it nothing changes.
## Finding
- live116 to live121, damage he deals a second: 41 HP lost a minute at 60 damage a second in Asphodel's rooms and 74 a minute at 127 in Elysium's; see `runtime/analysis/regions.py` for all regions.
- `runtime/analysis/295/budget.py live120`: he presses the sword's first swing 30 to 55 times a minute, and an enemy is in its reach for 36 to 58% of the fight. The rest goes to walking and dodging, not to idling (`295/stands.py`: about 165 s of 6,300 without live121's one stall).
- The special (218) and the combo (120) were tried and did not pay.
- The Rail (`GunWeapon`, unlocked since live110s): 10 damage a round, a round every 0.1 s and a little, 12 rounds, homing on whoever is nearest his aim within 710; reload 0.2 + 0.75 s, once the trigger is let go with none left. Its special (`GunGrenadeToss`) is a bomb of 60 damage, 400 by 240 wide, thrown up to 600 far, every 1.5 s, and stuns for 0.7 s. He can dash out of firing at any time. No round goes through walls, or a second enemy.

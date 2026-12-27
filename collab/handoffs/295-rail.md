# 295: the Adamant Rail, tried live
Status: IN PROGRESS
Owner: Claude (lead); courtyard, flag and hammers: a Claude subagent on `fix/295-rail-courtyard`
## Goal
More damage a second, from farther off. A trial behind a flag; without it nothing changes.
## Finding
- live116 to live121 (`runtime/analysis/regions.py`, without bosses and mini-bosses): he deals 41 damage a second in Tartarus and loses 21 HP a minute, 60 and 34 in Asphodel, 127 and 74 in Elysium, 144 and 29 in the Temple. Slow fights make every loss longer.
- `runtime/analysis/295/budget.py live120`: he presses the sword's first swing 30 to 55 times a minute, and an enemy is in its reach for 36 to 58% of the fight. The rest goes to walking and dodging, not to idling (`295/stands.py`: about 165 s of 6,300 without live121's one stall).
- The special (218) and the combo (120) were tried and did not pay.
- The Rail (`GunWeapon`, unlocked by 26 December): 10 damage a round, a round every 0.1 s and a little, 12 rounds, homing on whoever is nearest his aim within 710; reload 0.2 + 0.75 s, once the trigger is let go with none left. Its special (`GunGrenadeToss`) is a bomb of 60 damage, 400 by 240 wide, thrown up to 600 far, every 1.5 s, and stuns for 0.7 s. He can dash out of firing at any time. No round goes through walls, or a second enemy.
## Changes
- `mod/AgentBridge.lua`: `hero.gunAmmo`, the rounds left, read as the cast's are, only while the game draws them beside him (`ScreenAnchors.GunUI`).
- `agent/policy/rail.py` and `HeuristicPolicy._rail_press`: with the Rail in hand (`hero.weapon`) he shoots from where he stands at whoever is in the picture, within 640, not behind a wall and not behind a shield turned to him; every dodge has its turn before that. He holds the trigger while there are rounds and lets go when there are none; meanwhile he casts or backs off from whoever is nearer than 330. A bomb every 1.6 s, one of eight ways, about 300 off, where it reaches most. With nobody to shoot at he walks as with the sword. For a Witch's bolts he breaks off at once.
- `agent/macro/weapons.py`, `agent/macro/rules.py`, `scripts/run_agent.py`: `--weapon GunWeapon`: that pedestal instead of the sword's, the sword if it cannot be had; the Rail's hammers, special boons below a first attack boon.
- With the sword in hand nothing changes.
## Model
`runtime/analysis/295/model.py` (294's fight against elite Witches, a poor match for a weapon that roots him), 12 seeds, a round every 0.17 s: eight Witches 69 s and 73 HP (SE 6) with the sword, 57 s and 104 HP (11) with the Rail; four Witches 31 s and 25 HP (4), 24 s and 34 HP (5). So no promise: faster by a fifth, and more HP lost to shots.
## Not known before a live session
How fast it really fires with the trigger held, where a bomb aimed with the mouse lands, whether the mod's count matches the drawn one, the pedestal.
## Live check
A short session with `--weapon GunWeapon` (about 20 rooms). First the mechanism: rounds a magazine, hits a round, bombs that hit. Then, by region, damage a second and HP lost a minute against live116 to live121 with the sword (the figures under Finding). Go on with it only if he deals at least a quarter more damage a second at no more HP a minute.
## Reviews
Full suite on the joined branch before review: 5,498 passed, 10 skipped, 1 xfailed; pyflakes clean.

**Antigravity (both halves, at `36ef9556`): merge after fixes.** Without the flag nothing changes, and the next session takes the sword again. Fixed by the lead, each with a test unless said otherwise:
- Without the drawn count, every bomb and every pause gave him a full magazine on the clock, so he never let go to reload. The clock now adds up the firing.
- Triple Bomb was ranked third, yet with one bomb every 1.6 s its two extra bombs are never thrown. It is now last among the hammers he takes.
- A Rail pedestal whose prompt cannot be read yet counted as closed. Only a locked or absent one does now; the unread one gets the 45 s.
- `--nova-weave` with the Rail took the bomb for the sword's special (no test: nothing runs the two together).
- The special boons' band is level with the two weakest Calls, not below them; the comment said otherwise. Casts reach 56, so it stays at 57.
Left: Rocket Bomb flies straight and bursts on the first foe, which `bomb_covers` does not know; right after a hit from close by, the sword's rules choose the press; the courtyard's 45 s can run to about 75 s, because the clock is read between tries.

**Grok (fighting half, at `36ef9556`): merge after fixes.** With the sword, 16,000 logged decisions of live120 and live121 replay the same as on main. Its findings:
- The clock without the drawn count, as above: fixed.
- "The immortal Hydra head is shot when it is alone": not a fault. `HydraHeadImmortal*` is the main head, which has to be killed; it takes no damage only while side heads live, and `_hydra_goals` drops it from the targets for that time.
- Bosses in a phase without damage (Theseus during his god's call) are shot at, as the sword swings at them: left.
- Where a bomb lands, and whether standing to shoot pays, are for the live check. A Call waits until he lets go of the trigger: left.
The fixes were tested, not reviewed again.

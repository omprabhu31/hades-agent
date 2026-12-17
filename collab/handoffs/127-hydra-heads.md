# 127: the Bone Hydra, side heads first
Status: IN PROGRESS
Owner: Claude (lead)
## Goal
The hero kills the Hydra's side heads while the main head is shielded, then goes back to the main head.
## Context
First Hydra fight of any recorded run: live082b, B_Boss01, depth 24, lost. The main head stayed at 66% from 14 s to the end (about 95 s): at 66% and 33% it summons side heads and takes no damage, under a drawn dome, until they are dead (`EnemyData.lua`, `HydraHeadImmortal` AIStages, `NewVulnerability`). The target rule for boss rooms kept the sword on it. The hero took 359 HP: main head darts 126, slams 112, lunges 16; Lavamaker spit 84; Slammer 21.
## Scope
`agent/policy/heuristic.py` (`_hydra_goals`), `tests/test_hydra.py`. Based on 125.
## Acceptance criteria
- Simulator, eight recorded positions with side heads alive: an attack on a side head within 2 s (main: none in 120 s).
- Live: the main head's health moves again after 66%.
## Open
Dodging the main head's darts and slams, and the Lavamaker's spit, is not handled specially. The slam's wind-up is an idle pose (note at `_LUNGE_REACH`).
## Report
Simulator 0 of 8 -> 8 of 8 (0.6 to 1.8 s). Review (fresh Claude session): blocked because the dash after a hit no longer saw the main head beside the hero; fixed with a test, and the combo check now sees every head. Notes left open: casts can still aim through the main head, and the dodge's own swing can still hit it. Not yet run live; a second reviewer is pending.

# 231: round Theseus' shield to his back
Status: IN PROGRESS (in review)
Owner: Claude (lead)
## Goal
Damage to Theseus once Asterius is dead. The agent must win that second half of the fight to beat the game, and it swings at his shield, where nothing gets through.
## Context
- His shield covers 140 degrees in front of him (`InvulnerableCoverage`, Enemies data) and is always up. Logged damage a second by the angle off his facing (`runtime/analysis/229/back.py`, live086): 37 within 30 degrees, about 238 from 120 degrees on.
- After a throw or a spin he does not turn for 1.2 to 2.7 s. While he winds up a throw he turns with the hero.
- `WeaponData.lua`: he takes the throw only from 200 units on (`MinPlayerDistance`) and the spin only up to 600. Whoever fights him close by gets spins, which 229 dodges.
- Theseus was never alone in the recorded fights: Asterius (he fights him first) was alive at every death. So no recording tests the walk.
## The change (`agent/policy/heuristic.py`)
- `_shield_off`: how far off the middle of the shield the hero stands, from his place and facing while in view.
- `_round_the_shield` (his room, Theseus the target): within 75 degrees of the middle the hero does not swing but walks round him at 140 units, by the nearer side, 50 degrees at a time, or the other side if the nearer is blocked. All dodges go first.
- If he aims a spear from under 450 units, the hero backs off for the first second of the aim; after that the walk across the line (228) takes over.
- `_stadium_opportunistic_swing` (Asterius the target): no swing at Theseus from in front of the shield.
## Checks
- **Model** (`runtime/analysis/231/sim.py`: Theseus alone, open floor, no god's aid, 40 a swing past the shield; not evidence), 150 s a fight: damage a second 5 to 37, HP lost 38 to 4. With a decision every 0.15 s: 0 to 29, and 45 to 30. With both bosses (`229/sim.py`) no change: 150 HP a fight, before 155.
- **Replay** (`231/rep.py`, live086 and live101, Asterius alive): swings from in front of the shield 13 to 5.
- Tests: `tests/test_theseus_back.py`. Suite in three parts: 1,476 passed; 1,276 passed, 10 skipped, 1 xfailed; 1,297 passed; pyflakes clean.
- Not modelled: he gets faster after Asterius' death, calls a god at half health, and the arena has pillars.
## Live check (`229/back.py LIVE`)
Only fights with Asterius dead count. Pass: over 60 s of them, at least 60% of the swings from past the shield. Revert if he loses more than 4 HP a second there or deals under 15 a second.

# 231: round Theseus' shield to his back
Status: DONE (merged; live check open)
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
- `_round_the_shield` (his room, Theseus the target and within 350): within 75 degrees of the middle the hero does not swing but walks round him at 140 units until 100 degrees off, by the nearer side; he changes sides only if the way is blocked. All dodges go first, also the dash after a hit from close by, and a special on its way is not cut off. After 3 s without getting past the shield the ordinary fight takes over for 3 s, then he tries again. His room has no map, so a heading that did not move him is left out until he is 60 units further.
- While he aims a spear (up to 600 away), the hero makes room (he ends up about 400 to 500 units away) and keeps moving one way round him; from 1.0 s on only across the line, until the walk of 228 takes over.
- `_stadium_opportunistic_swing` (Asterius the target): no swing at Theseus from in front of the shield, or with his facing unknown.
## Checks
- **He seldom turns** (`231/turn.py`, four sessions): within 350 units and with the hero over 30 degrees off his facing, he was not turning in 49 of 58 frames while idle or walking and in 146 of 156 after an attack. When he does, it is a snap.
- **Model** (`runtime/analysis/231/sim.py`: Theseus alone, open floor, no god's aid, 40 a swing past the shield; not evidence), 150 s a fight: damage a second 5 to 36, HP lost 34 to 2. With a decision every 0.15 s: 0 to 27, and 45 to 28 (before the last fixes).
- **Replay** (`231/rep.py`, live086 and live101, Asterius alive): swings from in front of the shield 13 to 5 (first version; live101 the same after the rework).
- Tests: `tests/test_theseus_back.py` (nine single faults put in on purpose each fail one). Suite in three parts, with 233: 1,495 passed; 1,382 passed, 10 skipped, 1 xfailed; 1,209 passed; pyflakes clean.
- Not modelled: he gets faster after Asterius' death, calls a god at half health, and the arena has pillars.
## Review of the first version (Antigravity; Claude for Codex: both merge after fixes)
- Taken: pacing across the 450-unit line and a walk back in between 1.0 and 1.15 s of the aim; the chosen side was forgotten when the nearer one was blocked; the dash after a close hit and a special being charged were cut off; no limit if he turns with the hero; the walk ended right at the shield's edge; no planning from far away; the side is forgotten with the room; unknown facing.
- Not taken: while Asterius is out of view he still counts as alive, because both bosses' health bars are on screen all the time.
## Re-check of the rework (Antigravity; Claude for Codex: both merge after fixes)
Taken and tested, not re-reviewed: once he had given up he might never try again; an unmapped pillar held him; a special on its way and the dash after a close hit now also go first while he aims; no turning back at the 600-unit line; tests for faults that slipped through. Known: from 1.0 s of the aim on he can drift in to somewhat over 300.
## Live check (`229/back.py LIVE`)
Only fights with Asterius dead count. Pass: over 60 s of them, at least 60% of the swings from past the shield. Revert if he loses more than 4 HP a second there or deals under 15 a second.

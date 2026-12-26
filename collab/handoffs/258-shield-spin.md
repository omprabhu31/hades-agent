# 258: the elite shield Shades' spin
Status: OPEN
Owner: Codex
## Goal
He no longer walks, casts or dashes back into the spin that follows an elite shield Shade's punch.
## Finding
Shield Shades cost 354 HP in live115, more than any other enemy in Elysium. One blow does most of it: `ShadeShieldSpin`, 319 of 494 HP in live113 to live115 (`runtime/analysis/258/shield.py`, with his inputs before every hit). He walks out of the drawn punch in time, then comes back in, because nothing is drawn that the policy takes for a danger.
## Facts
- Only `ShadeShieldUnitElite` does it. `WeaponData.lua`: `ShadeShieldMeleeElite` always chains into `ShadeShieldSpin`. The punch has the pose `ShadeShield_AttackCharge` for 0.55 s, turning to the hero, then lunges. The spin has the same pose again for 0.05 s only.
- The spin (`EnemyProjectiles.sjson`): follows the Shade, blows 0.1 and 0.2 s after its launch, `DamageRadius` 350 with scale 1.1 across and 0.7 up and down, so an ellipse of 385 by 245 half axes; 11 HP each.
- Measured in live110 to live115 (`runtime/analysis/258/spins.py`, `-v` for each one): 45 spins with him within 900, 20 hit, 38 blows. The spin's launch comes 0.246 to 0.280 s after the punch's (median 0.257); the lunge is 266 units in the median, 283 at most, shorter against a wall or the hero; the blows hit 0.30 to 0.48 s after the punch's launch. Every spin that hit had him inside the ellipse at one of the blows, none outside; 4 were inside without a hit.
- After the spin the Shade stands for about 1.8 s: that is the time to hit it.
- Theseus' spin was the same mistake: `_spin_zones` and `collab/handoffs/229-theseus-spin.md`. Several of these Shades can attack at once, so the state is per enemy.
## Rules
- Hard rule 5: pose, place, facing and launch only while the Shade is in view (`self._cue_view`, as in 229 and 242). Out of view, only what follows from what he saw. A wind-up that was broken off has no spin (the Shade is stunned or dead); a shield Shade that is not elite has none either.
- What counts is not to be inside at a blow. He may fight on at the edge and go in at once after the second blow. A dash through the blows is fine if its protection covers them; otherwise the walk out comes first and the dash is kept for a blow that would still hit.
- Pits, walls, lava and other dangers keep their guards. Other enemies' attacks must not get worse: no ordering that lets this one win over a blow that comes sooner.
## Scope
`agent/policy/heuristic.py`, a new test file `tests/test_shield_spin.py`, this handoff's report. Nothing else.
## Acceptance
- A model of the fight with one, two and three elites, decisions every 0.105 and 0.15 s, like `runtime/analysis/242/sim.py` (yours in `runtime/analysis/258/`): hits a fight and length of the fight, before and after. Fights no more than a quarter longer.
- Replay of live114 and live115 against main (as `runtime/analysis/257/replay.py`): how many decisions differ and in which rooms; for the recorded spins that hit, what he does now from the punch to the second blow, and how many of these steps still lead in.
- Tests: one elite, two at once, one that leaves the picture after the punch, a wind-up broken off, a plain shield Shade, a wall that stops the lunge, slow decisions.
- `python -m pytest -q tests` and `python -m pyflakes scripts agent` clean.
## Live check
20 spins with him within 900 (`runtime/analysis/258/spins.py`, base 20 of 45 hit): pass at 0.15 or less, revert at 0.40, or if fights with them get longer by a quarter.
## Report

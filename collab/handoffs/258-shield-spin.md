# 258: the elite shield Shades' spin
Status: DONE (Codex and lead; Antigravity and Grok: merge after fixes, done below; live check open)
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

Implemented on `codex/258` at `049b923769493d3a8b0206d3de56500dd16e3b6f`. The policy keeps a separate clock and last seen position for each elite. A visible punch starts the spin prediction, a visible spin launch corrects its clock, and a stopped lunge moves the predicted centre back. A broken-off wind-up is dropped. When the Shade goes out of the picture after the punch, the policy finishes the prediction from the last visible sample. The shorter spin pose alone cannot start a new chain.

He can swing early in the punch's wind-up and walks out where there is time. If a blow would still land, the policy uses the dash's protection window to judge whether a landing is safe. It prefers a safe landing within sword range. The walk guard lets an approach reach the ellipse after its blow has passed. Existing wind-up, ballista and released-attack responses get first choice. Spin responses use the shared terrain, trap and landing checks.

### Model

With `PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1` and the `hades` environment interpreter, ran `python runtime/analysis/258/sim_258.py`. Main was `dcd49fa3ce8ecc140a8ee0b3b23b422a3f8301a0`. The model ran 60 seeded fights per condition and version. Values are means per fight, main to branch.

| Elites | Decision (s) | Punch hits | Spin hits | Fight time (s) | Time change |
|---|---:|---:|---:|---:|---:|
| 1 | 0.105 | 0.20 to 0.02 | 2.00 to 0.77 | 2.71 to 3.05 | +12.51% |
| 1 | 0.150 | 0.10 to 0.03 | 2.07 to 0.75 | 3.59 to 3.78 | +5.15% |
| 2 | 0.105 | 0.43 to 0.17 | 3.37 to 2.25 | 4.84 to 5.66 | +17.01% |
| 2 | 0.150 | 0.53 to 0.23 | 4.78 to 2.35 | 6.31 to 7.36 | +16.69% |
| 3 | 0.105 | 0.73 to 0.45 | 6.28 to 3.78 | 6.81 to 8.34 | +22.57% |
| 3 | 0.150 | 0.87 to 0.63 | 9.38 to 5.02 | 8.86 to 10.95 | +23.53% |

All model fights ended with zero survivors. All six configurations took longer, within the quarter limit. The model uses open floor, simplified attacks and a fixed input delay. It leaves wall collisions, other enemies and hit reactions to the live check. There were still on average 5.02 spin blows per fight against three elites at the slower decision cadence.

### Recorded replay

Ran `python runtime/analysis/258/replay_258.py live114 live115` with the same settings, using the recorded observations and applied-input feedback for both policies. All changes were in Elysium. The per-decision trace is in `runtime/analysis/258/replay_258_verified.txt`.

| Recording | Changed decisions | Rooms and depth with changed decisions |
|---|---:|---|
| live114 | 118 of 34,920 | C_Combat06 (30), 19. C_MiniBoss02 (31), 24. C_MiniBoss02 (32), 50. C_Combat14 (34), 25. |
| live115 | 262 of 38,441 | C_Combat01 (31), 130. C_Combat12 (31), 29. C_Combat10 (33), 103. |

Damage records matched 6 spins and 7 blows in live114, and 14 spins and 24 blows in live115, with zero unmatched blows. From each matched punch to its second spin blow, there were 25 decision samples in live114 and 58 in live115. The replay labels a heading as leading in if its nominal step moves deeper inside the observed strike ellipse. It uses the recorded position at each decision, so the counts describe chosen actions on the old path.

| Decision in a hit window | live114 main to branch | live115 main to branch |
|---|---:|---:|
| Leads in | 11 to 5 | 21 to 4 |
| Leads out | 6 to 8 | 9 to 26 |
| Dash timing covers the remaining blows | 1 to 1 | 3 to 8 |
| Roots inside | 2 to 0 | 10 to 1 |
| Holds inside | 2 to 4 | 4 to 3 |
| Roots or holds outside, or moves clear of the ellipse | 3 to 7 | 11 to 16 |

The branch held inside on seven samples where the main total was six. The fixed-path replay cannot measure whether those holds, the nine inward decisions or the selected dashes would take damage on the new path.

### Tests

- `python -m pytest -q -p no:cacheprovider tests/test_shield_spin.py` passed all 9 tests. Coverage includes one and two elites, loss of sight after a punch, a broken-off wind-up, a plain Shade, a stopped lunge, slow decisions, a late sighting of the short pose and an earlier ballista bolt.
- `python -m pytest -q -p no:cacheprovider` over the four successive sorted test file groups passed 1,251, 911, 1,709 and 969 tests. The totals were 4,840 passed, 32 skipped and 1 xfailed. A full `--collect-only` run found the same 4,873 cases.
- `python -m pyflakes scripts agent` and `git diff --check` passed.
- The 20-spin live check and independent reviews are open. The local `runtime` link supplies the room maps and recordings for offline replay and was kept out of the commit.

## After Antigravity's review of 444f96ec (lead)

- **The chain was lost between pose and launch** (4 of 44 spins in live114 and live115, among them live114 5836.20 with two blows): for one observation the Shade shows neither. The chain now waits up to 0.25 s for the launch. The reviewer's `audit.py` finds 43 of 44 spins, the time within 0.01 s; the other began out of view. Five predicted spins did not come.
- **A pose held longer** than usual had its punch taken for the spin: fixed (the missed punch must have come after the last sight of the pose).
- **Another attack soon after a broken-off punch** was taken for the punch: a launch now counts only from 0.47 s into the pose.
- **A crash, found while fixing:** a drawn shot whose lane mattered during a tracked spin raised a TypeError (`replan` given twice). Fixed in `evade`; test added.
- Ranged dangers and spins are now looked at together in the last pass. No case was found in which that changes a step (`both_dangers.py`, 540 decisions).
- **The dash went on the punch.** In 60 model fights with one elite it was spent at every spin blow. He turns with the hero until the punch, so a step aside gains nothing: now he walks straight away from him, swings during the pose only in its first 0.2 s and only with a swing ready, and dashes from the punch only when it is near (0.45 s into the pose) and he is still within 280.

Model (`sim_258.py`, 60 fights each; punch hits, spin hits, seconds):

| Elites | Decision (s) | main | Codex's version | now |
|---|---|---|---|---|
| 1 | 0.105 | 0.20, 2.00, 2.71 | 0.02, 0.77, 3.05 | 0.03, 0.13, 3.20 |
| 1 | 0.150 | 0.10, 2.07, 3.59 | 0.03, 0.75, 3.78 | 0.07, 0.10, 3.89 |
| 2 | 0.105 | 0.43, 3.37, 4.84 | 0.17, 2.25, 5.66 | 0.12, 1.20, 5.76 |
| 2 | 0.150 | 0.53, 4.78, 6.31 | 0.23, 2.35, 7.36 | 0.25, 1.18, 7.15 |
| 3 | 0.105 | 0.73, 6.28, 6.81 | 0.45, 3.78, 8.34 | 0.30, 2.12, 7.87 |
| 3 | 0.150 | 0.87, 9.38, 8.86 | 0.63, 5.02, 10.95 | 0.62, 2.42, 10.00 |

Suite: 1,695; 1,625; 1,548 passed (10 skipped, 1 xfailed); pyflakes clean.

## After Grok's review of 088e2b71 (lead; tested, not re-reviewed)

- **A wall in the way out** (live114 26691): he counted on walking out of the ellipse and stood still. Now he dashes through the blow. The window for the dash also begins a little earlier, because a decision could fall just before it.
- **Casts in the punch's reach** (live114 26675): the first 0.2 s of the pose are his only for a swing within his reach.
- **A pose left over from the attack** started a new chain: a pose that begins within 1.5 s of a spin's launch is ignored, in which time he hits the Shade. The soonest real one began 2.4 s after a spin (live114, live115). Predicted spins that did not come: 3, before 5.
- **Tests:** taking out any one of the nine rules named in the reviews now fails a test.
- Not taken: the walk out of the punch does not ask the map about walls. No wind-up reflex does; a failed walk is left out on the next try.
- **Slow decisions** (0.2 s; main, now): one elite 2.53 to 0.10 spin hits and 4.35 to 5.38 s (+24%), two 6.27 to 1.98 and 7.77 to 9.46 s, three 12.47 to 3.70 and 10.89 to 12.79 s.

| Elites | Decision (s) | main: punch, spin, seconds | merged |
|---|---|---|---|
| 1 | 0.105 | 0.20, 2.00, 2.71 | 0.03, 0.13, 3.23 |
| 1 | 0.150 | 0.10, 2.07, 3.59 | 0.08, 0.12, 3.95 |
| 2 | 0.105 | 0.43, 3.37, 4.84 | 0.10, 0.95, 5.73 |
| 2 | 0.150 | 0.53, 4.78, 6.31 | 0.23, 1.03, 7.26 |
| 3 | 0.105 | 0.73, 6.28, 6.81 | 0.17, 1.98, 7.93 |
| 3 | 0.150 | 0.87, 9.38, 8.86 | 0.52, 2.33, 10.38 |

Replay against main: 117 of 34,920 decisions (live114) and 315 of 38,441 (live115) differ, all in the seven visits with an elite shield Shade. Suite: 1,695; 1,630; 1,548 passed (10 skipped, 1 xfailed); pyflakes clean.

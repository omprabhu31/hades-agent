# 274: out from under Theseus' Wrath
Status: IN REVIEW
Owner: Claude (lead)

## Goal
In his second phase Theseus calls on a god, whose strikes land where the hero stands. The agent keeps moving through them and swings only when that costs nothing.

## Context
- Loss to it in live114 to live117: 60, 0, 40 and 109 HP. In live117 nine hits (81 HP) landed while the agent stood swinging at Asterius, and ended that attempt.
- The spell (`WeaponData.lua`, `Theseus*UpgradeWrath`): the pose `Theseus_WrathStart` for 0.3 to 0.5 s, then 30 strikes at the hero's place, 0.15 s apart. Each leaves a mark on the ground and bursts there 0.75 s later, 250 by 150 (`EnemyProjectiles.sjson`). Played over the four recorded spells this gives all 17 hits that were fitted (`runtime/analysis/274/fit.py`).
- Demeter's and Dionysus' versions lie elsewhere (slots round the hero, random places) and burst after 1.5 s. The rule does not model them; a hero on the move is no worse off.

## What it does
- `agent/policy/wrath.py`: starts with the pose, if CueView lets it through. In the deadliest spell Theseus stood 1,056 by 626 from the picture's centre, outside the box for poses. For that case the second of two equal losses of the hero's own health within 0.35 s starts it. Both are on the screen. The marks are worked out from the hero's own trail.
- `_out_of_wrath` in `heuristic.py`, after everything else has chosen: keep the meant action if it costs no strike in the next 1.3 s; else the heading (with a second leg) that costs least; a dash only if it saves two strikes.

## Scope
`agent/policy/wrath.py`, `agent/policy/heuristic.py`, `tests/test_theseus_wrath.py`.

## Report
Model (`runtime/analysis/274/sim.py`, the whole policy, closed loop, on the real map; 20 spells each; HP lost per spell, swings landed). A hit stuns for 0.1 s in the model, which is harsher than the game seems to be: the recorded spells cost 28 to 81 HP.

| Theseus | before | after |
| --- | --- | --- |
| near | 275.5 (4.8 swings) | 27.5 (5.0) |
| far, pose out of view | 280.0 (4.7) | 38.5 (5.2) |
| near, strikes 0.13 s apart | 275.5 (4.8) | 16.0 (5.0) |
| far, strikes 0.13 s apart | 281.0 (4.7) | 27.5 (5.3) |

Replay (`runtime/analysis/274/wreplay.py`) of the recorded stadium fights: on for each of the four spells, and once more in live117 (1949 to 1954 s) without one. The check took 3 to 5 ms at the median and at most 15 ms, in those seconds only.

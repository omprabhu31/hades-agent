# 274: out from under Theseus' Wrath
Status: DONE
Owner: Claude (lead)

## Goal
In his second phase Theseus calls on a god, whose strikes land where the hero stands. The agent keeps moving through them and swings only when that costs nothing.

## Context
- Loss to it in live114 to live117: 60, 0, 40 and 109 HP. In live117 nine hits (81 HP) landed while the agent stood swinging at Asterius, and ended that attempt.
- The spell (`WeaponData.lua`, `Theseus*UpgradeWrath`): the pose `Theseus_WrathStart` for 0.3 to 0.5 s, then 30 strikes at the hero's place, 0.15 s apart. Each leaves a mark on the ground and bursts there 0.75 s later, 250 by 150 (`EnemyProjectiles.sjson`). Played over the four recorded spells this gives all 17 hits that were fitted (`runtime/analysis/274/fit.py`).
- Not modelled, because the policy is not told which god it is: Zeus strikes at random places within 700 units, Dionysus within 650 (burst after 1.5 s), Demeter in slots round the hero (1.5 s), Artemis where he stands but after 1.0 s. There he moves on for the length of the spell without need, and is no easier to hit for it.

## What it does
- `agent/policy/wrath.py`: starts with the pose, if CueView lets it through. In the deadliest spell Theseus stood 1,056 by 626 from the picture's centre, outside the box for poses. For that case, with Theseus out of view, the second of two equal losses of the hero's own health within 0.35 s starts it. Both are on the screen. The marks are worked out from the hero's own trail.
- `_out_of_wrath` in `heuristic.py`, after everything else has chosen: keep the meant action if it costs no strike in the next 1.3 s; else the heading (with a second leg) that costs least; a dash only if it saves two strikes.

## Scope
`agent/policy/wrath.py`, `agent/policy/heuristic.py`, `tests/test_theseus_wrath.py`.

## Report
Model (`runtime/analysis/274/sim.py`, the whole policy, closed loop, on the real map; 20 spells each; HP lost per spell, swings landed). A hit stuns for 0.1 s in the model, which is harsher than the game seems to be: the recorded spells cost 28 to 81 HP.

| Theseus | before | after |
| --- | --- | --- |
| near | 275.5 (4.8 swings) | 0.0 (3.5) |
| far, pose out of view | 280.0 (4.7) | 9.5 (3.8) |
| near, strikes 0.13 s apart | 275.5 (4.8) | 0.0 (3.4) |
| far, strikes 0.13 s apart | 281.0 (4.7) | 11.0 (3.8) |

Replay (`runtime/analysis/274/wreplay.py`) of the recorded stadium fights: on for each of the four spells and at no other time (before the reviews also in live117 at 1949 s, by two hits of his spin). The check took 3 to 5 ms at the median and at most 15 ms, in those seconds only.

## Reviews
Grok, on `5f35b186` (with 275): merge after fixes.

- Fixed: two hits of Theseus' spin (17 and 17 HP, live117) started the spell. Losses of health count only while he is out of view; in view the pose is what tells.
- Fixed: a loss before a heal, a Death Defiance or a hidden bar is forgotten.
- Fixed: while the dodge changes what he does, no Call is made.
- Fixed: a walk out of another attack goes on unless it costs three strikes of Wrath (two bombs); before, two.
- Fixed: the scripts `274/sim.py` and `274/wreplay.py` after the renaming of the dodge.
- Written down: the gods whose strikes lie elsewhere (above).
- Not changed: the way after a dash is counted (the best leg from the landing on). The Pest's place at the first sight of a throw, at most 0.45 s late, moves the time by a few hundredths of a second.

Claude (Opus 5.6, a session of its own; Antigravity was out of usage), on `80d72377`: merge after fixes.

- Fixed: the health came from the hero's row, which keeps its number while the bar is hidden (hard rule 5). It now comes from the HUD as drawn.
- Fixed: with Theseus out of view, two of the last marks of a spell could start it again.
- Fixed: a new way was not checked against the axe, spear, ram and spin zones. One that leads into them now weighs three strikes more (two bombs).
- Fixed: a swing was taken to hold him 0.35 s; with the time to the press it is 0.40 s, and 0.42 s is assumed now. In the model that takes the loss from 27.5 and 38.5 HP to 0.0 and 9.5, for 1.5 swings a spell. Not checked against recorded swings.
- Open: a stand chosen for a Snakestone's fan can give way to a bomb without the beams being counted.

The table shows the final code. The last fixes were tested, not reviewed again.

# 281: Hades' first fight: the rings of his stones, the combo, his early strikes
Status: DONE (reviewed by Grok and Codex, merged; the live check is open)
Owner: Claude (lead)

## Goal
Lose less health to Hades. His first fight (live119, depth 56) was lost with Hades at 16% of the first of two bars.

## What live119 showed (627 HP lost in about 185 s)
Skulls 196 HP (6 hits), stones' rings 181 (10), spins 108 (3), Chariots he called 91, the combo's thrusts 51 (2). The rules of 237
came from the game's data alone. Measured now, from the bridge log:

| what | 237 had | live119 |
|---|---|---|
| second skull of the combo after the first | 0.23 s | 0.60 s |
| a stone's ring hits | on its front | 9 to 122 units ahead of its front (ten hits) |
| a skull hits | from 70 units | from about 120 units (inferred from the times of six hits, not seen) |
| stones | one a cast | one for each skull: 23 skulls, 23 stones; the ring 5.1 s after the stone appears |
| his pose ends early | the attack is broken off | he struck on time all the same (2 of about 47) |

Of the stones he had not seen appear, those last seen at 0.01 to 0.34 of their health had been destroyed, and so had two at 0.66 and 0.84. Health
alone does not tell, so for a stone he saw appear the time does: gone early, it was destroyed.

## The rules
- **A dash is played against the ring** (`_StoneRing`). The ring (875 a second) outruns every walk. A dash protects from 0.05 to 0.29 s after
  its decision; one that runs ahead of the ring is caught when it ends, one across its way almost never fits, one to meet it works from
  about 0.45 to 0.06 s before the ring's first contact. For each heading with open floor the dash is played; he dashes at the first decision
  after which the choice does not get better.
- **A stone he saw appear has a known end.** The ring is expected 5.1 s later, and he is off the stone (300 units, half as far up and down)
  0.7 s before. Beside a stone no dash works. One first seen when it came into the picture has no date.
- **Stones are seen anywhere in the picture** (`CueView.drawn`: 100 inside every picture that may be the current one), not only in the box for
  cues: a stone is a thing lying there with a health bar, no pose has to be read. Whether it still lies there is asked only where it would show.
- A stone he saw appear and that goes more than 0.4 s early was destroyed. One he first saw later leaves a ring only if it vanishes before his
  eyes with more than half its health.
- **He holds himself ready** (begins no swing) while the dash that gets him through is 0.3 s away. The same when no dash gets him through this ring and
  his next one is that close: he then has it for what comes behind the ring. The model asked for this: 30 s of casts cost 323, 361 and
  446 HP with it and 388, 431 and 561 without (three sets of 24 fights); combos are unchanged.
- The combo's second skull is looked for 0.45 to 0.75 s after the first, and each keeps its own launch.
- Hades' attack stays expected when his pose ends early.
- A skull reaches him 120 units before its place, sooner if he walks to meet it.

## Scope
`agent/policy/styx.py`, `agent/policy/heuristic.py` (`_StoneRing`, `_styx_threats`, one line in `_evade_ranged`), `agent/env/camera_view.py`
(`drawn`), `tests/offline_hades_fight.py` (the model, corrected to the table above), tests.

## Evidence
Made-up fights with the corrected model, 24 of 170 s for each cell (`runtime/analysis/281/fight.py`), HP lost a minute, seeds 0-23 / 24-47:

| | main | 281 |
|---|---|---|
| first bar | 561 / 577 | 465 / 484 |
| of it stones' rings | 97 / 93 | 63 / 53 |
| combo thrusts | 58 / 58 | 20 / 15 |
| beams | 160 / 159 | 158 / 180 |
| skulls | 55 / 68 | 53 / 52 |
| second bar | 1101 / 1014 | 901 / 985 |
| swings landed a minute, first bar | 53.9 / 54.0 | 54.1 / 53.0 |

The second bar's gain is uncertain (18% and 3%). The first tables of this handoff (697 to 426) let his pose end early in one attack of ten; live119 had 2 in about
47, so the model now has 4%, which is easier on main. The model is ours: it shows that the rules fit the measured timings, not what the next
fight costs. The ring hits left are mostly rings of stones whose burst he did not see, and rings that come while the dash is spent.

Open-loop replay of live119's fight (`281/replay.py`; his recorded places, so what follows a dash is not shown): a dash is now called
for because of a ring before 7 of the 10 rings that hit and ordered before 6 (it was spent for the other); the last two came from stones never seen well
inside the picture. Most of these dashes come 0.3 to 0.66 s before the recorded hit, to meet the ring, so the replay can't show that they work.

## Reviews
Grok and Codex, both of `665061c3`, both "merge after fixes". Taken: only stones that show now count, at their own place; a vanishing stone needs
a look at its place the moment before; early gone means destroyed; two rings are looked at together; the last decision at which a dash still
works is not passed by; no hold without a dash to wait for; the numbers above; the tests at the end of `tests/test_styx_fights.py`. One of these
tests found one more fault: a stone first seen late, left and gone on his return set off a ring.
The fixes, and the rule of holding himself ready, are tested and measured but were not reviewed again.

## Live check
Rings and skulls that hit for each launch; base live119: 10 of about 17 burnt-out stones, 6 of 23 skulls. Pass: at most 4 in 10 rings and no
more skulls than before. Revert if rings hit as often as before over two fights.

## Not done
His Chariots and shades, breaking stones on purpose, the second bar (never seen), attacks launched outside the cue box (2 skulls of live119).

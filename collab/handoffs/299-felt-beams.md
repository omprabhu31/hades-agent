# 299: Snakestone fans he did not see fired, and launches that were none
Status: IN REVIEW
Owner: Claude (lead)
## Goal
Fewer HP lost to the beams of ordinary Snakestones (`HeavyRangedForked`, `HeavyRangedForkedElite`) in the Temple of Styx: 599 HP in live118 to live121, about 75 a visit.
## Findings (`runtime/analysis/299/`)
- 446 of the 599 HP came from fans whose launch lay outside the box in which cues can be read: 312 with the crystal out of the picture, 134 with it in the picture. 267 knows nothing of these and stands in them.
- The bridge set `firedAgo` of a crystal to 0 each time the hero HIT it: it fires a weapon without a projectile then. `nofire.py`, `elite.py`, live120 and live121: 83 of 83 for Snakestones and 70 of 70 for Brimstones came as the crystal lost health, 42 of 42 for elite Brimstones with a hit on it. 53 of the 78 launches 267 dodged in live121 were such hits.
- `sim.py`, the whole policy against three crystals on real maps, closed loop, 48 fights, HP a fight:

| | launches as the bridge sent them | true launches |
|---|---|---|
| before | 220 (23.6 s) | 135 (26.2 s) |
| with the felt beam | 216 (26.5 s) | 110 (27.6 s) |

  The model is no measurement of the game; the order of the two effects is what it is for.
## Changes
- `mod/AgentBridge.lua`: for the four crystals a weapon fired without a projectile is no launch, and leaves their drawn wind-up alone. Still read-only.
- `agent/policy/snakestones.py`: `Fans` notes when each crystal's cues last could not be read. `burnt`: takes the nearest crystal within a beam's reach, without a known fan, whose cues could not be read at some time within the last 2.5 s (a fan's life), and gives it one beam on the hero that has just begun to burn. `on_him`: whether a known burning beam lies on him.
- `agent/policy/heuristic.py`, `_feel_fan`: calls it after two losses of 1 to 20 HP at two decisions running, in a fight in the Temple, unless he is poisoned, stands on lying poison or in a known beam. As 244 does for Brimstones.
- Information used: his own health as drawn, and the last-seen place of a crystal he has seen (`LastSeen`). Neither that nor when a crystal fired is read from hidden values.
## Replay (`felt.py`, live118 to live121)
10 times it takes a loss for an unseen fan: 9 were beams, 1 a gas trap.
## Live check
HP lost to the forked beams a visit (`runtime/analysis/267/replay.py LIVE`; base 602 HP in 8 visits of live118 to live121, about 75): five visits, pass at 45 or less with all cleared; revert if two visits run out of time. Also `299/nofire.py LIVE`: no crystal launch without a projectile.
## Reviews
Open.

# 299: Snakestone fans he did not see fired, and launches that were none
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Goal
Fewer HP lost to the beams of ordinary Snakestones (`HeavyRangedForked`, `HeavyRangedForkedElite`) in the Temple of Styx: about 600 HP in 9 visits of live118 to live121.
## Findings (`runtime/analysis/299/`)
- 446 of the 599 HP came from fans whose launch lay outside the box in which cues can be read: 312 with the crystal out of the picture, 134 with it in the picture. 267 knows nothing of these and stands in them.
- The bridge set `firedAgo` of a crystal to 0 each time the hero HIT it: it fires a weapon without a projectile then. `nofire.py`, `elite.py`, live120 and live121: 83 of 83 for Snakestones and 70 of 70 for Brimstones came as the crystal lost health, 42 of 42 for elite Brimstones with a hit on it. 53 of the 78 launches of Snakestones the policy was told of in live121 were such hits.
- `sim.py`, the whole policy against three crystals on real maps, closed loop, 48 fights, HP a fight:

| | launches as the bridge sent them | true launches |
|---|---|---|
| before | 220 (23.6 s) | 135 (26.2 s) |
| with the felt fan, as merged | 205 (25.4 s, before the last change below) | 103 (27.6 s) |

  The model is no measurement of the game; the order of the two effects is what it is for.
## Changes
- `mod/AgentBridge.lua`: for the four crystals a weapon fired without a projectile no longer sets `firedAgo`. Nothing else changes; still read-only.
- `agent/policy/snakestones.py`: `Fans` remembers where he last saw each crystal, and when its cues last could not be read. `burnt`: takes the nearest of them within a beam's reach and not behind a wall, without a known fan, whose cues could not be read at some time within the last 2.5 s (a fan's life), and gives it a fan as it is 0.9 s after a launch at him. A launch he sees takes its place. `on_him`: whether a known burning beam lies on him, walls counted.
- `agent/policy/heuristic.py`, `_feel_fan`: calls it after two losses of 1 to 12 HP at two decisions running. Each must be in a fight in the Temple, within 0.35 s, not to 0 HP, not poisoned before or after, not on lying poison and not in a known beam.
- Information used: his own health as drawn, and where he himself last saw a crystal. Whether a crystal he does not see still has a row makes no difference (tested).
## Replay (`felt.py`, live118 to live121)
8 times it takes a loss for an unseen fan, all of them beams (first version: 10, one of them a gas trap).
## Live check
HP lost to the forked beams a visit (`runtime/analysis/267/replay.py LIVE`; base 601 HP in 9 visits of live118 to live121, 67 a visit): five visits, pass at 40 or less with all cleared; revert if two visits run out of time. Also `299/nofire.py LIVE`: no crystal launch without a projectile.
## Reviews
Both of `5a651062`; all fixes are the lead's, tested, not re-reviewed.

Codex: do not merge as it was. Fixed: the choice of the crystal went by the rows of unseen enemies, so whether one still had a row could change what he did (now only his own sightings); walls and reach count for `on_him` and `burnt`; each of the two losses is checked, not only the second;
a hit clears a drawn wind-up as before, because the bridge does not see every native end of it; tests for the action itself and for a launch he sees after a guess.

Grok: merge after fixes. Fixed: a last stand under poison (as above); a whole fan instead of the aimed beam alone (model: 106 against 116 HP); losses up to 12, not 20 (a saw takes 20); the tests use the game's weapon names.
Not done: asking for the name `HeavyRangedOnHit` as well, since no recorded launch came without a projectile and the logs do not hold the name. The Splitters' stones have the same false launches and are left.

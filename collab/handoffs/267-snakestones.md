# 267: Out of the Snakestones' closing beams
Status: IN REVIEW
Owner: Claude (lead)

## Goal
In the Temple of Styx Zagreus leaves a Snakestone's fan of beams before it closes on him, without giving up his attacks.

## Context
- Snakestones (`HeavyRangedForked`, and an elite) cost 566 HP in live113 to live116. In live117 the first attempt died to them in D_Mini01 (depth 43): 177 HP in 110 hits, one every 0.1 s in a beam.
- A launch draws three beams (elite five): one at the hero, the others beside it, `ProjectileSpacing` 360 apart at his distance, so `atan(360 / distance)`. For 0.8 s they are thin and harmless, then they burn until 2.5 s. All of them turn after him at up to 18 degrees a second (`MaxAdjustRate`), so the fan closes. A crystal fires every 3.8 to 3.9 s; at most two fire at once.
- Checked on the recordings (`runtime/analysis/267/fan.py`): with beams launched so and turned step by step, some beam lay within 45 units of him in all 391 hits by known launches in live114, live116 and live117. With the aimed beam alone 60 were left over.
- Nothing dodged them on purpose. Brimstones (244) have a rule, but a step off the aimed beam leads into the next one of a fan.

## Change
- `agent/policy/snakestones.py`: `Fans` keeps the beams of every launch he saw (`firedAgo` after `CueView`; a crystal out of the picture stays where he last saw it). `burns` plays a way forward against the turning beams and counts the ticks.
- `HeuristicPolicy._out_of_fans`, last of the steps that may replace an action in a fight before the special's own timing: eight walks and standing still are played 1.2 s forward, and so is what he meant to do followed by the best of these. He does what he meant unless another way saves a tick (a swing may cost one). He dashes when that saves two ticks or more. Walks keep the checks for walls, pits, fuses and spawns; the dash is `_safe_dash` (266).
- Only in the Temple, only for the two ordinary kinds. The mini-boss Snakestone (twelve beams, turning by itself) is left alone.

## Scope
The two files above, `tests/test_snakestones.py`. Branched from 266, whose `_safe_dash` it uses.

## Acceptance criteria
- The closed-loop model (`runtime/analysis/267/sim.py N [old]`) loses less health at not much longer fights.
- The replay (`runtime/analysis/267/replay.py LIVE..`) changes decisions only while a fan is out, or by what follows from that, and stays fast.
- Tests, whole suite, pyflakes; two reviews.

## Report
REPORT

# 174: The Wave-Makers' waves as rows and in the dodge, switched off
Status: DONE, both reviews' findings answered (last section). The waves stay off until the held-out check passes.
Owner: Claude (sub-agent)
Branch: `feat/174-wave-rows`

## Goal

Give the policy the Wave-Makers' waves it could see on screen, with the model of
173 and the six gates of 163, and make the dodge use them. Off by default.

## Scope

`agent/env/shot_view.py`, `agent/policy/heuristic.py`, `scripts/shot_rows_replay.py`,
`tests/test_wave_rows.py`, this file.

## The switch

`shot_view.WEAPONS` is the allow-list and holds the Witch and the Spreader only.
To turn the waves on: `WEAPONS = {**BOLTS, **WAVES}`. 173 has 33 scored held-out
launches and needs 50, so at least 17 more are missing. live098 was not opened.

With the waves off, all 4,745 decisions of the eight visits with Wave-Makers in
live096 and live097 are the same as with the code of `origin/main` (28fe528).

## What was built

**Rows** (`ShotView`). Kind `wave`, with position, direction and age, as for bolts.
- The direction comes from where the hero was, never from the row's facing. His
  last 3 s of path stay inside `ShotView`. If he was not seen at that time, or a
  second wave has no first, there is no row.
- All six gates apply. The wall gate is kept although waves cross walls (173: 46 of
  72 flew on). It is the strict reading and costs 2 warnings. Lava does not stop a
  wave: of 179 that crossed mapped lava, 172 lived more than 0.1 s past it.
- Five waves of 229 died early, up to 1.3 s in, for no reason I found. The bridge
  reports a death late, so 2 rows in live097 came after a wave's death.

**Deflections** (bolts too, so this part is live at once). A `_PlayerUnit` row now
drops the shots within 400 of the hero at that time and all of the shooter it
names. It drops every shot if his position, the time or the shooter is unknown, if
the row carries a volley, or if something other than him triggered it.
- live097: 14 deflected deaths of Witch and Spreader shots. All 14 had been dropped
  by their death (11 by the deflection, 3 at a wall), and no row came after one.
  They were up to 279 from him by the model. 9 more were elite Witch bolts, which
  never have rows.
- Over both logs: 11,872 rows for bolts against 11,557 on main, still none after a
  death, and the same 42 of 53 hits warned.

**Dodge.** A drawn wave becomes a lane for the existing `_wave_sidestep`.
- Its speed comes from the release if that was seen, else from its first row to now.
  A first row alone counts as 985 a second, the median in live096.
- A walk out is charged its real delay of 0.054 s, not a whole decision.
- If nothing else works, a walk that comes up to 60.5 units of flight late is tried.
- If the wave's release was also seen, the drawn lane replaces that lane and takes
  over its key, so one wave is one lane and a sidestep under way goes on.
- The lane is 120 to each side plus the rounding of the direction. No logged hit
  was further than 107 to the side.
- That rounding can make a far lane too wide to leave. If so, the dodge is tried
  again at the plain 120. Without this, 33 of the 91 wave hits had a dodge ordered
  before them, with it 45 (at 71e35a5).
- A wave whose tail leaves him within 0.05 s no longer counts. In the first replay
  such a wave blocked the dodge of the next one.

**Dash through.** Only if no walk in time and no sideways dash works, the speed is
known from a seen release or from rows 0.2 s apart, and the tail passes him within
0.2 s of the dash even if the speed is off by its error. The terrain, lava, hazard and
landing checks are the ones of the sideways dash. He then holds swings and casts
for 0.24 s, with the hold of 152.

## Does a dash protect him?

Yes, unless he swings or casts. `RushWeaponInvulnerable` lasts 0.24 s and can be
cancelled. Over the 1,511 dashes of both logs, no hit of any kind landed in the
first 0.22 s without a swing or cast in between. The first came at 0.225 s, and
from 0.24 to 0.9 s there were 6 to 17 per 0.04 s. Six hits did land before 0.17 s, all
after a swing or cast, two of them waves.

For waves alone the data is thin: one dash went clean through the middle of a wave
and two through its edge, all unhurt. So the rule rests on the general result.

## Clip check

18 launches of live096 from five clips, 0.27 to 1.38 s after the launch. The time
offset of each clip (3.60 to 4.67 s) came from the health number in the HUD, not
from the waves. The clips have 15 frames a second and repeat some, so a frame can
be a frame or two off: up to about 110 units each for a fast wave. The wave is
drawn as a magenta crescent, raised by about 60 as `WaveFistFx` says.

| # | Age (s) | Direction | Tip from the calculated centre | Sides | What the frame shows |
| ---: | ---: | ---: | ---: | --- | --- |
| 1 | 0.37 | 204 | +10 | -67, +42 | Clear, in the box |
| 2 | 0.53 | 329 | +22 | -33, +76 | Clear, one end behind scenery |
| 3 | 0.85 | 218 | - | - | **No wave to be seen**, only a white spark in front of pillars |
| 4 | 1.00 | 8 | -23 | -52, +53 | Clear, in the box |
| 5 | 1.21 | 321 | +39 | -57, +87 | Clear, in the box |
| 6 | 1.29 | 5 | +8 | -43, +58 | Clear but faded |
| 7 | 0.40 | 341 | +24 | -39, +75 | Clear, in the box |
| 8 | 0.50 | 333 | +43 | -49, +75 | Clear, in the box |
| 9 | 0.84 | 342 | -31 | -39, +71 | Clear, towards the back of the box |
| 10 | 0.88 | 331 | +12 | -54, +67 | Clear, over lava |
| 11 | 1.16 | 64 | -42 | -95, +87 | Clear, seen broadside |
| 12 | 1.35 | 354 | -74 | -51, +53 | Clear, **behind the box** |
| 13 | 0.27 | 356 | +30 | -47, +54 | Clear, in the box |
| 14 | 0.56 | 349 | -89 | -30, +74 | Clear, **behind the box** |
| 15 | 0.70 | 319 | -27 | -35, +80 | Clear, towards the back of the box |
| 16 | 0.91 | 70 | -31 | -110, +75 | Clear, seen broadside |
| 17 | 1.14 | 192 | -102 | -70, +35 | Clear, **behind the box** |
| 18 | 1.38 | 359 | -1 | -48, +57 | Clear, in the box |

Units are world units, from a colour mask. The hit box reaches from -60 to +60.
- **Path**: all 17 visible waves lie on the calculated path.
- **Front**: the drawn tip is at the calculated centre (median -1, -102 to +43), so
  about 60 behind the calculated front. In 12, 14 and 17 it is behind the box, and
  in the next frame it is well ahead (+153, +71, +43). The clips can't separate 60
  units from one frame. The logged hits can: there the front meets his body within
  a median of 6 units (173).
- **Width**: 100 to 144 across for waves flying sideways and up to 185 for those
  flying up the picture, against 160 for the box. 80 to each side is about right.

## Replay of the wave rooms, on against off

Open loop: the recorded game does not react, and each policy keeps its own memory.
This shows what changes, not how many hits it saves. This table and the 20 sampled
decisions are of 71e35a5. The last section has the numbers after the reviews.

| Visit | Decisions | With a wave row | Changed | Dashes off, on | Swings off, on |
| --- | ---: | ---: | ---: | --- | --- |
| 096 B_Wrapping01 | 550 | 45 | 16 | 18, 21 | 48, 47 |
| 096 B_Combat10 | 612 | 189 | 78 | 11, 16 | 29, 29 |
| 096 B_Combat06 | 349 | 30 | 20 | 10, 13 | 24, 24 |
| 096 B_Combat06 (second) | 801 | 213 | 162 | 13, 32 | 14, 14 |
| 096 B_Combat21 | 781 | 272 | 123 | 10, 21 | 54, 55 |
| 097 B_Combat10 | 248 | 15 | 5 | 2, 4 | 13, 13 |
| 097 B_Wrapping01 | 604 | 87 | 46 | 20, 28 | 63, 62 |
| 097 B_Combat05 | 800 | 27 | 8 | 26, 29 | 59, 59 |
| All | 4,745 | 878 | 458 | 110, 164 | 304, 303 |

- Hits with a row at least 0.3 s before: 51 of 91 (40 of 73 in live096, 11 of 18
  in live097).
- A wave dodge was ordered 0.1 to 0.6 s before 45 of the 91 hits, against 16.
- 5 dashes were dash-throughs. In 3 of them the front was already on him.

**20 changed decisions, drawn at random (seed 174):**
- 3 better: he leaves the way of a wave that hit him in the recording 0.35 to 0.58 s
  later (097 f64920; 096 f19326, f19432).
- 1 worse: in 096 f85996 the wave is 82 to one side, and he walks out across its
  whole front. By the estimate he is out in time (0.6 of 0.78 s), but the short way
  that the old code chose is safer if it is open.
- 11 make no clear difference. Most are a wave that has passed or is about to miss
  him (096 f36238, f64474, f64819, f36761, f86461, f65670, f85665, f36721, f86043).
  In f65774 only the aim differs. In 097 f65356 a cast becomes a dash with the wave
  already on him, probably too late.
- 5 have no drawn wave that matters and come from the different memory (096 f66127,
  f66430, f65726, f66084, f84866).

## Checks

- `tests/test_wave_rows.py`: 83 tests. Both states of the switch, the model against
  the report script, the aim, each gate, deflections, the dodge, and a closed loop
  with waves from 24 directions.
- 48 planted faults on copies, 47 caught, with the clean copy passing. The one left,
  wave tracks kept across a room change, has no effect: a wave in a new room starts
  at age 0 and can't carry on an old track.
- Full suite in 4 parts: 2,797 passed, 23 skipped. Pyflakes clean on `scripts agent`.
- `python -m scripts.shot_rows_replay --waves LOG` scores the rows with waves on.

## Open

1. The held-out check: 17 more scored launches, and the live check itself.
2. 41% more dashes in these rooms (155 against 110). In the model, 24 of the 68
   wave dashes were not needed.
3. With two waves on their way he looks for a step out of both, and he can cross the
   front of a wave to get out on the far side. Both reviews found little to gain.
4. The five early deaths.
5. The dash-through has only three passes of its own behind it. It should be
   watched in the first live session with waves on.

## Disagreements

None with the brief. One point for the lead: the deflection change is not behind
the switch, since it also corrects the rows of the two weapons that are on.

## After the reviews

Tuned on live096, checked on live097. "Before" is 71e35a5.

| | Off | Before | After |
| --- | ---: | ---: | ---: |
| live096: wave hits with a dodge 0.1 to 0.6 s before, of 73 | 15 | 36 | 42 |
| live097: the same, of 18 | 1 | 9 | 10 |
| live096: dashes / swings | 62 / 169 | 103 / 169 | 96 / 167 |
| live097: dashes / swings | 48 / 135 | 61 / 134 | 59 / 133 |

**Modelled outcome** of every changed decision: the ordered action is held for 1 s
and the calculated waves move against it. A walk starts after 0.05 s, a dash
protects from 0.03 to 0.25 s. Terrain is left out.

| | Changed | Better | Worse | Clear both ways | Hit both ways |
| --- | ---: | ---: | ---: | ---: | ---: |
| live096 before | 399 | 66 | 23 | 250 | 60 |
| live096 after | 397 | 76 | 14 | 244 | 63 |
| live097 before | 59 | 16 | 1 | 25 | 17 |
| live097 after | 61 | 21 | 0 | 25 | 15 |

If a walk starts at once, it is 80 better and 26 worse before (the reviewer had 76
and 20), and 101 and 17 after.

**Speed error** (units a second, ours less the model's):

| | n | Median | p10 | p90 | Largest |
| --- | ---: | ---: | ---: | ---: | ---: |
| First row, live096, before | 100 | +215 | -108 | +746 | +957 |
| First row, live096, after | 99 | +2 | -346 | +531 | +742 |
| First row, live097, before | 23 | +683 | -26 | +989 | +1,017 |
| First row, live097, after | 23 | +468 | -241 | +774 | +802 |
| Measured, live096, before | 766 | +10 | -98 | +133 | +372 |
| Measured, live096, after | 734 | +1 | -10 | +27 | +135 |
| Measured, live097, before | 106 | +19 | -87 | +147 | +209 |
| Measured, live097, after | 92 | +6 | -18 | +40 | +103 |

The findings, each checked first:
1. **First-row speed**: right that 1,200 is too fast. But it is not what causes the
   dashes, as review 2 said. I also built an estimate from the way back to the edge
   of the box (p90 error +343) and a walk until the second row. Together
   they saved 2 of 155 dashes and changed no dodge count, so both are out again. The constant
   is still a poor guess for a single wave, and no dash through relies on it.
2. **Measured speed**: confirmed. Now over all rows since the first, timed by the
   row's own age. The policy's clock runs 1.0 to 1.3 times slow against it. A seen
   release gives the speed within 30. The dash through takes off 25 / time, which is
   the rounding of both places, or 30. 4 dash-throughs instead of 5.
3. **Tests**: both faults are caught now. A dash that lands beside lava was refused
   later on anyway, by the lava guard.
4. **Links across rooms**: a real fault, but no score changes. All 49 and 16 pairs
   and both full reports are the same.
5. **Deflection without a time or with a volley**: fixed. live097 has neither.
6. **Giving up too early**: confirmed. Drawn lane, no dodge, hit if he stands: 104
   decisions before, 61 after. The lateness allowed is the reserve in the front
   estimate (48 + 12.5) over the wave's speed there. A flat 0.1 s did the same.
7. **Needless dashes**: confirmed, 38 of 77 before and 24 of 68 after. The cause was
   the whole decision of delay charged to every walk. In live096 a walk starts
   after 0.046 s (median) and 0.054 s (90th percentile of 390). Letting a late walk
   replace the dash as well saves 12 more dashes, but makes 3 more decisions worse.
8. **One wave as two lanes**: by my count 8 decisions before and 2 after. The
   drawn line must now pass the shooter, instead of the wave lying on the pose's
   line. No lane had the key of another wave, before or after.
9. **Tests**: all are caught but the one without effect (Checks).

With the waves off, all 4,745 decisions are still the same as on main.

## Recheck and the lead's fixes (2026-12-23)

Antigravity rechecked 707c22b: don't switch the waves on yet. The lead fixed:
- **One release claimed by two waves** (live096, B_Combat21, nine decisions): the
  lane of a pose is rebuilt at every decision, so the second wave of a pair took
  the key and speed of the first. A release that a followed wave has is now taken.
- **`latest_front` never reached zero**: a late walk was still ordered when the
  front was on him (5 of 33). It is now the front's time without the reserve, 0 at
  the front.
- **Delay of a walk**: 0.074 s, with 0.02 s from the picture to the key press
  (90th percentile of 27,421 decisions of live096) added to the 0.054 s.
- **Age against the clock**: 0.9 to 1.3, not 1.0 to 1.3 (5th percentile 0.93).
- The five planted faults that survived are caught, and 11 of the lead's 12. The
  last (checking only the tracks not yet followed for a taken release) is a second
  guard that no test tells apart.

Not changed: the first-row guess of 985, and tracks lost over steps of 0.8 s or more
(such a wave counts as new, so it only loses its measured speed).

Same replay and outcome model, 707c22b and after:

| | 707c22b | After |
| --- | ---: | ---: |
| Wave hits with a dodge in time, live096 / live097 | 42 / 10 | 42 / 10 |
| Dashes, live096 / live097 | 96 / 59 | 96 / 60 |
| Better, live096 / live097 | 76 / 21 | 77 / 20 |
| Worse, live096 / live097 | 14 / 0 | 11 / 0 |

With the waves off all 4,745 decisions are the same as before. Suite: 2,844 passed,
10 skipped, 1 xfailed; pyflakes clean. Still open loop, so not evidence about play.

Antigravity's last recheck (e12e5a8): approved for a live trial once the held-out
check passes. Two more planted faults had survived (the age bound of 1.0, the delay
of 0.054 s); both are caught now. Known and left: a wave whose track is lost has two
lanes for one decision (never seen in live096 or live097).

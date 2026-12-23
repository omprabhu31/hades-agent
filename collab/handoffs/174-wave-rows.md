# 174: The Wave-Makers' waves as rows and in the dodge, switched off
Status: DONE, awaiting review. The waves stay off until the held-out check passes.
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
names. It drops every shot if his position or the shooter is unknown, or if
something other than him triggered it.
- live097: 14 deflected deaths of Witch and Spreader shots. All 14 had been dropped
  by their death (11 by the deflection, 3 at a wall), and no row came after one.
  They were up to 279 from him by the model. 9 more were elite Witch bolts, which
  never have rows.
- Over both logs: 11,872 rows for bolts against 11,557 on main, still none after a
  death, and the same 42 of 53 hits warned.

**Dodge.** A drawn wave becomes a lane for the existing `_wave_sidestep`.
- Its speed comes from two rows. The first row alone counts as 1,200 a second.
- If the wave's release was also seen, the drawn lane replaces that lane and takes
  over its key, so one wave is one lane and a sidestep under way goes on.
- The lane is 120 to each side plus the rounding of the direction. No logged hit
  was further than 107 to the side.
- That rounding can make a far lane too wide to leave. If so, the dodge is tried
  again at the plain 120. Without this, 33 of the 91 wave hits had a dodge ordered
  before them, with it 45.
- A wave whose tail leaves him within 0.05 s no longer counts. In the first replay
  such a wave blocked the dodge of the next one.

**Dash through.** Only if no walk and no sideways dash works, the speed is measured
and the tail passes him within 0.2 s of the dash. The terrain, lava, hazard and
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
This shows what changes, not how many hits it saves.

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

- `tests/test_wave_rows.py`: 66 tests. Both states of the switch, the model against
  the report script, the aim, each gate, deflections, the dodge, and a closed loop
  with waves from 24 directions.
- 25 planted faults on copies, all caught. The leap's turn rate was missed at first
  and got a test.
- Full suite in 4 parts: 2,779 passed, 23 skipped. Pyflakes clean on `scripts agent`.
- `python -m scripts.shot_rows_replay --waves LOG` scores the rows with waves on.

## Open

1. The held-out check: 17 more scored launches, and the live check itself.
2. 49% more dashes in these rooms. Part of it is the guess of 1,200 a second for the
   first row, which can turn a walk into a dash.
3. With two waves on their way he looks for a step out of both. If there is none he
   does not dodge the nearer one. That is how the old code works, and I left it. He can also cross the front of a wave
   to get out on the far side (f85996).
4. The five early deaths.
5. The dash-through has only three passes of its own behind it. It should be
   watched in the first live session with waves on.

## Disagreements

None with the brief. One point for the lead: the deflection change is not behind
the switch, since it also corrects the rows of the two weapons that are on.

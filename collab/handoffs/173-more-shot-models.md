# 173: Can three more enemy shots be calculated from the launch?
Status: DONE (research), awaiting review and the lead's decision
Owner: Claude (research sub-agent)
Branch: `research/173-shot-models`

## Goal

Find out whether the elite Witch's bolts, the Wave-Makers' waves and the Dracon's
bone can be placed from the launch well enough for the live check that the normal
Witch and the Spreader passed.

## Scope

`scripts/shot_probe_report.py`, `tests/test_shot_probe.py`, this file. Nothing in
`agent/` or `mod/`. `FreezeShotSpread` was left alone.

## Answers

| Weapon | Held-out result | Why |
| --- | --- | --- |
| Elite Witch | **Fail, stop** | Each bolt leaves at a random angle within 10 degrees of the facing. No model can know it. |
| Waves (3 names) | **Errors within the limits, sample too small to pass** | The direction and speed follow from the game's scripts. 33 held-out launches, 50 needed. |
| Dracon | **Errors within the limits, sample too small to pass** | The model that was already there fits. 12 held-out launches, 50 needed. |

## Data and split

- Fit: live096. For the elite Witch, whose 51 launches there are few, also the
  first eighth of live097 (729 s by the log's clock). Held out: the rest.
- The split was fixed from launch counts and times alone, before any error was
  computed. Every model was frozen before live097 was scored, and none was
  changed after.
- Limits, from the report script: median 40, p90 80, 5% ghosts, and at least 50
  scored deaths, 20 of them not on the hero, and 20 flights of 0.6 s or more.

| Weapon | Part | Scored | Median | p90 | Ended with no death | Unjoined deaths |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Elite Witch | fit | 232 | 48.4 | 141.7 | 0 | 0 |
| | held out | 257 | 33.5 | 134.3 | 0 | 0 |
| Wave, normal | fit | 94 | 25.5 | 38.1 | 0 | 0 |
| | held out | 0 | - | - | - | - |
| Wave, elite, first | fit | 53 | 16.5 | 30.0 | 0 | 0 |
| | held out | 17 | 22.2 | 36.7 | 0 | 0 |
| Wave, elite, second | fit | 49 | 20.5 | 35.9 | 0 | 0 |
| | held out | 16 | 22.1 | 36.5 | 0 | 0 |
| All waves | fit | 196 | 23.5 | 37.2 | 0 | 0 |
| | held out | 33 | 22.2 | 39.1 | 0 | 0 |
| Dracon | fit | 6 | 8.5 | 342.0 | 0 | 0 |
| | held out | 12 | 7.6 | 10.6 | 0 | 0 |

By flight time, median error (count):

| Weapon | Part | under 0.3 s | 0.3 to 0.6 | 0.6 to 1.0 | over 1.0 |
| --- | --- | ---: | ---: | ---: | ---: |
| Elite Witch | fit | 5.4 (37) | 19.2 (23) | 39.1 (31) | 82.8 (141) |
| | held out | 5.3 (55) | 26.5 (41) | 44.2 (41) | 77.5 (120) |
| Waves | fit | 1.0 (1) | - | - | all others |
| | held out | - | - | - | all |
| Dracon | fit | - | - | - | 8.5 (6) |
| | held out | 8.0 (3) | - | 6.6 (4) | 7.7 (5) |

## Elite Witch: random spread

- `EnemyWeapons.sjson:1369`: the elite's weapon is the normal one plus
  `Spread = 20`. She fires three bolts 0.15 s apart. No homing, no acceleration.
- Fired angle (from the death row) minus the facing at launch, fit part: -10.0 to
  10.0 degrees, spread evenly, standard deviation 5.78. An even spread of 20
  degrees has 5.77. Held out: -9.8 to 9.9, 5.59.
- It does not depend on the bolt's place in the three, on the bolt before
  (correlation 0.04) or on where the hero is (0.01). The normal Witch's
  difference is 0.0 in all 205 scored shots.
- With the logged fired angle put in, the error falls to 4.9 (p90 7.9) on the fit
  part and 5.7 (p90 8.2) held out. So the angle is the whole cause, and the error
  grows with flight time because a wrong angle does.
- The angle is a random number drawn at launch. It is only logged when the bolt
  dies. **Stop here.** A player sees the bolt itself; we cannot.

## Waves: aimed at where the hero was

`EnemyWeapons.sjson:2011`, `EnemyProjectiles.sjson:3848`: starts after 0.08 s at 150
units a second, gains 1,050 a second each second, range 1,300, so 1.52 s in all and
about 1,660 a second at the end. All three weapons fire the same projectile.

**Direction.** It is not the facing in the launch row (off by a median 2.7
degrees, p90 7.1, in live096), because he starts to turn to the hero again just
before he fires.

| Wave | Goes to where the hero was | Source |
| --- | --- | --- |
| Normal, and first of an elite's pair | 0.5 s before the launch | `EnemyAI.lua:1457`: tracking stops `min(0.5, PreAttackDuration)` before the shot |
| Second, no leap between | 0.3 s after the first launch | `DisableOwnerForDuration = 0.3`, after which he aims, but he can't turn for 1.0 s (`WaveFistRotateLock`) |
| Second, after a leap | 0.4 s before the launch, less the time of his turn at 400 degrees a second | `PreAttackDuration = 0.4`, `CosmeticRotationSpeed` in `Enemies.sjson:83` |

I found these times by scanning live096 and then traced each to a constant in
the game's files. The model uses the constants. The death angle is then off by a
median 0.0 degrees, p90 0.1 (second wave 0.6), in both logs. The model uses only
the hero's own past positions, up to about 1.2 s back, and the two launches.

**The deaths are a weak test.** A wave goes through units, and nearly all of them
die at the end of their range. **The hits test the middle of the flight**, so the
report script now scores them. The front is the edge of the projectile's own box
(120 long, 160 wide, turned with the wave). At a hit, its distance from the hero's
body along the flight should be 0:

| Part | Hits | HP | Median | p90 |
| --- | ---: | ---: | ---: | ---: |
| fit | 73 | 499 | 5.7 | 43.3 |
| held out | 18 | 119 | 8.2 | 26.8 |

- The large values are flights under 0.3 s, where he stood next to the Wave-Maker
  or met the wave from the side.
- No hit had him further than 107 units to the side of the wave's centre. That is
  the box's 80 plus his own half width.
- **Ghosts.** 4 of 196 waves in live096 and 1 of 33 in live097 would have had a
  row more than 0.1 s after their death if the death row were ignored.
- **They cross walls.** 46 of the 72 waves that crossed a mapped wall flew on for
  more than 0.1 s, and 10 of the 91 hits came after a wall. The wall gate is
  therefore stricter than the game, on the safe side.

## Dracon: the model that was there

- `EnemyProjectiles.sjson:1888`: homing on the hero, at most 90 degrees a second, 550
  units a second. It follows his visible position. No change to the model.
- Both misses in live096 (146 and 538 units) flew past him. Once a shot is level
  with him, a few units decide which way it turns, so the model can turn the
  wrong way. All shots that hit him were within the limits.
- So a row should end for good when the shot has passed him, i.e. when he is more
  than 90 degrees off its direction. This is a proposal, not tested.
- Only 3 of the 18 deaths were not on the hero (20 are needed).

## Warning before recorded hits

Hits whose shot had a row at least 0.3 s before, behind all six gates (box 810 by
350 round the picture's centre, 0.1 s wait, first mapped wall, no slowing boon):

| Weapon | live096 | live097 |
| --- | ---: | ---: |
| Wave, normal | 22 of 42 (288 HP) | no hits |
| Wave, elite, first | 7 of 14 (96 HP) | 6 of 11 (72 HP) |
| Wave, elite, second | 11 of 17 (115 HP) | 5 of 7 (47 HP) |
| All waves | 40 of 73 | 11 of 18 |
| Dracon | 4 of 4 (28 HP) | 8 of 11 (72 HP) |
| Elite Witch | 4 of 8 (40 HP) | 28 of 48 (234 HP) |

- HP is for all hits in the cell, not the warned ones.
- The elite Witch's row would often be in the wrong place, so her line only shows
  that the bolts were in the box.
- Of the 40 waves without 0.3 s of warning, 34 came mostly up or down the picture,
  where the box is only 350 high and the wave already flies at over 1,000 units a
  second. 6 never had a row. Without the wall gate 2 more would be warned.
- This is warning time, not hits avoided. No boon gate applied in these hits.

## What live evidence is missing

- **Waves:** 17 more held-out launches of any of the three names, if the lead
  accepts them as one projectile. Counted per name, the normal wave has none yet.
- **Dracon:** 38 more held-out deaths, at least 19 of them not on the hero.
- **Both:** part C, the check by eye that the shot is drawn where predicted. The
  report now lists wave candidates.
- live098 was being recorded while this was done and was not opened. It can serve
  as further held-out data.

## What `ShotView` would need

**Waves**

- New kind `wave`. It looks nothing like a bolt.
- Row: `kind`, the centre to 25 units, direction to 10 degrees, `age`, as now. A
  player sees a front, so the policy may use a fixed shape for the kind. 80 to
  each side and 60 ahead is the game's own hit box.
- **Check the drawn width first.** The picture is squashed to half its height
  (`PostRotateScaleY = 0.5`, `Fx.sjson:57531`) and the hit box is not. If the wave
  is drawn narrower than 160, use what is drawn, and learn the margin from hits.
- `Weapon` has one constant speed and `at()` a straight line at it. Waves need the
  delay and the acceleration. Their speed must not be put in the row: the policy
  can take it from two rows, as a player would.
- It must keep the hero's path for about 1.5 s, and the last first wave of each
  owner. A second wave without its first gets no row.
- The lane has to be about 80 plus half his width plus 16 to each side, against 24
  plus that for a bolt, and the wave needs a longer look-ahead or a dash through
  it. Walking out of a lane that wide in 0.3 s will often fail.

**Dracon**

- New kind (its own sprite, `BoneDraconDartWeapon`), a position updated in steps
  from his current position, and the end of the row when it has passed him.
- The row's direction is where it points now. The policy must expect it to curve.

**Elite Witch:** stays out of `WEAPONS`.

## Noticed, not changed

- live097 has 134 deflection rows, the first seen live. All are named
  `_PlayerUnit` and none has a volley. By its code (`_deflected`), `ShotView` takes
  such a row as an unknown deflection and drops every shot in flight. That is
  safe, but with a deflecting boon it costs rows for the Witch and the Spreader.
  Read from the code, not replayed.

## Verification

- `python scripts/shot_probe_report.py` over cut-down copies of live096 and live097,
  each alone and together. The scores of all weapons other than the waves are the
  same as with the script on main.
- `pytest -q tests/test_shot_probe.py`: 125 passed. `tests/test_shot_view.py`: 89
  passed. pyflakes on `scripts`, `agent` and the changed test: clean.
- 6 faults put into the wave model (aim times, turn rate, delay, box length, owner
  link), each caught by the new tests.
- Analysis scripts are in the ignored `runtime/analysis/173/`: `elite.py`, `wave*.py`,
  `score.py`, `hits.py`, `gates.py`, `dracon.py`.
- No game, save, mod or process was touched. Logs and game files were only read.

## Open

- With both logs together the report prints "limits met" for a wave name that has
  50 deaths. That mixes in the fit log and is not the held-out result above.
- Frenzy and other elite attributes change the timing of the aim
  (`CalcEnemyWait` divides by the enemy's speed). None came up, so refuse them.
- The gate figures come from an analysis script that copies `ShotView`'s gates, not
  from `ShotView` itself.

## Held-out check passed (lead, 2026-12-23)

live097 and live098 together, neither used for the model. The three names are one
projectile with one sprite, so they are counted as one shot, as planned above. No
single name has 50 on its own.

| Name | Launches | Scored | Median | p90 | Ghosts |
| --- | ---: | ---: | ---: | ---: | ---: |
| BloodlessWaveFistWeapon | 10 | 9 | 18.2 | 30.0 | 0 |
| BloodlessWaveFistWeaponElite | 37 | 37 | 26.5 | 33.9 | 0 |
| BloodlessWaveFistWeaponElite2 | 36 | 36 | 27.9 | 44.6 | 0 |

82 scored (50 needed), all inside median 40 and p90 80. Deaths only test the end of the
range; at the 45 recorded hits the front was at a median of 2.5 to 19.6 from his body.
The check by eye (part C) was done on 18 launches in 174. Waves are on from live099.

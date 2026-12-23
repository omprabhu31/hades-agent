# 175: Can the Witches' Circle's shots be calculated from the launch?
Status: DONE (research), corrected after Antigravity's review
Owner: Claude (research sub-agent)
Branch: `feat/175-circle-shots`

## Goal

Position models for the three attacks of the Witches' Circle (`B_MiniBoss02`,
`SpreadShotUnitMiniboss`), good enough for the held-out check, with an estimate
of what rows would be worth and whether something cheaper would help.

## Scope

`scripts/shot_probe_report.py`, `tests/test_shot_probe.py`, this file. Nothing in
`agent/` or `mod/`, and nothing switched on.

## Answers

| Attack | Verdict | Held out: median / p90 | Ghosts | Why |
| --- | --- | ---: | ---: | --- |
| Cone | **Fits**, on one visit | 9.2 / 13.5 | 0 | Fixed directions, 0.075 s apart |
| Radial | **Fits**, on one visit | 10.3 / 15.0 | 0 | The same |
| Cross | **Not from what the mod logs** | 165.1 / 320.0 | 0 | Each volley is turned by one random angle of up to 20 degrees |

Limits: median 40, p90 80, ghosts 5%.

- Rows for Cone and Radial would have warned of 51 of the 96 Circle hits, 248 HP.
- The wall gate is wrong in this room (see "Worth"). Look at that before
  building rows.
- A sword hit that interrupts a caster destroys the rest of its volley. That
  and two other cheaper changes are at the end.

## Data and split

- Only live098 has the fight: live096 and live097 hold no launch of these
  weapons, and earlier logs have no probe163. live099 was running and not opened.
- So the split is by visit, fixed in time order before any error was computed.
  Fit: the first visit (lost, 299 HP). Held out: the second (won, 184 HP).
- **This is a weak split.** Both visits are from one session, one build and one
  room, and the held-out part has 41 Cone and 21 Radial volleys. The pellets of
  one volley are not independent. In its favour, no number was fitted: every
  constant comes from the game files.
- The models were frozen before the held-out visit was scored. One change came
  after: a pellet only counts as "never fired" if it died within 5 units of the
  caster. It can only make the score stricter, and no score changed.

## How the attacks fire

`EnemyWeapons.sjson:1430-1467`, `EnemyProjectiles.sjson:2738`, `WeaponData.lua:14746-14813`.

| | Cone | Cross | Radial |
| --- | --- | --- | --- |
| Pellets, angle apart | 5, 20 | 4, 90 | 18, 20 |
| `ProjectileOffsetStart` | `LEFT` | `CENTER` | `LEFT` |
| Angle by FireIndex | 40, 20, 0, -20, -40 | 0, -90, 90, 180, plus the turn | 180, 160, ... -160 |
| `Spread` | none | 40 | none |
| Volleys in a burst | 5 to 7 | 8 to 14 | 3 to 5 |
| `FireCooldown` | 0.375 s | 0.3 s | 1.35 s |

- All three fire `SpreadShotWeapon` (speed 450, range 1600, no acceleration or
  homing) with `BarrelLength = 0` and `ProjectileInterval = 0.075`. The last
  Radial pellet leaves 1.275 s after the first.
- **The caster does not move or turn during a volley, and hardly between them.**
  240 of the 244 repeat volleys came from the same place with the same facing.
- **An interrupted caster loses the rest of the volley.** The waiting pellets die
  where he stands (distance 0.0 for all 127 in the fit visit). In 13 of the 16
  clearly shortened volleys there, a sword swing had started up to 0.06 s before.
  Of the other three, one was at Zagreus's Last Stand, one at his death and one
  is unexplained.
- The old Cross model had neither the 0.075 s nor the random turn. 163 had
  already ruled it out.

## Scores

| Part | Attack | Volleys | Scored | Not on hero | Median | p90 | Never fired |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fit | Cone | 57 | 285 | 255 | 7.2 | 11.4 | 0 |
| fit | Radial | 42 | 640 | 625 | 7.5 | 11.5 | 116 |
| fit | Cross | 79 | 305 | 290 | 124.6 | 298.7 | 11 |
| held out | Cone | 41 | 167 | 150 | 9.2 | 13.5 | 1 |
| held out | Radial | 21 | 327 | 317 | 10.3 | 15.0 | 12 |
| held out | Cross | 54 | 202 | 191 | 165.1 | 320.0 | 0 |

At the recorded hits (distance from the calculated to the recorded pellet):

| Attack | Fit: hits, median, p90, max | Held out: hits, median, p90, max |
| --- | --- | --- |
| Cone | 30, 9.1, 11.5, 11.8 | 16, 7.4, 10.6, 14.1 |
| Radial | 14, 6.6, 9.1, 9.6 | 10, 7.1, 8.8, 11.7 |
| Cross | 15, 34.0, 98.5, 128.6 | 11, 25.2, 63.1, 90.6 |

- The scorer now leaves out pellets that never fired and counts a flight from the
  moment the pellet leaves.
- Deflected pellets are not scored, as before. The second visit had a deflecting
  boon.
- **The Cross's turn** ran from -19.7 to 19.5 degrees (fit) and -19.7 to 18.3 (held
  out). It is the same for all four pellets, and unrelated to the volley before
  (correlation 0.04 and -0.02). A player can read it once the first pellet flies,
  but the mod only logs it when a pellet dies.

## Worth

Measured by running the real `ShotView` with both models added in a scratch
subclass (each pellet's delay set by its FireIndex, no row before it leaves).

| Attack | Hits | HP | With a row at least 0.3 s before | HP |
| --- | ---: | ---: | ---: | ---: |
| Cone | 46 | 226 | 35 | 171 |
| Radial | 24 | 116 | 16 | 77 |
| Cross | 26 | 130 | 0 | 0 |
| All | 96 | 472 | 51 | 248 |

Lava took another 11 HP.

**The wall gate drops pellets that fly on.** It dropped 421 pellets, and 367 of
them lived more than 0.15 s longer (median 1.7 s and 1.5 s in the two visits).
12 of the 70 Cone and Radial hits came from pellets dropped this way. The polygons
crossed most are low tombs (`AsphodelTerrainTomb04`), a gable, and
`_Impassable_Tile64IsoUnitsOnly`, whose name says it stops units only. It errs on
the safe side of hard rule 5, but it hides real shots. The gate also ignores the
maps' `stops_projectiles` mark, which is false for most of the polygons these
pellets crossed (Antigravity's review).

**Is there a gap?** He was hit at up to 71 units from a pellet's centre (p90 63 and
65), so a spot counts as clear if every pellet stays more than 70 away. Moves:
standing, or walking in 16 directions at 540 units a second, off lava and
obstacles. A dash was tried for its distance only, not its invulnerability.

| Pellets within 400 of him | Moments | A clear move for 0.7 s, fit / held out |
| --- | ---: | --- |
| 1 to 3 | 119 | 95% / 86% |
| 4 to 8 | 184 | 86% / 81% |
| 9 or more | 175 | 52% / 54% |

- So usually yes, but only about half the time in the thick of it.
- From 0.3 s before the 96 hits, 51 had a clear walk, knowing every pellet's path.
- Choosing only from the Cone and Radial pellets then in flight, 46 of 96 moves
  were clear up to the hit, and 35 stayed clear for 0.4 s after it. The rest ran
  into a Cross or a pellet not yet fired. This ignored the wall gate.
- Neighbouring lines are 20 degrees apart, so the gap is 0.35 times the distance.
  It is 140 wide, enough to stand in, only from about 400 units out.

## The two visits

| | Lost | Won |
| --- | ---: | ---: |
| Circle hits, HP | 59, 291 | 37, 181 |
| Time with a caster in view | 85 s | 54 s |
| HP lost a second | 3.41 | 3.35 |
| First caster dead after | 35.3 s | 12.1 s |
| Damage dealt by then (one caster has 1,275) | 3,225 | 1,940 |

**He lost HP at the same rate in both. The lost fight was longer.**

| Both visits | Time | HP a second |
| --- | ---: | ---: |
| Swinging | 33.0 s | 1.36 |
| Not swinging | 106.3 s | 4.02 |
| Nearest caster under 250 | 34.5 s | 1.94 |
| 250 to 400 | 32.3 s | 5.26 |
| 400 to 650 | 69.3 s | 3.39 |
| 4 casters alive | 43.3 s | 4.50 |
| 1 caster alive | 30.2 s | 2.12 |

- How fast he moved made little difference: 3.0 to 4.1 HP a second whether nearly
  still, slow or fast, measured over half a second.
- 73 of the 96 hits came from the second or a later volley of a burst.
- The policy treats every volley as a Cone (`_circle_cone_threats`). Of the 294
  volleys, 98 were.

## Proposals

None is tested. The rates above are from two fights and are associations: he
swings when few shots are near him as well as the other way round.

1. **Close in and swing.** Weaker than first written, see "Corrections". Of the
   volleys started within 300 units of him, 7 of 9 Radials were cut short, losing
   73 of their 162 pellets, as were 4 of 12 Crosses and none of the 8 Cones. All
   were in the lost visit.
2. **Finish one caster before the next.** In the lost visit he had dealt 2.5
   casters' worth of damage when the first one died, in the won visit 1.5. Some of
   that is the sword hitting two at once. 151 tried a focus and discarded it for
   mixed replay results, so read that first.
3. **Step off a line after the first volley and stay off it.** The later volleys
   of a Cone or Radial burst follow the same lines: 50 of their 70 hits came from
   those. The rhythm of `firedAgo` (0.375, 0.3 or 1.35 s) tells the attacks apart
   from the second volley on, with information already on screen. It needs no
   shot rows and does not help against the Cross.

I would try 3, then 1, before shot rows. Rows could never warn of the Cross, which is
27% of the hits, and the wall gate needs settling first.

## Corrections after the review

- "All 9 Radials cut short, 90 pellets" was wrong: it counted deflected pellets as
  never fired. In the won visit the two Radials and two Crosses counted that way
  had been deflected. In the lost visit, one of the 7 (volley 9) has no sword swing
  just before it: the nearest started 0.15 s earlier.
- 1.36 against 4.02 HP a second depends on the window after a swing (0.55 s). With
  0.30 s it is 1.41 against 3.67, and within 250 units 1.33 against 2.42 (the review
  got 2.00 against 2.42 with its own cut).
- Over ten Circle visits (live084 to live098, 556 s), matched on casters alive and
  distance band, the hit rate near a swing is 0.35 of the rest (95% 0.21 to 0.60)
  with 0.55 s, and 0.44 (0.26 to 0.76) with 0.30 s. It is still an association: he
  also picks calm moments to swing.
- Before the first swing he lost 6.8 HP a second, but 10.0 in the lost visit and 2.5
  in the won one. Over the ten visits it was 5.5 against 3.2 afterwards, and
  matched the same way there is no difference (1.02, 0.80 to 1.30). The start is
  costly because all four casters are alive and he is at mid range.

## If rows are built

- Each pellet needs its own start: `Weapon.delay` set by FireIndex. A waiting
  pellet must have no row and must not start the 0.1 s wait.
- The death row of a pellet that never fired arrives before its start time.
- Keep the Cross out of the allow-list.

## Verification

- Full suite in 4 parallel parts with the real room maps: 2,818 passed, 23 skipped
  (before the one test added after the review).
  `pyflakes scripts agent`: clean.
- 13 planted faults in copies of the report script: all caught. The unchanged copy
  passes.
- The scores of every weapon in live096 (92) and live097 (64) are identical to
  main's.
- Not done: the check by eye against the clips (part C). The report now lists
  candidates for both attacks.
- Scratch scripts are in the ignored `runtime/analysis/175/`.

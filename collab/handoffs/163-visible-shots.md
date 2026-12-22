# 163: Telling the policy about enemy shots drawn on screen

Status: DONE (research), awaiting the lead's decision
Owner: Claude
Branch: `fix/163-visible-shots`

## Goal

Decide whether, and how, the policy could be told about enemy shots that are
drawn on screen, and what that would be worth.

## Context

162 hides the poses and launches of enemies out of view, so a shot fired from
there stays unknown once it is on screen. Data: live084 to live095 (13 logs,
608 room visits, about 32 runs, 4,662 hits, 18,365 HP lost).

## Scope

This file only. No policy, mod or game change. Scripts and outputs are in the
ignored `runtime/analysis/163/`.

## Short answers

1. **No live position.** No script call can return one, because projectiles have
   no script id. Checked in the scripts, the installed executable and the logs.
2. **Dead reckoning fits most plain shots.** For normal Witches, Spreaders,
   Dracons, Gorgons and Hydra darts the predicted shot is a median 16 to 53
   units from the hero's centre at the recorded hit. It fails for saws,
   splitter fragments and random spread.
3. **Rule 5:** defensible only behind gates, because the estimate starts from
   a launch the player did not see. The lead decides.
4. **Value, upper bound:** 575 hits and 3,232 HP (17.6% of all HP lost) came
   from straight or homing shots whose shooter was out of the inset. In 569 of
   them the shot was in the inset for at least 0.3 s.
5. **Recommendation: probe first**, as logging in the next live session, then
   build for Spreader, Dracon, normal Witch, Gorgon and Hydra darts if it passes.

## 1. Engine calls

`docs/plan.md` and `docs/game_state_reference.md` section 3 are still right.
Paths are under `Content/`. Addresses are in the installed x86_64 executable,
read statically as in `docs/knowledge/room_geometry.md`.

| Route | Finding | Evidence |
| --- | --- | --- |
| Calls with an id (`GetLocation`, `GetDistance`, `GetAngle`, `GetVelocity`, `IdExists`) | Ids resolve through the world's table of units and obstacles. Projectiles are never added to it and keep the default id -1. | `World::GetActiveMapThings` `0x1001d9030`. `AddActiveMapThing` `0x1001d6880` is called only for map things, enemy units and obstacles. `Thing::Thing` sets -1 at `0x10022b8e7` |
| `GetIds`, `GetClosestIds`, `GetIdsByType` | Some projectiles have a `GroupName`, such as `Standing` or `FX_Standing_Add`, but it only sets the draw group. The lookups read the same world table and its group index. | `Game/Projectiles/EnemyProjectiles.sjson:1752`; `Thing::AddToGroup` `0x10022e910`; `GetActiveMapThingsByType` reads `0x3a0` of the world |
| `ProjectileExists`, `ExpireProjectiles`, `NotifyOnProjectilesDead` | Take names, not ids. The first says only that one exists. The second deletes shots, so it is forbidden. | `Powers.lua:1492`, `Combat.lua:1467`, `EnemyAI.lua:2416` |
| `GetProjectileProperty` | Weapon data of a unit, not a live shot. | `CombatPresentation.lua:3643`, `TraitScripts.lua:1817` |
| `SetThingProperty` with `AllProjectiles` | Reaches live shots, but only writes. Forbidden. | `CombatPresentation.lua:2199` |
| `OnWeaponFired` | Weapon, projectile name, volley, owner. No shot id, position or pellet angle. | `Combat.lua:2259`; `Weapon::PostFire`, keys near `0x100253b0f` |
| `NearbyDangerId` on a dash | Non-zero when a unit or shot is near. For a shot it is an internal number (field `0x384`), not the script id (`0x4c`). | `Powers.lua:906`, `:1012`; `0x1002542a0` |
| `OnHit`, `OnDodge`, `OnProjectileReflect`, `OnProjectileBlock` | Names, and for hits the volley. No position in flight. | `Combat.lua:1`, `:23`, `:64`, `:2614`; `0x100042fda` |
| `OnProjectileDeath` | `LocationX/Y`, `Angle`, `FireIndex`, `ProjectileVolley`, `IsDeflected`, at death only. | `Combat.lua:2807`; `0x100043937` to `0x100043fb5` |
| Collision events | The scripts treat collider and collidee as units or obstacles. | `Combat.lua:1542`, `:1567`, `:1586`, `:1603` |
| `AttachedAnim` (light, shadow) | An animation, not an object with an id. | `EnemyProjectiles.sjson:260` |

Log check: spawned units are numbered from one counter. In 1,333 pairs of
successive ids with shots fired in between, the gap was no larger than the
number of shots in 1,306. In one case 176 launches lay between 1000003 and
1000004. Shots do not use those ids.

The static reading is strong evidence, not a live test. Part A of the probe
confirms it.

## 2. Dead reckoning

Model: owner position and angle at launch, `BarrelLength`, pellet fan, `Speed`,
`Acceleration`, `MaxSpeed`, `Range`, `Fuse`. Homing shots turn towards the
hero's recorded position by at most `MaxAdjustRate`. "Distance" is predicted
shot to hero centre at the recorded hit, so a perfect prediction gives roughly
the two bodies' radii, not 0. The best pellet of the best launch counts. The
control launches the same shots 0.3 s later: where it also fits, the match
proves little.

| Weapon | Type | Hits | Distance median / p90 | Within 80 | Control within 80 |
| --- | --- | ---: | ---: | ---: | ---: |
| `LightRangedWeapon` (Witch) | straight | 95 | 53 / 65 | 100% | 3% |
| `LightRangedWeaponElite` | straight, `Spread` 20 | 232 | 54 / 98 | 78% | 32% |
| `SpreadShotWeapon` (Spreader) | straight, 5 pellets | 171 | 46 / 71 | 95% | 18% |
| B_MiniBoss02 cone | straight, volley | 152 | 24 / 56 | 99% | 89% |
| B_MiniBoss02 radial | straight, volley | 95 | 39 / 98 | 83% | 78% |
| B_MiniBoss02 cross | straight, `Spread` 40 | 74 | 70 / 131 | 59% | 55% |
| `HarpyBeam` (Megaera) | straight, `Spread` 5 | 45 | 41 / 124 | 69% | 27% |
| `BloodlessWaveFistWeapon` | straight, wide hitbox | 39 | 87 / 200 | 44% | 0% |
| `RangedBurrowerWeapon` (Dracon) | homing | 120 | 31 / 56 | 100% | 13% |
| `RangedBurrowerWeaponElite` | homing | 65 | 36 / 58 | 100% | 66% |
| `HydraDart` | homing, `Spread` 45 | 58 | 42 / 66 | 97% | 12% |
| `FreezeShotWeapon` (Gorgon) | homing | 80 | 16 / 39 | 100% | 52% |
| `FreezeShotSpread` (Megagorgon) | homing, 6 pellets | 103 | 18 / 46 | 100% | 3% |

- **Straight against homing.** Homing is as accurate as straight if the turn is
  modelled. Without it, the share within 80 falls from 100% to 70% (Dracon),
  97% to 55% (Hydra) and 100% to 59% (Gorgon).
- **Hits are a biased sample:** they hold only shots that reached the hero.
  So 4,811 launches of eleven weapons were also flown forward. For shooters out
  of the inset, contacts predicted on a clear path were: 275 hit, 105 did not,
  20 fell in a dash and 17 within 0.6 s of another hit. Hit against no hit is
  72%.
- **Walls.** Where the path crossed a wall polygon that stops projectiles, 25
  hit and 48 did not (34%). Walls matter, and the polygons are imperfect
  (breakable cover is one likely reason).
- **Spread** is random per shot and not exported: elite Witch, miniboss cross.
- **The miniboss volleys cannot be judged.** The log has the projectile name but
  not the weapon, and the fan is so dense that the control fits too.
- **Fails:** Alecto's saws (they bounce for 12 s), `SplitShotWeapon` (many hits
  look like fragments; `splitShots` already covers the pop), Theseus' returning
  spear.
- **Not measured:** deflected shots (nothing in the logs marks one in flight),
  shots cut down by the hero, and lobs, which need the drawn landing decal.

## 3. Hard rule 5

**For.** The rule allows projectiles that a human can see. A shot in the inset
is drawn, and its direction and speed are plain after a few frames. Speed and
turn rate are constants a player learns. 162 set the precedent of using an
unseen age only to decide what may pass.

**Against.** The input is an unseen launch. For the weapons tested, launch
comes a median 0 to 0.7 s before the shot enters the inset, so an ungated row
gives advance warning. It is also an estimate: a shot that died on a wall would
be reported although nothing is drawn, and one hidden by effects would be
reported exactly. The rule says hidden values are never policy input, and a
strict reading rules this out whatever the gates.

**Gates that would make it defensible, all of them:**

1. Rows only while the estimate is inside a smaller box, 810 by 350, so an
   error of about 100 units still leaves the shot on screen.
2. First row after 0.1 s in that box. Nothing about a shot before then, not
   even a count.
3. A row holds kind (as the sprite shows), position to the nearest 25 units,
   direction to the nearest 10 degrees, and time since first shown. Never the
   shooter, launch time, launch point, volley or remaining life.
4. Drop it at the first wall polygon, on `OnProjectileDeath`, on a deflect, at
   the end of range or fuse, and on any room change. Never bring it back.
5. Only weapons that pass the probe. Nothing for unmodelled spread.
6. The raw launch stays in `info`. One filter next to `CueView` makes the rows,
   and a test proves that the policy sees no launch field.

My view: with all six it is close to what a player sees and no better timed.
Without 1, 2 and 4 it is not honest. Effects hiding a shot stay unsolved.

## 4. Value

A hit is matched to the launch that predicts it best. "In" and "out" are the
shooter's place at launch against the `CueView` inset (910 by 450). "0.3 s"
means the shot was in the inset for at least the last 0.3 s before the hit.
Cells are hits / HP.

| Kind | Shooter in | of which 0.3 s | Shooter out | of which 0.3 s | Out of 1067 x 600 too |
| --- | ---: | ---: | ---: | ---: | ---: |
| Straight | 782 / 3,903 | 571 / 2,838 | 397 / 2,212 | 395 / 2,187 | 153 / 936 |
| Homing | 582 / 2,567 | 446 / 2,139 | 178 / 1,020 | 174 / 989 | 77 / 484 |
| **Both** | **1,364 / 6,470** | **1,017 / 4,977** | **575 / 3,232** | **569 / 3,176** | **230 / 1,420** |
| Lobs (rough match) | 183 / 981 | 180 / 963 | 51 / 155 | 50 / 154 | 22 / 42 |
| Beams (1 HP ticks) | 940 / 946 | 881 / 887 | 495 / 495 | 460 / 460 | 106 / 106 |

A further 5 straight or homing, 16 lob and 12 beam hits had no launch in the
log. Beams are drawn rays, not shots in flight, and need their own answer.

| Straight and homing, by shooter | In | In, 0.3 s | Out | Out, 0.3 s |
| --- | ---: | ---: | ---: | ---: |
| B_MiniBoss02 Spreader | 191 / 940 | 187 / 922 | 130 / 640 | 129 / 635 |
| Dracon | 101 / 693 | 86 / 588 | 84 / 572 | 84 / 572 |
| Witch | 224 / 1,083 | 141 / 698 | 103 / 506 | 103 / 506 |
| Spreader | 102 / 491 | 102 / 491 | 69 / 344 | 69 / 344 |
| Wave Maker | 25 / 169 | 22 / 152 | 45 / 310 | 45 / 310 |
| Hydra darts (`HydraDart`) | 31 / 207 | 22 / 148 | 27 / 180 | 27 / 180 |
| Splitter | 54 / 238 | 33 / 175 | 26 / 146 | 26 / 146 |
| Ballista (`ArcherTrap`) | 1 / 19 | 1 / 19 | 7 / 140 | 7 / 140 |
| Pitcher | 11 / 107 | 10 / 97 | 10 / 94 | 9 / 84 |
| Hydra roar | 13 / 134 | 4 / 44 | 7 / 71 | 7 / 71 |
| Gorgon (plus the petrify) | 52 / 102 | 52 / 102 | 28 / 56 | 28 / 56 |
| Megagorgon | 227 / 417 | 131 / 255 | 14 / 28 | 14 / 28 |
| Others | 332 / 1,870 | 226 / 1,286 | 25 / 145 | 21 / 104 |

The ten rooms with the most HP lost to out shots (straight, homing and lobs):

| Room | In | In, 0.3 s | Out | Out, 0.3 s |
| --- | ---: | ---: | ---: | ---: |
| B_MiniBoss02 | 211 / 977 | 207 / 959 | 138 / 653 | 137 / 648 |
| B_Combat07 | 35 / 180 | 34 / 173 | 60 / 310 | 60 / 310 |
| B_Boss01 | 85 / 542 | 54 / 316 | 46 / 298 | 45 / 297 |
| B_Combat03 | 32 / 191 | 29 / 167 | 44 / 234 | 44 / 234 |
| B_Combat05 | 49 / 132 | 49 / 132 | 37 / 218 | 36 / 208 |
| A_Combat08B | 27 / 135 | 18 / 90 | 32 / 158 | 32 / 158 |
| C_Combat14 | 1 / 5 | 1 / 5 | 18 / 156 | 18 / 156 |
| B_Combat09 | 58 / 308 | 58 / 308 | 30 / 152 | 30 / 152 |
| B_Combat02 | 30 / 160 | 29 / 153 | 22 / 127 | 22 / 127 |
| A_Boss01 | 48 / 196 | 25 / 104 | 20 / 95 | 20 / 95 |

How to read it:

- Asphodel holds 414 of the 575 hits, Tartarus 122, Elysium 39. B_MiniBoss02
  alone holds 130.
- Out shots were in the inset a median 0.99 s before the hit (p10 0.59 s).
- In 488 of the 575 the shooter was more than 450 units above or below, and in
  345 it was still inside 1067 by 600, mostly in the picture according to 162.
  Much of the loss comes from the inset's height, not from unseen shooters.
- Several launches often fit one hit. All plausible ones were out for 510 of
  the 575 (2,895 HP). Another 52 hits (264 HP) counted as "in" might be out.
- **It is a ceiling.** These logs were recorded before 162, when the policy
  could read off-view launches, and it was still hit. Shooters in the inset, with
  their pose visible, still cost 6,470 HP.

What the section 3 gates leave of the 575 (each row also applies those above):

| Step | Hits | HP |
| --- | ---: | ---: |
| All out hits | 575 | 3,232 |
| Prediction within 80, no saws or splitters | 459 | 2,490 |
| No wall on the predicted path | 436 | 2,357 |
| At least 0.4 s in 810 by 350 (0.1 s delay, 0.3 s to react) | 411 | 2,189 |
| Same, without B_MiniBoss02 | 307 | 1,677 |

The proposed first weapons (Spreader, Dracon, normal Witch, Gorgon,
`HydraDart`) hold 228 of these hits and 1,228 HP: 6.7% of all HP lost, about 38
HP per run before any dodge fails.

## 5. Recommendation: probe first

The offline fit is good enough to justify a probe, not a policy input: it is
anchored only on shots that hit, with no check that the shot was drawn there.
The probe is logging in a session that runs anyway. If the lead reads rule 5
strictly, drop it now and skip the probe.

### Probe (read-only, next live session, not run)

Added to the bridge, all output in `info.probe163`, never in `obs`. Every call
is in `pcall`. No engine write, no `ExpireProjectiles`, no `SetThingProperty`,
no `wait` in a handler. Remove it after the session.

**A. Ids (settles section 1).** On the first 20 snapshots, at least 1 s apart,
in which an enemy `LightRangedWeapon`, `SpreadShotWeapon` or
`RangedBurrowerWeapon` launch is 0.1 to 0.4 s old:

```lua
row.exists = ProjectileExists({ Names = { shot.name } })
row.byType = GetIdsByType({ Name = shot.name })
for _, group in ipairs({ "Standing", "FX_Standing_Add", "FX_Standing_Top", "FX_Add_Top" }) do
  row[group] = {}
  for _, id in pairs(GetIds({ Name = group }) or {}) do
    if GetName({ Id = id }) == shot.name then table.insert(row[group], id) end
  end
end
row.volleyIsId = shot.volley ~= nil and IdExists({ Id = shot.volley })
```

Also record once per event type the sorted key names and value types (not the
values) of `triggerArgs` in `OnWeaponFired`, `OnProjectileDeath` and
`OnProjectileReflect`, and `NearbyDangerId` with `IdExists` for it on the hero's
first 50 dashes. Expected: `exists` true in most rows and every list empty. If
`byType` or a group returns an id, log `GetLocation({ Id = id })` in the next
five snapshots: that would replace dead reckoning altogether.

**B. Launch and death rows (settles section 2).** For enemy owners only:

- launch: `t`, `triggerArgs.name`, `ProjectileName`, `Volley`, owner id, name,
  position and angle, hero position;
- death: `t`, `name`, `WeaponName`, `ProjectileVolley`, `FireIndex`,
  `LocationX`, `LocationY`, `Angle`, `IsDeflected`, `AttackerTable.ObjectId`,
  and whether `triggeredById` is the hero.

Keep 256 rows of each for 6 s (today: 32 rows, 2 s). Join on owner, volley and
`FireIndex`. This measures misses as well as hits, gives true pellet angles, and
shows whether wall and range ends raise a death event.

**C. Drawn check.** For 30 launches from outside the inset, ten each of Witch,
Spreader and Dracon, compare the clip frames 0.1 s and 0.3 s after the predicted
entry with the predicted point, using the camera model in `camera_view.md`.

**Pass, per weapon, on at least 50 deaths (20 not on the hero):** median error
at death at most 40 units and p90 at most 80; at most 5% of shots still alive in
the estimate 0.1 s after their death event; and in C the shot drawn within 100
units in at least 9 of 10.

### If it passes

1. `ShotView` next to `CueView`: launch and death rows in, gated `shots` out.
   Start with Spreader and Dracon (most HP after the gates), then normal Witch,
   Gorgon and `HydraDart`. Add the miniboss once its weapon name is logged.
   Leave out elite Witch, saws, splitters and the cross.
2. Feed it to the policy's threat checks as moving circles. The dodge logic is
   the real work: `obs.shots` alone wins nothing.
3. Tests: no launch field reaches the policy; no row before 0.1 s in the box;
   none after death, wall or range end; mirrored rooms; two shots of one owner;
   a deflected shot. Then replay live084 to live095, and compare hits per launch
   from outside the inset in the next batch.

A cheaper lever is the inset's height, which needs no estimate. 162 found that
the top edge crops bodies, so only the bottom could be extended.

## Measured and inferred

- **Measured** from the logs: hits, HP, launches, hero and shooter positions,
  unit ids.
- **Read statically**, not run: the engine table in section 1.
- **Inferred:** predicted positions, which launch caused a hit, time in the
  inset, wall crossings. "In the inset" is a box around the hero, not a check of
  the picture.
- **Unknown:** whether each shot was drawn where predicted, deflection, how many
  of these hits the policy would dodge.

## Verification

- `extract.py` (all 13 logs), `ids.py`, `acc.py`, `phantom.py`, `value.py` and
  `gates.py` in `runtime/analysis/163/`, each run with
  `nice -n 19 /opt/miniconda3/envs/hades/bin/python` (`ids.py` without `nice`).
  All 508 visits with shots aligned to the room geometry.
- pytest and pyflakes: not run, since no code changed.
- The game, its files, the saves and the installed mod were only read.

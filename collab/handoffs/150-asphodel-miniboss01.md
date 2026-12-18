# 150: Asphodel mini-boss B_MiniBoss01 (Megagorgon and Dire Skull-Crusher)
Status: DONE (offline)
Owner: Claude (implementation)

## Goal

Cut the HP that `B_MiniBoss01` takes before the Hydra by fixing its largest avoidable source that has a drawn cue, without losing damage output.

## Damage breakdown

`B_MiniBoss01` runs `MiniBossHitAndRun` (`Scripts/RoomDataAsphodel.lua`): one `HitAndRunUnitElite` (Megagorgon) and one `CrusherUnitElite` (Dire Skull-Crusher) (`Scripts/EncounterData.lua`, `Game/Text/en/HelpText.en.sjson`). I streamed live084-live092, cutting live092 at a fixed byte offset because it was still being written. The room appears only in live087, live089 and live090. The hits were deduplicated as in `runtime/analysis/123/dmg.py` and match `damage_taken` in `episodes.jsonl` (125, 143 and 87).

| Visit | Touchdown | Gorgon spray | Gorgon spread | Lava splash | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| live087 ep 14 (left on 12) | 70 | 33 | 22 | 0 | 125 |
| live089 ep 32 (left on 37) | 32 | 54 | 54 | 3 | 143 |
| live090 ep 17 (left on 20) | 32 | 10 | 39 | 6 | 87 |
| **Total** | **134** | **97** | **115** | **9** | **355** |

**Megagorgon, 212 HP.** It fires `FreezeShotSpray` (five shots) and `FreezeShotSpread` (six shots 20° apart) after a drawn 0.5 s pose (`EnemyMedusaHeadFireHitAndRun`, `Scripts/WeaponData.lua`). The projectile `FreezeShotNonHoming` is homing (speed 450, MaxAdjustRate 75), does 2 damage and applies `FreezeStun` (petrify, 6 s; `Game/Projectiles/EnemyProjectiles.sjson`). The damage came in 52 petrify chains of 1-12 HP each (mean 4), started at every range from 71 to 676 units and during every kind of action. The obs carries no projectile positions, only the caster's pose, `firedAgo` and angle, and the shots home. I found no single cue-based fix, and the source is still open.

**Dire Skull-Crusher touchdown, 134 HP.** `SkyAttackerAI` (`Scripts/EnemyAI.lua`) lifts the Crusher, teleports it onto the hero, follows the hero while its sky shadow fades in, then draws the `FallingCrusherShadow` fx and lands. `CrusherUnitTouchdownElite` has DamageRadius 420 and DamageRadiusScaleY 0.6 (the regular Crusher's is 380), so it hits an ellipse that reaches 420 east-west but only 252 north-south.

- All 8 touchdown hits came 0.60-0.73 s after a drawn shadow. Across all 27 shadows (`cues.py`), hits came at an elliptical distance of 87-412 at about 0.6 s and misses from 420 upward.
- The policy treated the cue as a 380 circle (`_WHIRL_RADIUS`). It dashed "away" from a Crusher standing 0-80 units off the hero, mostly east or west, and stopped once it was 380 away in a straight line. It was hit at 403, 407 and 412.
- In one case it walked back in after the 0.5 s fx ended but before the blast landed: 396 at 0.50 s, then 356 when hit.
- Petrify set up 86 HP of touchdown damage: the hero was petrified within 1 s before the hit. In 3 hits it stayed stone until 0.42-0.52 s after the cue.

## Change (`agent/policy/heuristic.py`)

- New `_touchdown_reflex`, run before the generic wind-up reflex. It applies to `CrusherUnit*` with a drawn `FallingCrusherShadow`:
  - **Footprint:** an ellipse of radius 420 for the Elite and 380 for the regular Crusher, y scaled by 0.6, plus a margin of 40.
  - **Memory:** the footprint is kept from the drawn shadow until 0.75 s after the cue started, in the same room, while the Crusher is still in the obs. The shadow fx ends about 0.15 s before the blast lands.
  - **Escape:** the five best headings are ranked by how far out of the ellipse a 300-unit dash lands (capped, so any landing well clear counts the same), then by how close they are to the heading away from the Crusher. Headings that fail `_guard_lava`'s own dash test go last, so the lava pass no longer turns a north dash by angle. It dashes once per cue, then walks, as the whirl branch did.
  - **Hold:** between the footprint and 40 units outside it, the hero stands still, as before.
- `_windup_escape_zone` returns the same ellipse for the chariot or stall guard.
- The bridge and mod are unchanged, and there are no new globals. The policy reads only `obs`: the drawn fx, its age and the Crusher's position.

## Open-loop replay (`runtime/analysis/150/replay.py --full`)

The baseline is origin/main `ccbd9c4`, compared with this branch. Both get the same recorded observations and frames and are fed the recorded applied inputs. Stall inference is on.

| Visit | Changed / decisions | Swings old → new | Longest no-swing run old → new | Shadow dashes landing outside 420 |
| --- | ---: | ---: | ---: | ---: |
| live087 ep 14 | 65 / 522 | 113 → 118 | 25 → 25 (2.9 s) | 1/11 → 10/11 |
| live089 ep 32 | 20 / 464 | 97 → 100 | 31 → 31 (4.2 s) | 5/7 → 5/7 |
| live090 ep 17 | 42 / 314 | 63 → 67 | 32 → 32 (3.3 s) | 4/7 → 7/7 |
| **Total** | **127 / 1300** | **273 → 285** | unchanged | **10/25 → 22/25** |

**Outside the room:** 234 of 130,512 combat decisions changed across live084-live092 (live085 has no inputs). All of them are in Asphodel visits where a regular Crusher fought (live084 B_Combat07, live087 B_Combat04/06, live089):

- 202 come while a Crusher is in the obs, from the same fix for the regular 380 × 0.6 touchdown. That attack also cost 48 HP in B_Combat04/06/07 (`runtime/analysis/144/hits.jsonl`).
- 32 come later in the same live087 B_Combat04 visit, 0.05-22 s after the Crusher was last listed (it leaves the list while airborne). These are walk headings only, with IDLE in both policies, from per-visit state that diverged after the earlier changed Crusher decisions.

No decision changed in any visit without a Crusher.

**What the replay does and does not show:** it measures the decisions taken on the recorded trajectory. The dash-landing metric scores each policy's own dash during a drawn shadow against the 420 ellipse. Live HP saved is unverified. Three dashes still land inside 420:
- live087 frame 22689, at 349, the same heading in both policies;
- live089 frame 35353, at 417 (old 401);
- live089 frame 35757, at 416, the same heading in both policies.

In all three the north and south headings were turned or ranked lower by the terrain and lava checks. I did not isolate which check did it.

## Verification

- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2146 passed, 23 skipped.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` and `git diff --check`: clean.
- `tests/test_asphodel_crusher.py` (9 tests through `policy.act`) covers the north and south dash, the escape from the 400 east-west edge, the ellipse guard for the Elite and the regular Crusher, the memory after the fx ends, forgetting it on a room change, and one dash per cue. 6 of the 9 fail on origin/main: it dashes west, `[5, DASH, 0]`, and holds at 400.
- The scratch scripts are in the main checkout's `runtime/analysis/150/`: `extract.py`, `breakdown.py`, `cues.py`, `chains.py`, `replay.py` and `full.txt`. The game was not touched.

## Open

- The Megagorgon's petrify chains (212 HP) are the larger source. Dodging homing shots probably needs projectile positions, which are drawn and so allowed by rule 5, exported read-only by the mod, or a dash timed to the 0.5 s pose. Petrify also sets up most touchdown hits.
- The 300-unit north-south dash geometry is the policy's `combat_direction` model. A live check should confirm the vertical escapes clear the ellipse.

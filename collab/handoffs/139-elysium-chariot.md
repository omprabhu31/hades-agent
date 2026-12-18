# 139: Nemean Chariot ram avoidance

Status: DONE
Owner: Codex
Base: `80f5c04` (integration)

## Live085b measurements

`runtime/logs/live085b.jsonl` supplies visible positions, facings and pose ages.
The run's `inputs.jsonl` supplies applied controls. The damage and ram owner
ledgers were used only to label the analysis. C_Combat08 ended at 17.7 game
seconds in the episode summary. The table's seconds use the bridge log's wall
clock from the first combat observation. Positions are in world units. Relative
facing is the hero's displayed angle minus the Chariot-to-hero bearing, wrapped
to ±180°. It describes where the hero was facing. The applied controls record
the movement separately.

| First pose frame (wall s) | Chariot ID suffix | Hero (x, y) | Chariot (x, y) | Hero angle / bearing / relative angle | Distance | Applied input and subsequent movement | HP lost |
| --- | --- | --- | --- | --- | ---: | --- | ---: |
| 37829 (2.77) | 2 | 9700.4, 16652.6 | 9317.2, 16545.4 | 179.9° / −15.6° / −164.5° | 397.9 | Dashed down-left, held it to the wall, reversed up-right at 37850 while the pose was still drawn, then turned back towards the Chariot. | 19 at 37868 |
| 37891 (6.29) | 1 | 9288.2, 16682.4 | 8989.1, 16432.7 | 12.6° / −39.9° / +52.5° | 389.6 | Dashed and walked up-right, reversed down-left at 37906 after the pose dropped. | No assigned hit |
| 37914 (7.50) | 2 | 9617.6, 16528.1 | 9362.0, 16662.4 | 206.6° / +27.7° / +178.9° | 288.7 | Dashed down-right, turned left as distance exceeded the generic reflex range, dashed down and then attacked at 37936. | No assigned hit |
| 37976 (10.86) | 1 | 9927.8, 16841.4 | 9931.9, 16783.4 | 247.7° / −94.0° / −18.3° | 58.1 | Dashed and walked down-left, banked off the wall, then stood and attacked at 38004 after the pose dropped. | No assigned hit |
| 38028 (13.58) | 2 | 9250.9, 16960.8 | 9631.2, 16851.1 | 103.4° / −163.9° / −92.7° | 395.8 | Dashed down into the south wall, reversed up, then stood and attacked at 38040. | 13 at 38041 |
| 38046 (14.68) | 1 | 9305.2, 16995.1 | 9202.4, 16931.6 | 333.4° / −31.7° / +5.1° | 120.8 | Walked right with the previous dash still recent, then up-right, up and up-left as the Chariot turned. | 13 at 38058 |
| 38084 (16.84) | 2 | 9471.5, 16712.7 | 9357.7, 16979.1 | 221.4° / +66.9° / +154.5° | 289.7 | Dashed and walked up-left, reversed down-right after the pose dropped, then tried up-right as both Chariots closed again. | Likely fatal re-contact at 38132 |
| 38102 (17.81) | 1 | 9120.0, 16577.8 | 9418.9, 16826.2 | 270.0° / +140.3° / +129.7° | 388.6 | Dashed left, reversed at the wall, then moved down and dashed down-left. Stood and attacked at 38130. | Same ambiguous fatal frame |

The four ram hits total 64 damage and 62 HP lost. The last hit did 19 damage
with 17 HP remaining. Both Chariots fired at frame 38132 and the damage row
identifies the attacker only by name. Chariot 2 is the likely source based on
its proximity at 38130 (67 units versus 267) and its ram origin at 38132.
Count the final hit once. Multiple visible ram releases can follow a single
pose. For example, Chariot 2 had releases at 38095, 38105, 38123 and 38132
after its 38084 pose began.

## Implementation

The Elysium reflex uses the drawn pose and the current Chariot-to-hero line.
It favours a lateral heading using the calibrated keyboard movement vectors,
reuses a viable heading through the turn, and checks walls, pits, traps and
other active Chariots. Dash is reserved for a close ram with a checked path and
landing. When every checked route initially approaches a Chariot, a short
floor-safe walk favours more separation. The reflex yields to normal combat as
the Chariot stops pursuing. The existing policy handles attack range and
recovery swings. No bridge changes were needed.

### Review follow-up

After the pose vanishes, fast visible movement keeps the chase active within
the reflex's 600-unit reach and the documented 2.5 s cap from pose onset,
regardless of whether the Chariot is moving towards the hero. The 0.18 s turn
grace covers brief slowdowns across the same reach. Zero elapsed frames
cannot renew the motion evidence. The recorded Chariot 2 sequence from 38105
through 38112 now keeps the hero moving as the Chariot veers away, slows at
the wall and accelerates again.

Ram escapes use the existing ranged guard with the other drawn wind-up
zones included. Known lunge and area cues use their established geometry.
The Brightsword overhead uses a forward lane. A Longspear pose without a
recognised thrust cue uses an estimated leap corridor, and the Soul Catcher
uses a buffer at the visible swarm source. Those proxies cover a decision's
escape path during the pose. The replay cannot validate their release
geometry or projectile flight. If the shared guard redirects every candidate,
the highest-ranked candidate's checked replacement takes priority.

### C_Combat06

- Five `ShadeSwordWeapon2` hits cost 41 HP. The generic
  `ShadeSword_PreAttack` dodge was already active during parts of the chase
  (for example, up-right at 35234–35242 and down at 35378–35382). The old
  policy swung or reversed once the pose cleared. Hits at 34927, 35264 and
  35446 also immediately followed a new release with no matching charge pose
  in the preceding decisions. The available `firedAgo` field does not name the
  attack. A post-pose sword fix needs to distinguish the chained slash from
  other releases.
- The overhead cost 13 HP at 34965. The overhead pose is separate from the
  generic sword cue, and the agent stood still for the projectile while
  attacking another sword at 34956. A projectile lane needs its own flight
  window. The existing Wave-Maker timings are for another weapon.
- `SplitShotUnit` accounted for 91 HP across the visit. The full loss was 145
  HP including the swords. The Split Shot charge is visible, but the generic
  ranged dodge for the Doomstone's splitting pattern does not cover this unit.
  The applied input was a leftward approach/cast near frame 35477 and a
  down-left approach near 35642. Those frames contained six and seven
  damage rows, with 30 and 35 HP respectively. The child burst is a separate
  hazard from the parent trajectory. These traces do not validate a cheap
  change that safely handles both, so the Shade and Split Shot policies were
  left for separate work.

## Offline verification

```sh
nice -n 19 conda run -n hades python -m pytest -q tests/test_chariot.py tests/test_elysium.py tests/test_policy_heuristic.py tests/test_bridge_mod.py tests/test_navigation.py tests/test_unstick.py
nice -n 19 conda run -n hades python -m pyflakes scripts agent
git diff --check
```

483 related tests passed. The added cases cover the recorded turn at
38105–38112, concurrent Longspear thrust and Brightsword overhead cues,
retaining a checked replacement, and a zero-frame motion sample. Pyflakes
and the whitespace check passed.

For open-loop replay, matched each run's logged `action` frames to combat
`obs` rows, reset `UnstickPolicy` and `Navigator` on room visits, and supplied
the frame delta and normal-speed bank pulse guard. Compared the baseline and
patched policy on the same observations and ran each policy's proposed actions
through its own navigator. Stall inference was off because the recorded hero
cannot respond to counterfactual inputs. Inputs and damage ledgers were used
for frame selection and attribution only.

| Run | Biome | Room visits | Decisions | Changes before / after navigation |
| --- | --- | ---: | ---: | ---: |
| live084 | Tartarus | 33 | 12,760 | 0 / 0 |
| live084 | Asphodel | 13 | 8,349 | 0 / 0 |
| live085b | Tartarus | 22 | 7,556 | 0 / 0 |
| live085b | Asphodel | 7 | 5,082 | 0 / 0 |
| live085b | Elysium | 2 | 590 | 112 / 112 |

In the patched replay's 105 Chariot reflex decisions, the baseline requested
6 stationary decisions, 6 attacks and 11 dashes. The patch requested movement
on all 105, with 13 dashes and no attacks. At frames 38040 and 38130 it requested
up-left in place of the stationary attack before the hit. The C_Combat06 visit
had no decision changes.

Only one recorded visit contained Chariots. The replay uses the logged hero
and enemy trajectories, so it measures decision changes. It cannot establish
hit avoidance, survival, recovery damage, or how Chariots will track the new
inputs in a live game. No live session was run.

# 184: Lose less HP to the Bone Hydra's side heads
Status: DONE, merged (Antigravity and a Claude session cleared A, B, C and D at f818c8b), untested live
Owner: Claude (sub-agent)

## Goal
The agent loses far less HP to the Bone Hydra (B_Boss01). live101's three wins cost 280, 301 and 224 HP.

## Commits
Branch `feat/184-hydra-heads`, from 92afc16.

| Commit | What it does |
|---|---|
| 184 groundwork | Moves code into methods and remembers where each head stood at the last decision. No change in play: 0 of 14,872 replayed decisions differ. |
| 184A | The mod reports a coloured head's wind-up pose under its base name. The policy learns that a Lavamaker spits from the dart pose. |
| 184B | Dash out of the side Slammer's slam. |
| 184C | Dodge the Wavemakers' Roars across their lanes. |
| 184D | Dash across a Dartmaker's darts. |
| 184A, 184C and 184D "review" | What the reviews asked for. Revert each with its part, the review commit first. |

Each of A to D, with its review commit, was reverted alone from the tip, and applied alone on the groundwork. All eight cases apply without a conflict and pass `tests/test_hydra*.py` and `tests/test_bridge_mod.py`. Each part has its own test file.

## How it was measured, and what that is worth
- **Open-loop replay.** The recorded fights of live101, live100, live098, live096, live089 and live090 run through the whole policy with the room's map (14,872 decisions). The hero's recorded path does not change, so this shows which dashes are ordered and when. It does not show HP saved.
- The replay of 92afc16 gives the recorded button in 99.6 to 100% of the decisions of each fight in the four newer logs.
- **The coloured heads' poses are not in any log.** For A and C they were added to the rows from the scripts' durations (Roar 1.1 s, Lunge 1.5 s, spit 1.0 s, summon 1.0 s). Everything that depends on them is untested live.
- Ledgers in `info` (launches, damage) were used to add those poses and to score, never as policy input.
- "In time" below means a dash 0.03 to 0.45 s before the hit for Roars and 0.03 to 0.35 s before it for darts. Dash immunity is about 0.24 s, so an earlier dash counts only if it also ends outside the danger.

| Cumulative, with poses | Decisions changed by the part | Dashes in all |
|---|---:|---:|
| 92afc16, no poses | | 325 |
| + A | 843 | 291 |
| + B | 226 | 311 |
| + C | 476 | 320 |
| + D | 72 | 344 |
| Tip, after the review commits | 1,571 against 92afc16 | 347 |
| Tip, but no poses drawn | not recounted (489 before the review) | 379 |

The first rows are from before the review. The tip's replay also adds the Summoner's pose for its Crusher, which the first one had left out. Swings go from 1,595 to 1,641 with everything on. Of the 90 new dashes at the tip, 22 come before no hit; 68 old dashes go.

## A: the poses
- `SwapAnimations` in EnemyData.lua renames the poses of the orange, green, blue and purple heads, so `WindupNames` never matched them. The mod now maps the drawn name back. A name whose base is no cue adds nothing, and idle graphics are left out. It is the picture a player sees, for a pose the plain head already reports. In the game's scripts only Hydra heads are units with `SwapAnimations`.
- Most of the changed decisions are moves and idles. The dashes that go are mostly phantom slams: today the main head's spits and Roars are read as slams.
- The policy guard in this commit is needed. With the mod change alone, a Lavamaker's spit looks like darts and one live101 fight goes from 26 to 38 dashes.

## B: the side Slammer's slam
- Slam and bite open with the same fire cue. For a bite the head pulls back about 100 units within two frames; for a slam it stays or leaps at the hero. Measured: 26 of 26 slams at 0 or more, 104 of 106 bites under -30. The six slams and 34 bites of live098 and live100 were not used to choose the rule.
- **21 of 23 recorded slam hits get a new dash, 0.19 to 0.49 s before the blast** (22 of 23 at the tip with poses). live101: 18 of 18. The two missed without poses: live098 at 5621.58 has no safe landing, live100 at 2707.81 has no dash ready.
- Of the three slams that did not hit, two get a dash, one of them recorded already.
- Six of the landings are still inside the blast's edge, at 0.84 to 1.0 of its radius. He then walks on out.

## C: the Roars
- With the pose, a Roar is known at its fire cue. A side head without one is judged 0.1 s later by its pull-back: Roars net 60 to 80 units and bites 130 or more in the 34 Roars and 26 bites of live096 and live101 that the rule was fitted on. **They do overlap elsewhere:** a reviewer found 20 of 272 bite samples read as Roars, on eight logs not used for the fit. This replaces the rule that Roars and bites alternate.
- The waves are a zone that moves out. It is clear beside the fan, behind the head and once they have passed. The hero walks out if he can, and dashes when they are about 0.3 s away if he cannot. Out of the wide fan he takes a landing at least 0.4 clear (see "After the review").

| Recorded hits | Hits | Dash in time, with poses | Without poses |
|---|---:|---:|---:|
| Side Roar | 23 | 10 | 7 |
| Main, Roar2 | 5 | 4 | 0 |
| Main, Roar3 | 10 | 8 | 0 |
| Main, volleys | 9 | 4 | 1 |

- All but one of the 26 with poses are new. This counts only when a dash is ordered. It does not say that the dash avoids the hit: in a reviewer's closed-loop model the first version of C hardly helped against the main head's Roars (14.1 to 13.5 hits). Two new dashes answer a lane that did not hit.
- Of the 23 side Roars that hit, nine were never tracked. About eight of those heads were off screen or within the 250-unit edge margin, so the policy may not know of them.
- Some Roar3 misses are second hits about 0.3 s after the dash that dodged the first wave.
- **The weakest point:** against the wide fan (Roar3) he dashes in through the front or past the head. That a dash passes the head's body is not verified.

### After the review
- **Crusher.** The main Summoner's HydraCrusher has the Roar's pose too (WeaponData.lua:14350). The first version made a Roar of 6 of the 8 recorded Crushers. The Roar pose now counts only for Wavemakers: 0 of 8, and the dash comes before 3 of 3 Crusher hits, as on main.
- **Fan angle.** `ProjectileAngleOffsetScaleY` 0.65 (EnemyWeapons.sjson:927), read as a fan laid out on the foreshortened floor, gives 65.5 degrees either side facing up or down and 42.9 facing left or right. The arithmetic of the reviewer's reading is confirmed. The reading itself is not: the logs hold one angle per Roar, and every recorded fan hit fits both readings.
- **Behind the head.** Ground there counted as clear although the outermost wave passes beside it. It now has to be clear of that wave.
- **Landings.** The guard wanted a clearance of 1 for the whole landing range, so between 150 and 270 units no heading passed until too late. Out of the wide fan it now takes 0.4, if that is better than where he stands. The checks for lava, walls and other zones are unchanged. One of the new Roar dashes in the replay lands at less than 1.
- **First wave.** A cue timed just before the last pose row was read as a slam. Fixed, for the Lavamaker's spit in A as well.

A small model of one main-head Roar on open floor (my own, for comparing variants only, using the angle reading above; starts that take a hit):

| Start, hero free to act during the pose | First version | Now |
|---|---:|---:|
| Roar3, 60 to 100 units | 60 of 128 | 0 of 128 |
| Roar3, 160 to 250 | 111 of 256 | 10 of 256 |
| Roar3, 300 to 400 | 70 of 192 | 14 of 192 |
| Roar2, all | 26 of 576 | 0 of 576 |

If he stands still until the Roar is fired, Roar3 goes from 290 to 171 of 576. With the plain 55-degree fan in the model instead, it goes from 229 to 185, so the gain does not hang on the reading alone.

## D: the Dartmaker's darts
- It draws the plain dart pose, so this works without A. Its shots join the darts that the policy already tracks from the main head (155's proposal). That alone covers few hits.
- New here: within 300 units a shot hits as it leaves the barrel, so the dash goes by the rhythm he has seen, 1.6 s of pose and then five shots 0.6 s apart. These numbers are the script's and nothing was tuned.

| Fight | Launches | Hits | In time before | Tracking only | With the rhythm |
|---|---:|---:|---:|---:|---:|
| live101 / 83730 | 28 | 11 | 0 | 2 | 4 |
| live096 / 87518 | 33 | 16 | 1 | 1 | 6 |
| live089 / 66451 | 40 | 14 | 0 | 3 | 6 |
| live090 / 21072 | 5 | 3 | 0 | 0 | 1 |

- The two older fights were not looked at before the rule was written. 155 had fitted its flight model on live089.
- Against C alone, 29 dashes are new, 16 of them in time for a dart hit; 41% of all launches hit. Eight answer a shot that did not hit.
- The dash recharges in 0.85 s and the shots come every 0.6 s, so at best every other close shot is dodged.
- After the review, a pose that is older than 1.9 s, or whose darts have begun, is ignored. A reviewer saw 4 of 25 charges where a bite after such a pose was taken for a dart. My replay did not show it: its tracked darts all match a launch before and after the change (67 of 67). The table is unchanged.
- It is included because the brief's bar (hits covered against new dashes) is met. The reviewers should weigh that 155 left its half out for want of independent fights.

## The reviewers' figures (theirs, not rerun here)
- Without a pose, 20 of 272 bite samples were read as Roars, on eight logs that were not used for the fit.
- Slams were detected in 39 of 40 samples on live082, live083 and live086, with no false one in 192.
- Closed-loop model of live101's three fights, 12 seeds, for comparing variants only: 860 HP lost on main, 578 with everything, 649 with B alone. This was the version before the review commits.

## Lava and other rooms
- **No dash lands on lava:** the policy's own landing check (225 to 420 units, hero radius) holds for all 347 dashes with poses and all 379 without. Nine and ten of them cross lava in the air; it is nine today.
- **Outside the Hydra's rooms nothing changes.** The code runs only in `B_Boss` rooms. The 38 other combat rooms of live100, 33,058 decisions, replay identically before and after.

## Checks
- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 3,235 passed, 15 skipped, 1 xfailed.
- `python -m pyflakes scripts agent`: clean.
- 40 planted faults, all caught, each run with a fresh bytecode cache; a control without a fault passes. (The first round shared the cache, which can hide a fault of the same length.)

## Live check
Needs the mod installed from this branch. Look at at least three Hydra fights, two with a Slammer or a Wavemaker among them.

1. First the poses: `obs` should show `windup` rows `EnemyHydraRoarPreAttack`, `EnemyHydraRangedPreAttack` and `EnemyHydraLungePreAttack` on coloured heads, about as long as listed above. If they do not appear, A does nothing and C runs on its fallback.
2. Then the limits. They are proposals, not measured effects.

| Part | Recorded so far | Revert it if |
|---|---|---|
| A | | A pose appears for something not drawn, or dashes with no slam, Roar or dart near rise above live101's |
| B | 23 of 26 slams hit | More than half of at least 10 slams hit, or two dashes answer bites in one fight |
| C | About 289 HP in live101's three fights (183) | Roar HP per fight does not fall over three fights with a Wavemaker, or two dashes end against a head and are hit |
| D | 44 of 106 launches hit | More than 30% of at least 40 launches hit, or swings per minute fall by more than 5% |
| Any | | One of its dashes ends on lava |

## Open
- live HP saved is unknown until the live check.
- `windupLoop` finds no owner for a recoloured name, so a recoloured pose never counts as a loop. No Hydra pose needs it, and no test covers it.
- Two attacks at once with one dash: the nearer danger wins, the other can still hit.
- D's rhythm is a count from a drawn pose, which the 2026-12-22 instruction allows as this author reads it. Its tracked darts start only from a fire cue on screen, like the main head's.
- Noticed, not changed: a Dartmaker's pose can stay in `obs` for up to 9.5 s, past its 1.6 s (live101, live096, live089). Since the review the policy ignores it.

## Rechecks of f818c8b (the reviewers' figures)

Closed-loop model of live101's three fights, 12 seeds, for comparing variants only (0.65
angle scaling): 837 HP lost on main, 577 with everything, 622 without C, 580 if the poses
never arrive. Summoner fight 312 to 254, merged Slammer and Dartmaker fights 404 to 266.
The Summoner's Crusher made no Roar in 12 replayed fights, and no dash landed on lava.

- **C does not help against the main head's wide Roar.** In 68 of 144 he stood in the fan
  although a dash was ready, because no landing passed: 7.0 Roar3 hits a fight against 6.2
  on main. Idea, not tested: dash away over safe ground as the front arrives.
- In the one Wavemaker fight C saves 11 HP with the 0.65 scaling and costs 6 without it.
  Which one the game uses is not confirmed.
- Dashes of 250 units can still end inside the outer wave behind the head.
- Three planted faults in the mod's loop comparison survive the tests; no Hydra pose uses it.

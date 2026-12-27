# 286: the enemies that Hades calls up
Status: DONE (implementation), awaits review
Owner: Claude subagent (implementation); reviewed by Codex and Grok

## Goal
The rules he already has for a Chariot, a shield Shade, a Witch and so on also protect him when Hades calls up their strongest kind (`...SuperElite`) in `D_Boss01`.

## Finding
In the only fight with Hades so far (live119) his helpers were two `ShieldRangedSuperElite` and two `BloodlessNakedSuperElite`, then a `ChariotSuperElite` and two `ShieldRangedSuperElite`; the Chariot's rams cost 91 of the 627 HP lost.
Two gaps in the code:

- Rules bound to Elysium's rooms (`room.startswith("C_")`: `agent/policy/heuristic.py` about 3897, 4060 to 4080, 6314, 11662) do not run in `D_Boss01`. `_chariot_pursuit` is one, so the ram dodge was off although `_CHARIOTS` names the super elite.
- Rules bound to exact names do not know the super elites: `_BOW_SHADES`, `_LOUTS`, `_NUMBSKULLS`, `_BLOODLESS`, `_LUNGES`, `_SHIELD_ELITE`, `LightRangedElite` (three places), `_SPAWNER_PRIORITY`'s suffix, and in `agent/env/shot_view.py` the weapons of the shots.

Who can come (`EnemySets.lua:465`, `EnemiesHadesLarge` and `EnemiesHadesSmall`): `BloodlessPitcher`, `ShadeShieldUnit`, `ShadeSpearUnit`, `ShadeSwordUnit`, `ShieldRanged`; `ShadeBowUnit`, `PunchingBagUnit`, `LightRanged`, `BloodlessNaked`, `Chariot`,
`Swarmer`, `RangedBurrower`, `DisembodiedHand`, each with `SuperElite`. They are not the elites with more armour: several have weapons of their own (`EnemyData.lua`): `ShadeSpearLeapSuper`, `ShadeSwordOverheadSuperElite`, `ShadeBowRangedRapidSalvo`, `LightRangedWeaponSuperElite`, `SwarmerMeleeSuperElite`;
the shield Shade only has `ShadeHunkerDownElite`, the pitcher also lobs.

## What to do
1. For each of the 13: its attacks from the game's data (`WeaponData.lua`, `EnemyWeapons.sjson`, `EnemyProjectiles.sjson`: pose, wind-up, reach, speed, blows, spread), against the values of the rule for its elite. A table in this file, with file and line for each value.
2. Where a rule fits with the same or other numbers, let it know the name and the numbers. Where the attack is another one, the nearest existing form (lane, ring, circle, fan) if it is a few lines; otherwise say so here and leave it.
3. The room test: one named helper ("Elysium's fighters can be here") instead of `startswith("C_")` where the rule makes sense in his arena; leave alone what is bound to Elysium's maps (ballistas, the river). Say for each of the places which it is.
4. Hades' own attacks keep precedence: his rules are in `agent/policy/styx.py` (237, 281). A dodge from a helper must not walk or dash into a ring, a skull or his spin, and the other way round; both must go through the shared zones and landing checks.

Estimated shots (`ShotView`): do NOT add a weapon there. A weapon's shots reach the policy only after a live check (user instruction). List the super elites' weapons that would need it.

## Hard rules that matter
Only what is on the screen is policy input (never `info`); nothing about an enemy out of the picture except its last sight. In rooms other than `D_Boss01` nothing may change.

## Acceptance
- Closed-loop model with Hades and helpers (extend `tests/offline_hades_fight.py` or a script in `runtime/analysis/286/`): Hades with a Chariot, with two naked Bloodless, with a shield Shade, with a Witch pair; main against branch, 24 seeds each, HP lost a minute by weapon and damage dealt a minute.
  Wanted: fewer HP lost with each, and no more to Hades' own attacks beyond the spread.
- Replay of live119's `D_Boss01` visit: what changes and when (only with a helper there); a replay of two Elysium rooms and one Asphodel room changes nothing.
- Tests in `tests/test_hades_helpers.py`. Full suite and pyflakes clean.

## Live check (lead)
HP lost to helpers in fights with Hades (`runtime/analysis/hitsum.py LIVE D_Boss01 -v`), base 91 in one fight: two fights, pass at 60 or less each; revert if Hades' own attacks hit clearly more often while a helper is there.

## Table of the 13 helpers
ED `EnemyData.lua`, WD `WeaponData.lua`, EW `EnemyWeapons.sjson`, EP `EnemyProjectiles.sjson`, UN `Enemies.sjson`. "Rule" is what the policy had for the elite. Speeds in units a second.

| Helper | Its attack in the game's data | The rule for its elite | Now |
|---|---|---|---|
| Chariot (ED:3275, 3144; UN:2276) | Ram from 400 away, 0.5 s, box 20 to 160 ahead and 80 to each side, 19 HP (EW:363, EP:550); about 1054 measured in live119 | Same attack, 1100 | Same rule, now also in his room |
| BloodlessNaked (ED:4184, UN:807) | `BloodlessMelee` as the elite: 0.42 + 0.10 s, velocity 1800, -20 to 200 ahead, box 90 to each side at its front, 9 HP (WD:2443, EW:1744, EP:3331); live119: 26 to 262 units in the 0.15 s of the blow, 10 lunges | Lane -20 to 450 | Own lane, -20 to 500 |
| PunchingBag (ED:1121, UN:596) | `PunchingBagUnitWeapon` as the elite: 0.66 s, velocity 4000, 8 HP (WD:14165, EW:312, EP:497) | Lane of the Lout | Same |
| Swarmer (ED:856, UN:307) | `SwarmerMeleeSuperElite`: 0.5 s, velocity 3200 against 1800, 0.3 s, 10 HP against 3 (EW:88, EP:126) | Lane -40 to 580, Tartarus only | Own lane, -40 to 1010 |
| ShadeShield (ED:6722) | Only `ShadeHunkerDownElite`: 0.35 s, three waves 17 degrees apart on a floor flattened to 0.5, 300 + 1450/s, 1.0 s, 13 HP (WD:3356, EW:3659, EP:7095). No punch, no spin | Slam and punch chain | Same slam; the chain (`_SHIELD_ELITE`) does not apply |
| ShadeSword (ED:6887) | `ShadeSwordOverheadSuperElite`: 0.50 s, turns with him, 200 to 700 away, four waves 90 degrees and 0.04 s apart, 250 + 650/s, 900 long (the last is there 1.44 s after the first left), 13 HP (WD:3155, 3072, EW:2372, EP:4392) | None for the elite's two waves (WD:3124, EW:2365) | No rule: tried, does not pay |
| ShadeBow (ED:6403) | `ShadeBowRangedRapidSalvo`: pose 1.1 to 1.8 s, nine arrows, 0.35 + 0.1 s apart, each aimed anew, 3000, 10 HP (WD:3751, EW:2670, EP:5333) | Three arrows (WD:3697) | No rule: tried, does not pay |
| LightRanged (ED:1746) | `LightRangedWeaponSuperElite`: 0.25 s, one throw of three orbs 90 degrees apart, 570, 10 HP; an orb bursts when its fuse of 2.1 s or its way of 1200 ends, or on what it meets, into ten shards of 5 HP, which start 0.2 s after the burst (EW:1375, EP:2809, 2756). A throw every 6.5 to 7 s (cover 4.0, move 1.0 to 1.5, post attack 1.2: ED:1746) | Volley of three bolts, last at 0.55 s | No rule: tried, does not pay |
| BloodlessPitcher (ED:4822) | `BloodlessPitch` and `BloodlessPitchCurve` as the elite: 1650 - 450/s and 900 - 100/s, 10 HP (WD:2816, 2861, EP:3727, 3797); also a lob (WD:2669, EP:3562), a cluster (WD:2736) and a leap | Line of the ball (248), Asphodel only | No rule: tried, does not pay |
| ShadeSpear (ED:6570) | Only `ShadeSpearLeapSuper`: 0.55 s, turns with him while charging, touchdown radius 350, 10 HP (WD:4051, EW:2847, EP:6154) | Leap that does not turn (WD:3998) | Left: does not pay, see below |
| RangedBurrower (ED:3122) | The plain Dracon's `RangedBurrowerWeapon`: 550, homing 90 degrees/s, 7 HP (WD:14401, EW:1043, EP:1889) | Goes by the weapon's name | Nothing needed |
| DisembodiedHand (ED:675) | `DisembodiedHandGrabElite`: 0.30 s, velocity 350, 5 HP, holds 1.1 s (WD:14581, 14536, EW:5608, EP:11064) | General reflex by its pose | Nothing needed |
| ShieldRanged (ED:2884) | Does not attack him; blows itself up when alone (WD:14998) | None | Nothing needed |

## The places bound to Elysium (`startswith("C_")`)
Now through `_exalted_here()` (Elysium, or `D_Boss01`): only `_chariot_pursuit` (`heuristic.py:11712`).
Left to Elysium: the bow lines (`4083`, `4089`) and `_observe_longspears` (`3919`), because dodging the nine arrows and the leap does not pay there; the Splitters' steps and the flame-wheel guard (`4098`, `4102`) and the flame wheel's reflex (`6350`), because neither is among his helpers. Ballistas and the river were not touched. No spawner is among his helpers at Heat 0, so `_SPAWNER_PRIORITY` is left too.

## Report (after the reviews)
**What is left** (`agent/policy/heuristic.py` unless named)
- Rules for five helpers: the Chariot's ram (`11712`), and the lanes of the Lout, the Numbskull, the naked Bloodless and the shield Shade (`_HADES_LUNGES`, `739`), in `D_Boss01` only (`_lunge_of`, `4989`).
- The dash is kept for Hades: while a helper is there and a blow of his that only a dash avoids comes before the next dash would be ready, no dodge gets the dash, whichever rule it comes from (`_hades_first`, `7588`; `_dash_kept`, `11750`; `_protective_dash_ready`). They walk instead. `StyxFights.dash_for` (`styx.py:119`, `421`, `493`, `531`) says when that blow comes. His own due blow is answered before a ram (`12071`).

**Model** (`runtime/analysis/286/fight.py`): whole fights, two bars, 180 swings on Hades. The helpers come as in the game: twice, when his first bar falls to 2/3 and to 1/3 (`EnemyData.lua:22514`, `22526`), drawn from one large and two small kinds a fight, 500 points a call (`EnemyAI.lua:3425`, `3506`), each with its own health (at 189 a swing) and none coming again. Attack times are the game's; the Chariot and the Bloodless wait longer, to come near live119's gaps. HP lost in a fight, standard error in brackets.

The game's own draw, 144 seeds (300 to 347 and 400 to 495, not used before):

| | All | Helpers | Hades | Time to win, s | Swings on Hades a minute while helpers are there |
|---|---|---|---|---|---|
| main | 3205 (82) | 606 (49) | 2598 (58) | 257 (3) | 38 |
| branch | 3045 (77) | 474 (47) | 2571 (56) | 254 (3) | 38 |

Seed by seed: 159 HP fewer (se 72), 3 s shorter (se 2). In the 39 fights without one of the five kinds nothing changes. In the 105 others 219 fewer (se 98). The first 48 seeds alone showed no gain (+6, se 103), so the gain is small beside the spread.

One kind alone, 24 seeds (300 to 323), main > branch:

| Kind | All | Helpers | Hades | Time to win, s | Swings on Hades a minute, helper there | |
|---|---|---|---|---|---|---|
| Chariot | 2762 (149) > 2463 (137) | 205 > 145 | 2557 > 2318 | 249 > 250 | 26 > 31 | kept |
| naked Bloodless | 3186 (160) > 2473 (92) | 164 > 50 | 3022 > 2424 | 295 > 286 | 23 > 23 | kept |
| shield Shade | 3930 (198) > 2894 (136) | 1275 > 148 | 2655 > 2746 | 242 > 253 | 46 > 36 | kept |
| Lout | 3151 (192) > 2611 (157) | 137 > 33 | 3014 > 2578 | 319 > 275 | 24 > 31 | kept |
| Numbskulls | 3020 (177) > 2589 (125) | 393 > 27 | 2627 > 2563 | 291 > 296 | 22 > 19 | kept |
| Pitcher | 2832 (175) > 2972 (122) | 326 > 156 | 2506 > 2816 | 244 > 266 | 45 > 35 | taken out |
| sword Shade (12 seeds, 300 to 311) | 3783 (247) > 4155 (385) | 1121 > 506 | 2662 > 3649 | 259 > 383 | 42 > 24 | taken out |
| bow Shade (12 seeds, 200 to 211) | 5048 (309) > 6865 (1043) | 2517 > 1245 | 2532 > 5620 | 240 > 461 | 45 > 17 | taken out |
| the same, at most 45 degrees off his way | 5048 (309) > 5802 (293) | 2517 > 2554 | 2532 > 3248 | 240 > 268 | 45 > 40 | taken out |
| Witches (6 seeds, 200 to 205) | 3430 (382) > 4531 (641) | 824 > 725 | 2606 > 3806 | 230 > 313 | 45 > 32 | taken out |

These four fail for one reason: they keep him walking, the fight lasts longer, and Hades takes more than the dodge saves. The spear Shade's leap was left out before, on HP a minute only; it was not measured anew.

**Against live119** (one fight, 186 s, not won: 627 HP lost, 91 of them, 15%, to a helper, all by the Chariot's rams). In the model main loses 19% to helpers, but about 750 HP a minute in all against about 200 live: the model's Hades is far harsher than the real one, so only the comparison of the two policies counts, not the size. Attacks a minute while there: Chariot 13 to 14 (live gaps 3.1 to 6.7 s, mean 4.9), Bloodless 15 to 16 (live gaps 1.9 to 6.5 s, mean 3.8).

**Replays** (`dump.py`, `diff.py`, wall clock held still): live119's `D_Boss01`: 146 of 1755 decisions differ, all with a Bloodless (50) or the Chariot (96) there. Three more recorded hits would have met a dash (a cast of 25, two rams of 16), none fewer. live118's `C_MiniBoss02`, `C_Combat06`, `C_Combat10`, `B_Combat22`, `B_Combat05`: 0 of 5130 differ.

**Checks**: `tests/test_hades_helpers.py` 31 passed, 27 of them fail on main; the suite in six parts 5363 passed, 10 skipped, 1 expected failure; `pyflakes scripts agent` clean.

**Weapons that would need a live check for estimated shots** (none added): `LightRangedWeaponSuperElite` (orbs and shards), `ShadeBowRangedRapidSalvo`, `ShadeSwordOverheadSuperElite`, `ShadeHunkerDownElite`, `BloodlessPitch`, `BloodlessPitchCurve`, `BloodlessGrenadierRanged`, `BloodlessGrenadierCluster`.

## The reviews and what came of them
| | Finding | What came of it |
|---|---|---|
| 1 | A Bloodless could take the dash that the spin needs | Fixed in one place for all dodges (`_dash_kept`). Four timings of the scene are tests; they fail without it |
| 2 | Super elites' rules acted outside `D_Boss01` | The lanes are now gated on exactly that room, with a test over five rooms; the Witch's and the bow's rules are gone |
| 3 | The Pitcher's lob made a phantom lane | Fixed first (a lane only after the pose of a throw); then the whole rule went, as it does not pay (measured with the fix) |
| 4 | The sword Shade's waves leave 0.04 s apart | Modelled first, in the rule and the model; then the rule went, as it does not pay |
| 5 | The Witch's row of the table | Corrected. Her rule is gone, so there is no volley's end to test |
| 6 | The model was harsher than the game | New model with the game's calls, draw, health and waits; its tables replace the old ones. Bloodless' box 90; the Pitcher's ball bursts, and it lobs and leaps. The cluster is not modelled |
| 7 | His offence stood still | Cause: with nine arrows a volley a line is nearly always live, and `_cross_bow_lines` steered his whole walk, past Hades within swing range. Held to 45 degrees off his way it still did not pay, so it went. With the five rules left he lands as many swings on Hades as main (38 a minute). |
| 8 | Time to win and HP over the whole fight | The measure of the tables above; four rules taken out on it |

**Not met:** "no gap over 10 s". While a helper is there and Hades is to be seen, the longest stretch without a landed swing is 7.1 s in the mean and 19.2 s at most on the branch, against 7.4 and 18.6 on main. So the branch does not add to it, but it does not cure it. One Chariot fight (seed 310) has 21.0 s against 8.4 s at most on main: the Chariot stood 130 behind Hades and he walked up and down 350 to 650 away. I did not find the rule behind that one.

**Uncertain**
- I wrote the model and the rules. It leaves out hit stun, bodies in the way and pathfinding round walls. Dracon, Hand and `ShieldRanged` are in the draw but do nothing.
- Only the Chariot's and the Bloodless' motion has been seen in his room.
- The tables of single kinds were run before the Pitcher's and the sword Shade's rules were taken out; those do not touch the five kinds. The draw, the replays and the suite ran on the final code.

**Noticed, not fixed**
- A pair of bow Shades is by far the dearest helper in the model (about 2500 HP a fight): going for them first may pay more than any dodge.
- The mod's `splitShotEvents` report only `SplitShotUnit` and its elite, so the burst of the super Witch's orbs is not told.
- Elysium's own sword Shades have no lane rule for their overhead waves.

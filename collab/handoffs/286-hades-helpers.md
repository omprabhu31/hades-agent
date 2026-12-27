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
| BloodlessNaked (ED:4184, UN:807) | `BloodlessMelee` as the elite: 0.42 + 0.10 s, velocity 1800, -20 to 200 ahead, 9 HP (WD:2443, EW:1744, EP:3331); live119: 26 to 262 units in the 0.15 s of the blow, 10 lunges | Lane -20 to 450 | Own lane, -20 to 500 |
| PunchingBag (ED:1121, UN:596) | `PunchingBagUnitWeapon` as the elite: 0.66 s, velocity 4000, 8 HP (WD:14165, EW:312, EP:497) | Lane of the Lout | Same |
| Swarmer (ED:856, UN:307) | `SwarmerMeleeSuperElite`: 0.5 s, velocity 3200 against 1800, 0.3 s, 10 HP against 3 (EW:88, EP:126) | Lane -40 to 580, Tartarus only | Own lane, -40 to 1010 |
| ShadeShield (ED:6722) | Only `ShadeHunkerDownElite`: 0.35 s, three waves 17 degrees apart on a floor flattened to 0.5, 300 + 1450/s, 1.0 s, 13 HP (WD:3356, EW:3659, EP:7095). No punch, no spin | Slam and punch chain | Same slam; the chain (`_SHIELD_ELITE`) does not apply |
| ShadeSword (ED:6887) | `ShadeSwordOverheadSuperElite`: 0.50 s, turns with him, 200 to 700 away, four waves 90 degrees apart, 250 + 650/s, 900 long, 13 HP (WD:3155, 3072, EW:2372, EP:4392) | None for the elite's two waves (WD:3124, EW:2365) | The slam's form with other numbers (`_CROSS`) |
| ShadeBow (ED:6403) | `ShadeBowRangedRapidSalvo`: pose 1.1 to 1.8 s, nine arrows, 0.35 + 0.1 s apart, each aimed anew, 3000, 10 HP (WD:3751, EW:2670, EP:5333) | Three arrows (WD:3697) | Same walk across the line, nine arrows; only in his room |
| LightRanged (ED:1746) | `LightRangedWeaponSuperElite`: 0.25 s, one throw of three orbs 90 degrees apart, 570, 10 HP, each bursting into ten shards of 5 HP after 0.2 s (EW:1375, EP:2809, 2756) | Volley of three bolts, last at 0.55 s | Volley rule, last at 0.25 s: covers the orb thrown at him. The two sideways orbs and the shards: no rule |
| BloodlessPitcher (ED:4822) | `BloodlessPitch` and `BloodlessPitchCurve` as the elite: 1650 - 450/s and 900 - 100/s, 10 HP (WD:2816, 2861, EP:3727, 3797); also a lob (WD:2669, EP:3562), a cluster (WD:2736) and a leap | Line of the ball (248), Asphodel only | Same line; the lob stays with the general reflex, the cluster has no rule |
| ShadeSpear (ED:6570) | Only `ShadeSpearLeapSuper`: 0.55 s, turns with him while charging, touchdown radius 350, 10 HP (WD:4051, EW:2847, EP:6154) | Leap that does not turn (WD:3998) | Left: does not pay, see below |
| RangedBurrower (ED:3122) | The plain Dracon's `RangedBurrowerWeapon`: 550, homing 90 degrees/s, 7 HP (WD:14401, EW:1043, EP:1889) | Goes by the weapon's name | Nothing needed |
| DisembodiedHand (ED:675) | `DisembodiedHandGrabElite`: 0.30 s, velocity 350, 5 HP, holds 1.1 s (WD:14581, 14536, EW:5608, EP:11064) | General reflex by its pose | Nothing needed |
| ShieldRanged (ED:2884) | Does not attack him; blows itself up when alone (WD:14998) | None | Nothing needed |

## The places bound to Elysium (`startswith("C_")`)
Now through `_exalted_here()` (Elysium, or `D_Boss01`): the bow lines in both branches of `act` (`heuristic.py:4088`, `4094`) and `_chariot_pursuit` (`11727`).
Left to Elysium: `_observe_longspears` (`3924`; the leap dodge does not pay), the Splitters' steps and the flame-wheel guard (`4103`, `4107`), the flame wheel's reflex (`6348`): neither Splitters nor wheels are among his helpers. Ballistas and the river were not touched. No spawner is among his helpers at Heat 0, so `_SPAWNER_PRIORITY` is left too.

## Report
**Changes** (`agent/policy/heuristic.py` unless named)
- Names and numbers: `290` bow, `444` Witch, `658` Lout, `673` Numbskull, `682` and `749` Bloodless, `720` and `754` shield Shade, `723` sword Shade, `6871` Pitcher.
- `_Lunge` got the wave's own speed, gain, length, flattening and "turns with him" (`691`); `_SlamZone`, `_slam_reaches`, `_slam_tail` and `_lout_lanes` use them. The values for the shield Shades are unchanged.
- Precedence: `_hades_first` (`7586`) does not spend the dash on a ram when a blow of Hades that only a dash avoids comes before the next dash is ready; `StyxFights.dash_for` (`styx.py:119`, `421`, `493`, `531`) says when that is. His own due blow is answered before the ram (`12084`). `_helpers_zones_clear` (`7594`) keeps the dodges of arrows and spears out of his rings, skulls and spin.
- In his room a swing is not given up for an arrow (`10663`).

**Model** (`runtime/analysis/286/model.py`; 0.105 s a decision, seeds 0 to 23; HP lost a minute, standard error in brackets; swings that landed a minute stand for damage dealt)

| Hades with | s | main: all | helpers | Hades | branch: all | helpers | Hades | swings on Hades, main > branch | on helpers |
|---|---|---|---|---|---|---|---|---|---|
| nobody | 120 | 290 (14) | 0 | 290 | 290 (14) | 0 | 290 | 54.8 > 54.8 | - |
| Chariot | 120 | 610 (21) | 338 | 273 (15) | 443 (19) | 203 | 239 (12) | 22.0 > 23.8 | 35.5 > 31.3 |
| two naked Bloodless | 120 | 523 (22) | 86 | 436 (18) | 284 (18) | 40 | 244 (18) | 21.7 > 20.3 | 24.3 > 28.8 |
| shield Shade | 120 | 714 (19) | 465 | 249 (17) | 332 (19) | 76 | 257 (14) | 42.6 > 33.9 | 12.0 > 16.1 |
| two Witches | 120 | 748 (33) | 520 | 228 (16) | 372 (16) | 184 | 188 (12) | 41.4 > 26.4 | 15.6 > 7.6 |
| Pitcher | 120 | 313 (13) | 91 | 222 (12) | 255 (16) | 8 | 246 (16) | 42.5 > 35.3 | 23.7 > 21.6 |
| sword Shade | 90 | 468 (19) | 246 | 222 (15) | 284 (16) | 56 | 228 (13) | 40.0 > 32.7 | 17.7 > 12.7 |
| bow Shade | 90 | 577 (18) | 366 | 211 (12) | 265 (18) | 106 | 159 (15) | 46.0 > 25.9 | 9.9 > 7.4 |
| Lout | 90 | 302 (17) | 23 | 279 (16) | 220 (12) | 9 | 211 (12) | 30.2 > 34.9 | 11.1 > 15.7 |
| three Numbskulls | 90 | 460 (19) | 205 | 255 (16) | 223 (16) | 7 | 216 (16) | 18.4 > 15.2 | 15.8 > 21.5 |
| spear Shade | 90 | 329 (13) | 141 | 189 (12) | 329 (13) | 141 | 189 (12) | 36.8 > 36.8 | 32.1 > 32.1 |
| Chariot, Bloodless, shield Shade | 90 | 1177 (38) | 776 | 401 (24) | 646 (35) | 361 | 285 (20) | 13.8 > 11.8 | 34.3 > 29.4 |

Fewer HP lost with every helper that has a rule, and no more to Hades beyond the spread (the largest rise is the Pitcher's, 222 to 246, about 1.2 standard errors of the difference).
**The price is damage dealt:** he lands fewer swings on Hades, most of all with Witches (-36%) and a bow Shade (-44%). HP lost for each swing on Hades still falls in every row but the spear Shade's, which is unchanged.

**What does not pay:** the leap dodge for the spear Shade (120 s, 24 seeds): 144 to 63 HP a minute from the leap, but 189 to 252 from Hades, together 332 (13) against 315 (14). Left out.
The precedence does: with the Chariot 443 a minute, without it 523 (his own blows 353 instead of 239).

**Replay of live119's `D_Boss01`** (open loop, `dump.py`, `diff.py`): 142 of 1755 decisions differ, all with a Bloodless (47) or the Chariot (95) there, none in the 1187 decisions without either. Three more of the recorded hits would have met a dash (a cast of 25 at 2569.40, rams of 16 at 2632.99 and 2635.57), none fewer. Four of the six rams are not covered open loop, where he stands where the old policy put him.
**Other rooms** (live118): `C_MiniBoss02` 1088, `C_Combat06` 1148, `C_Combat10` 944, `B_Combat22` 631, `B_Combat05` 1319 decisions, 0 differ. The replay holds the wall clock still: with it running, main differs from itself by a decision or so in `B_Combat05`, because the lava planner stops on time.

**Checks:** `tests/test_hades_helpers.py` 30 passed, 29 of them fail on main; the suite in four parts 5317 passed, 10 skipped, 1 expected failure; `pyflakes scripts agent` clean.

**Weapons that would need a live check for estimated shots** (none added): `LightRangedWeaponSuperElite` (orbs and shards), `ShadeBowRangedRapidSalvo`, `ShadeSwordOverheadSuperElite`, `ShadeHunkerDownElite`, `BloodlessPitch`, `BloodlessPitchCurve`, `BloodlessGrenadierRanged`, `BloodlessGrenadierCluster`.

**Uncertain**
- The model's author is the author of the rules: it shows that they fit the data, not what a fight will cost. It leaves out hit stun, bodies in the way and Hades' order of calling. Only the Chariot's and the Bloodless' motion were measured in his room; the other helpers have not been met there.
- The bow Shade's arrows: when exactly each is aimed is not known (the data hold its turning for 0.3 s).
- Two Bloodless whose lunges come 0.4 to 0.8 s apart can still land one while the dash recharges (one of six bearings in the test's scene).
- The rules by name (Lout, Bloodless, shield and sword Shade, Witch, Numbskull) also hold where a super elite comes outside this fight: only `ShrineChallengeSuperElite` (`EnemySets.lua:500`), not at Heat 0.

**Noticed, not fixed**
- The mod's `splitShotEvents` report only `SplitShotUnit` and its elite, so the burst of the super Witch's orbs is not told and the Splitters' burst dash (266) cannot serve for her: her shards are what is left of her damage (155 of 184).
- Elysium's own sword Shades have no lane rule for their overhead waves.

# 286: the enemies that Hades calls up
Status: OPEN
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

## Report
(owner)

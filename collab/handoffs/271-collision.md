# 271: A knock into a wall is no attack
Status: DONE
Owner: Claude (lead)

## Goal
An enemy knocked into a wall or another enemy keeps its drawn wind-up in the export, and does not count as having just attacked.

## Context
- `BaseCollisionWeapon` (EnemyWeapons.sjson) fires then, in the enemy's name. Both reviewers of 269 named it as the same fault as the shoves of Theseus.
- `runtime/analysis/271/cuts.py` lists the shots in whose frame a drawn wind-up ended. In live115 and live116 this weapon ended 21 wind-ups (Grenadiers, spear Shades, RatThugs, Witches) and fired 128 times more, each time giving a false `firedAgo`. None in live117. The elite affixes the reviews also named ended none in the three sessions.

## Change
`mod/AgentBridge.lua`, `isBackgroundFire`: the name is added. The shots stay in the log.

## Report
The test of 269 has the weapon as a further case; it fails without the change. No review of its own: one name in a rule that two agents have reviewed, and both asked for it.

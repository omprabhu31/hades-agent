# 204: log the drawn rings of the Hydra's falling rocks
Status: stage 1 DONE, merged 2026-12-25 (logging only, not yet live); stage 2 is 205, on hold for the live row check
Owner: Claude (lead)

## Goal
He steps out of the rings that show where the Hydra's rocks will land.

## Why
When the main head is a Slammer, each slam throws 10 to 50 rocks. In live107 they hit about 20 times in the two fights with one, the largest single cost of the fight he lost on 121 HP. The policy cannot see them: neither `obs` nor the shot log has the landing point.

## What is drawn
`HydraSlamRockFall` shows a stationary `BlastWarningDecal` from its spawn until its 0.75 s fuse ends (EnemyProjectiles.sjson:1469), then hits an ellipse of 180 by 90 units. `DumbFireAttack` (EnemyAI.lua:2568) makes a target obstacle for each rock and fires at it with `FireWeaponFromUnit`, the same call and fuse as the Furies' lightning (050).

## Stage 1 (this change)
- `mod/AgentBridge.lua`: the three rock weapons join `GroundWarningWeapons` as kind `HydraSlamRockFall`. Rows go to `info.groundWarnings`, which is for logging. No new hook, no new global, nothing written to the game.
- `agent/env/lightning.py` is unchanged: it passes on only the kinds in `VISIBLE_AGE`, so the policy does not get these rows (tested).

## Stage 2 (after a live session with a Slammer main head)
1. Share of rocks with a row (`groundWarningDiagnostics`: published against request, desync, overflow). In a frenzy a rock comes every 0.033 s, so overlapping requests may be dropped.
2. Every logged hit should lie inside a row's ellipse plus the hero's footprint.
3. Clips: the ring is drawn at the logged point, and from which age.
4. Only then: a visible age, the view gate, and a dodge.

## Verification
`tests/test_rockfall_rings.py` and `tests/test_bridge_mod.py`: 201 passed.

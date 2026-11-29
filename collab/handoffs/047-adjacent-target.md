# 047: Fight the enemy that is hitting you
Status: OPEN (after 043 merges; edits agent/policy/heuristic.py)
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
When an enemy is in melee reach and attacking, the hero fights it, or gets out of its reach, instead of walking towards a far priority target while being hit.

## Context
- **Live032n, A_Combat02 at depth 3, 2026-11-29 18:43 UTC:** the hero died, taking 238 damage while dealing 30, with 0 kills.
  - HeavyMelee (Wretch Thug) did 170 and the Brimstone (HeavyRanged) 80.
  - For most of the fight the hero stood at about (5508, 3740). A Thug stood 56-104 units away, winding up repeatedly (`EnemyWretchThugAttackCharge`). The Brimstone was about 600 units away.
- **Offline replay** of the 669 logged combat frames through the policy: only 3 ATTACK presses. Movement was mostly sector 1 (east), towards the Brimstone, often through CombatApproach (`_following_approach` True); the hero did not move, so the route was blocked.
- **The same 3 attack presses** occur on main before 039 (43aecd0^), after 039, and before and after 040. This is an old targeting flaw, not a regression.
- **Likely cause:** target priority puts `_CLOSE_THREATS` (Brimstone, Witch and others) ahead of a nearer melee attacker. Movement then serves the far target, and attacks are only pressed for the chosen target. Confirm this from the code.
- **Frames:** runtime/logs/live032.jsonl, last A_Combat02 visit (about the last 8,000 lines before 18:44 UTC).
- **Hard rule 5:** visible information only.
- **The heuristic is the BC teacher.** Obs layout v4 must not change unless that is unavoidable and argued.
- **Keep the merged behaviour intact:** 039 routing, 040 evasion, 043 lava handling (after its merge).

## Scope
- **May edit:** agent/policy/heuristic.py, tests/.
- **Must not touch:** mod/, scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/.
  - No home paths in committed files.

## Acceptance criteria
- **Rule:** an enemy within attack reach that is visibly attacking (a wind-up pose or a recent fire cue), or that is simply in reach while the hero is stalled, becomes the target: swing at it, or dodge its wind-up. The far priority target resumes once the adjacent one is dead or out of reach. Justify any distance thresholds.
- **Replay:** of this A_Combat02 fight, report attack presses and the decisions spent with an attacker in reach but no swing, against main.
- **Wider replay:** a broader replay over live029, live030 and live032 shows no loss of priority-target kills where no adjacent attacker exists (report counts).
- **Tests:** multi-decision tests that fail on main.
- **Checks:** pytest and pyflakes are clean.

## Report
(Codex fills in.)

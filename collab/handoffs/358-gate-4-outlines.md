# 358: shots that fly on through outlines on the map
Status: IN PROGRESS (allowed by the user, 2026-12-30: a short list of kinds, each checked against recorded shots)
Owner: Codex
## Finding
Gate 4 of `163-visible-shots.md` drops an estimated shot at the first wall polygon of the room map. Some of these outlines stop units, not shots. In C_Combat14 every bolt of two statues crosses one and flies on, and in live131 and live132 four ballista hits (80 HP) came without a row for that reason.
## Evidence
Antigravity's recount (`runtime/analysis/357/review-antigravity/check_through.py`, live132 and live133): 195 joined shots crossed such an outline; of their crossings 262 were flown past and 39 ended at it, some of these at the hero, at a wall just behind or at the end of their range. The lead's first count (333 of 347) took whole fans for one shot and is wrong.
- **`ChallengeSwitchBase` cannot go in:** an Infernal Trove on it stops shots (`ObstacleData.lua:2150`), and in live133 four Spreader pellets ended there. `ElysiumDestructiblePillarC` can turn solid again too.
- For `PhalanxTrap` the mark is our own assumption (272).
## Why it waits
"First wall polygon" is the wording of the gate that the user approved (`collab/LOG.md`, 23 December). The other widenings of the gates were each the user's decision.
## Question for the user
May an estimated shot go on past an outline that never stops shots in the game (a short list of kinds, each checked against recorded shots, starting with `_Impassable_OvalUnitsOnly`)? It would still end at every real wall and at its logged end.
**Answer (2026-12-30): allowed, with the checked list.** The branch `fix/358-gate-4-outlines` is an ancestor of main and is superseded; new work on `fix/358-checked-outlines`.

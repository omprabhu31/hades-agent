# 386: the sword Shades' strike out of the stun
Status: IN PROGRESS
Owner: Codex (implementation); reviews: a fresh Codex session and a Claude session
## Goal
Fewer hits by the second swing (`ShadeSwordWeapon2`) of Elysium's sword Shades that come with no wind-up drawn, without fights with them getting noticeably longer. This swing cost 722 HP in 79 hits in live134 to live141 (among the 25 costliest weapons of each session).
## Context
- Measured in `runtime/analysis/386/` (live134, 136, 139, 141: `why.py`, outputs `why_LIVE.txt`): in most hits no `ShadeSword_PreAttack` was drawn in the 1.6 s before, and he had ordered his own swing 0.60 to 0.66 s before. His blow stuns the Shade for 0.5 s (`OnHitStun`); it strikes as the stun ends, just before his next swing lands.
- `_blade_zones` (232, 260) starts only from a drawn wind-up, and rests against three or more Shades after the first swing. It stays as it is for drawn wind-ups.
- Only about 1 blow in 10 is answered so (`answer.py`, `tab.py`): dodging after each swing costs far too much. **What tells them apart is the Shade's rhythm** (`cycles.py`, `ctab.py`, 1,427 launches): while he keeps striking it, the next pair starts 2.20 s after a second swing, and 2.55 s after a first swing or an overhead blow (2.55 = 0.35 + 2.20). Under a stun the blow waits for the stun's end. Game's files: `WeaponData.lua`, `ShadeSwordWeapon2`: `FireDuration` 1.0, `PostAttackDuration` 0.2, `PostAttackCooldown` 1.0.
- Under a stun `firedAgo` starts anew about every 0.1 s (0.52, 0.42, 0.30, 0.20, 0.10 s before one hit): the bridge logs the order to fire, which the stun holds back and nothing draws. **The policy must not use such a held-back order as a sign** (hard rule 5: visible information only). The rhythm counts from an attack he saw: a drawn wind-up followed by its swing, or a launch while the Shade was not stunned. Elites with armour are not stunned.
## Scope
May edit: `agent/policy/heuristic.py`, one new test file, `tests/test_sword_shades.py`, this handoff, `runtime/analysis/386/`. Not: the mod, `AGENTS.md`, STATUS, LOG, README, other checkouts.
## Wanted
1. From the logs: when exactly the blow comes, given the last attack seen and his own last blow (the end of the stun, the first or the second swing or both, how far the Shade steps, reach); in how many such cycles he was hit; how sharp the prediction is on sessions not used to fit it (fit on some, check on the others).
2. A rule that, when such a strike is due, has him out of it: a dash whose protection (0.06 to 0.23 s after its order) covers the blow, or a step out, or his own next swing held back, whichever costs least. One dodge per cycle at the most; after it he goes straight back to striking. The dash goes through the shared safety checks (`_safe_dash` and the zones of the others), and more urgent dodges keep priority. Nothing if the last attack was not seen, if he has not been striking it, or after a doubt (lost from view, a new wind-up drawn, dead).
3. Slow decisions (about 0.106 s each, sometimes 0.2) and a Chill of his that slows the Shade are thought of.
4. Say plainly if the gain is not worth the time it costs: expected HP saved and swings lost in a session, from the logs.
## Acceptance criteria
- Tests of the rule: due and dodged; not due; last attack unseen; a held-back order is not a sign; pose drawn (old rule only); lost from view; three Shades.
- Replay over recorded hits: in how many he would now be protected or out of reach at the blow, and how many dodges a session it orders in all.
- `tests/test_sword_shades.py` and the related Elysium tests pass; pyflakes clean on changed files.
## Report

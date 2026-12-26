# 269: Theseus' spin while his god strikes
Status: IN REVIEW
Owner: Claude (lead)

## Goal
The policy keeps seeing the drawn wind-up of Theseus' spin in the second phase, and dodges it there as it does in the first.

## Context
- The spin rule (229) works: 8 of 40 spins hit in live116 and live117. The five in live117 cost 108 HP, and four of them (96 HP) came in the second phase.
- In three of those four the exported wind-up ended after 0.08 to 0.17 s though the spin went on. `TheseusGodAI` (EnemyAI.lua:3973-3995) starts a thread that fires `Theseus<God>UpgradePassive` at set places in the arena, for Athena 17 times, 0.06 s apart, every 6.5 s. Theseus owns these shots, and the mod took each for the end of his wind-up and for an attack of his (`firedAgo`).
- In live116 `HarpyCollisionWeapon`, the harmless shove when two bodies meet, did the same to one spin (17 HP), and Aphrodite's passive to another (17 HP).
- Another cause, in the policy: the drawn preview often ends one frame before the launch is known (0.44 s last seen, 0.49 s gone, launch at 0.48 to 0.50 s). A decision in that frame took the spin for broken off. In 6 of the 40 spins the picture ended so; two of the six hit him (live117, 12 and 34 HP).
- The log can be read again with `runtime/analysis/268/ends.py LIVE` (when each wind-up ended, and by which shot).

## Change
- `mod/AgentBridge.lua`: `isBackgroundFire`. These two kinds of shot no longer end a cue or set `firedAgo`. They stay in the log (`info.shots`). Nothing new is exported: the wind-up is drawn on screen the whole time.
- `HeuristicPolicy._spin_zones`: a wind-up counts as broken off only when it is gone before 0.45 s. One gone later has run its time: the policy waits for the launch, keeps walking away, and gives the spin up, without a dash, when none shows within 0.06 s after it was due.

## Acceptance criteria
- `runtime/analysis/268/passive.py LIVE` replays the fight as recorded and with the rows the fixed mod would send: a dash in time for the first blow in every spin that hit.
- Tests, whole suite, pyflakes; two reviews.

## Report
Replay (open loop; the wind-ups are rebuilt from the log): in all seven spins of live116 and live117 that cost more than 1 HP he now dashes 0.55 to 0.62 s after the start, 0.06 to 0.13 s before the first blow. Before, in none of the seven. 50 of 1,959 decisions change in live117 through the mod, 8 of 1,571 in live116.

## Reviews
Antigravity (`ab787476`): merge after fixes. Fixed by the lead, tested:
- Without the allowance a wind-up really broken off late cost a dash, and at a decision every 0.05 s the spin was still forgotten one look later. Hence the state that waits for the launch.
- `HarpyCollisionWeapon` is matched in full; the pattern also took `HarpyCollisionWeaponObstacle`.

Not changed: other enemies' side-thread weapons that could end a wind-up in the same way (its list: elite affixes such as `EliteLavaSplash`, `EliteSmoke`, `EliteBeams`; `BaseCollisionWeapon` of small enemies, Thugs and casters). To be looked for in the logs first.

Grok (`ab787476`): merge after fixes. The same two faults (a late break-off, the open pattern), fixed above; all eight gods' weapons are in the test now. It lists the other weapons that end a drawn wind-up without being the move: elite affixes, `HadesWrathPassive`, `HadesReverseDarkness`, `BaseCollisionWeapon`, `HitBlink`, `HarpyBuildRageBlast` (picture and warning only). A follow-up.

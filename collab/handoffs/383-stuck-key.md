# 383: A movement key the game still holds is freed during a fight
Status: DONE, reviewed by a fresh Codex session and a fresh Claude session (merge after fixes, taken except as noted); live check open
Owner: Claude lead
## Goal
When the game missed the release of a movement key, the agent notices within about a second and frees it, instead of walking against it until he dies.
## Context
- live140, B_Boss01 at depth 24, 16:42:33 to 16:43:11 UTC on 30 December: ordered "down" for most of 38 s, Zagreus never faced down. Every dash took him the way he already faced. Lava and the Hydra took him from 177 HP through three Death Defiances to the end of the attempt (627 HP).
- About half a second of input was lost before that (found by the Claude review, checked by the lead with `runtime/analysis/383/pips.py`): the Call ordered at 16:42:32.65 never fired (its pip stayed until he died), "right" had no effect until 33.09, and the attack click at 33.09 made no swing. The release of "up", held since 30.77, was sent at 33.09 too, and only once. From 33.19 on other keys worked, and every order gave what "up" plus that order gives. Why the input was lost is not known.
- The same happened after a pause in live083, and `Controller.resync` was written for it. The watchdog's own re-sync releases only the keys that the agent believes it holds, and each dash or knock counted as a response.
- How often: `runtime/analysis/383/stuck.py` and `stuck2.py` list stretches of 0.6 s or more in which he faces away from a steady order. In the 18 sessions from live116 to live140 whose logs gave at least 6,900 readable orders (about 357,000 in all) there is one stuck key. Every other stretch is 1.0 s or shorter, apart from the macOS prompt of 382.
## Scope
`agent/input/watchdog.py`, `tests/test_stuck_key.py`. Policy and mod untouched. Built on 382.
## Change
`FacingCheck`: his facing at each decision's frame against the heading ordered before it. More than 40 degrees off for 24 frames (1.2 game seconds) on end: log `stuck_key` and call `Controller.resync()` (all movement keys pressed together for 0.1 s and released, all other keys released). The next decision presses its own keys again.
## Evidence
Replay over the recorded decisions (`runtime/analysis/383/replay.py`): in live140 it fires first at 16:42:35 with 171 HP left. In live135, 136, 138, 139 and the rest of live140 it fires three times in about 95,000 checks: once under the macOS prompt, and once each in live136 (A_Boss03) and live139 (B_Wrapping01), where it would have cost 0.1 s.
## Limits
- That the re-sync frees such a key in the game is inferred from live083's fix and not yet seen in a fight.
- A stuck key next to the ordered heading (ordered "right", "up" held: he faces 27 degrees off) is not noticed until he is ordered away from it.
- Fights only: outside them the watchdog does not run.
## Acceptance
Unit tests, full suite. Live: every `stuck_key` row in `inputs.jsonl` is looked at. Pass: the first real one ends with him facing his order within 0.5 s. Revert: more than 5 rows in a session without a stuck key.
## Report
Both reviews found that the first version held back the older refocus and stop for good: it cleared their evidence each time it fired. Now they go on from where they were, and a test covers input that stays lost. The environment learns of the freed keys (`freed_keys`): it forgets the held heading and marks the step as a recovery.

Not taken: evidence that each short pulse had time to turn him, and a wait during charged attacks (Codex). The replays include Asphodel's short walks and gave about one false firing in 50,000 checks, at a cost of 0.1 s; the agent plays with the sword. A quicker sign, several orders in a row that all look like the order plus one released key (Claude), is left for later.

The fixes after the reviews are the lead's: tested, not reviewed again. Full suite: see `collab/STATUS.md`.

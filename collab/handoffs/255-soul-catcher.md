# 255: the Soul Catcher before its Shades (C_MiniBoss02)
Status: DONE (Antigravity: merge; Grok: merge after fixes, its point is intended behaviour; live check open)
Owner: Claude (lead)

## Finding
C_MiniBoss02 sends new Shades without end until the mini-boss Soul Catcher (`FlurrySpawnerElite`, 2,400 armour and 2,000 health) is dead (`EncounterData.lua`, `InfiniteSpawns` and `CancelSpawnsOnKillAll`). Four visits so far:

| Session | Result | HP lost | The Soul Catcher |
|---|---|---:|---|
| live100 | cleared | 165 | dead after 32 s |
| live112 | died | 116 | armour nearly gone after 38 s |
| live114 | cleared | 64 | dead after 31 s |
| live114 | died | 320 | 29% of its health left after 140 s, not hit between 4 and 43 s; 35 unarmed Shades killed |

The policy's kill order puts an unarmed Shade within 250 units first and otherwise takes the nearest enemy, so it went for the Soul Catcher in 226 of 1,281, 35 of 276 and 184 of 355 decisions (`runtime/analysis/255/target.py`; live114 twice, live112).

## Change
`agent/policy/heuristic.py`, `_choose_combat`: while the policy knows of a `FlurrySpawnerElite`, it is the target, also when a Shade stands in reach or has just struck. Dodges come before the choice of a target and stay as they are. A stall still lets him hit what blocks him. Ordinary Soul Catchers (`FlurrySpawner`) are not affected.

On the same recordings: 1,222 of 1,281, 265 of 276 and 349 of 355 decisions; the rest, dodges and the like, are the same number as before. The replay keeps the recorded positions, so it does not show the fight's outcome.

## Live check
4 visits: pass if the Soul Catcher is dead within 60 s in at least 3 of them; revert if two visits cost more than 165 HP with it alive.

## Reviews
Grok asked that a Soul Catcher he only remembers (out of the picture) should not go before a Shade in reach. That is intended: he walks to where he last saw it, as a player would, and the memory goes once the place is in view (Antigravity checked both). It mattered in 45 of 355, 4 of 276 and 11 of 1,281 recorded decisions.

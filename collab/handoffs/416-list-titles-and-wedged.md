# 416: clicks on the Fated List's titles, and the way out of a wedge beside the lava
Status: DONE (reviewed by a fresh Codex and a fresh Claude session; live check open)
Owner: Claude (lead)

Two faults of live156 (seed 161, commit 04532b01), one small fix each.

## A. No prophecy was collected
Both visits ended `collection_unconfirmed` after 4.8 s. The menu opened, nine rows were ready, and the first click did nothing (`FirstClear` was still ready on the second visit). He clicked at the row's own place, x 710. `ButtonQuestLogEntry` (`GUI.sjson`) has no graphic and `UseExtents`, and its title is right-justified with OffsetX -10 (`QuestLogScreen.lua`), so the part that takes a click should end at about x 700. That reading of the game's data is an inference; the live check settles it. The game puts its own cursor at `ItemStartX - 30`.

Change: `agent/macro/fated_list.py` clicks 30 units left of the row's place. The test menu now takes a click on the title only.

## B. He stood for three minutes under the Hydra's darts and died
B_Boss01, depth 24, second Hydra fight part: a dash carried him over a rock into a pocket between it and the lava. He came to rest at (7432.1, 5370.9) and stood there to his death, 185 s of game time, with 383 HP lost in the fight, his three extra lives included.

- Every step was refused, rightly: lava right and below, rock left and above. Not one short tap is free.
- The ledge rule (179) is made for this, but `LavaView.hop_obstacle` asks for 10 units between the lava and the whole path, his own place included. He stood at 9.6. With no step to take he could never win the 0.4 back. All else about the hop was good: 75 units of rock (125 allowed), landing clear, no gap or trap.

Change: `agent/env/navigation.py`, `hop_obstacle`: the path may come no nearer to the lava than where he stands, if that is under 10 units (and over 0). `walk_clear` already works like that. The landing strip's own margin of 20 is unchanged. `hop_obstacle` is used by `ledge_exit` only, so only a closed ledge in an Asphodel fight is concerned.

Not changed: after three tries in a room he still stands as before; `_observe_stuck` begins anew with each hit he takes, but would not have helped here (it forgets routes, the guard would still refuse).

## Checks
- `tests/test_fated_list.py`, `tests/test_ledge_exit.py` (two new, at the real place), `tests/test_narrow_bank.py`: 68 passed; pyflakes clean. Three planted faults (old margin, no margin, old click) all caught.
- `runtime/analysis/416/ledge.py freeze.jsonl`: on the recorded looks the rule now presses a dash 3.3 s after he first came to rest, at (7455, 5360), and twice more (the recorded hero cannot follow, so each counts as failed), the third at the last place. That the dash up carries him over this rock is not proven; he had crossed it downwards. Scripts: `why.py` (which condition refuses each heading), `exit.py` (the hop's conditions, a map).

## Live check
- A: `fated_list` rows of `house.jsonl`: `collected` with names; otherwise look.
- B: any stand of 15 s or more in a `B_` fight: look. Revert if such a hop costs lava damage twice.

## Reviews
Codex and Claude: merge after fixes. Taken by the lead, tested, not re-reviewed: the test menu still took the old click by accident; a path that touches lava is refused before the rounding tolerance; the replay sentence above. Neither could rule out that the first click came too early, so a row that is still gold after 3 s gets one more click. Not taken: a small floor for the distance to the lava where he stands (Claude: refusing would only leave him standing there).

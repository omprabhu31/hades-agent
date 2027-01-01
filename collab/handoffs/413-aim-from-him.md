# 413: the aim starts where he is drawn
Status: DONE, reviewed by a fresh Codex and a fresh Claude session; live check passed in live154
Owner: Claude lead
## Goal
A swing, special or cast goes in the ordered direction wherever in the picture he stands.
## Context
- The game turns him to the cursor. `decode_action` set the cursor a quarter of the window's height from the **middle of the window**, as if he were always drawn there. At a room's edge the camera stops and he is not.
- live152, D_Mini10, the session's only death: he stood 344 right of and 128 below the picture's middle. All 78 swings meant for "right" (a Snakestone at -15 degrees, 156 units off) went to 104 degrees, up. In the 30 s before, 40 casts at it left 20 to 50 degrees wide; one hit. `runtime/analysis/411/aim.py`.
- `facing.py LIVE 0.6495` (standing presses with him over 60 units off the middle): his facing afterwards against the cursor's direction from his own place, the picture fitted into the window with bars: median 0.5 degrees in live152 and 0.1 in live151; the old assumption 24 and 9.8. Over 150 units off, live152: 0.5 against 104.
- `offaim.py LIVE`: presses 30 degrees or more off the ordered direction: live152 4% of 3,069 attacks and 6% of 1,317 casts; live144, 146, 149 to 151 at most 2% (these five counted without the bars, which reads a little high). They gather in a few rooms: live152 A_Combat02 57%, D_Mini10 58%; live151 D_Mini07 50%, A_Combat07 35%, A_Combat20 25%.
- The bridge sends no picture while the camera moves: 25 of 3,014 presses in live152 and 43 of 2,939 in live151, none of them with him last seen over 60 units off the middle (`runtime/analysis/413/moving.py`). There the middle still counts.
## Change
- `agent/env/actions.py`: `aim_point(angle, window_size, obs)` puts the cursor round his drawn place (`obs.hero` in `obs.view`, both on screen), with the bars of a window of another shape than the picture. Near the picture's edge the cursor comes nearer to him instead of being cut off, which would turn the aim; it stays 3% inside the picture. If he is drawn beside the edge and aims out, it goes along the edge, 40 points from him or more. `decode_action` takes the observation.
- `agent/env/combat.py`: the fight loop passes it. `agent/macro/driver.py`: a swing at a pot in the way uses the same function.
- The policy's choice of one of eight headings is unchanged.
## 411 is parked
411 (`fix/411-vain-swings`, Codex, `a4c82681`, not reviewed) gives up a place where four swings did nothing. It was briefed on the wrong cause: the stone was thought out of the sword's reach. With the aim put right the stand has no known cause left, and 411 also changed 13 of 796 decisions in a fight with a Greatshield. Take it up again if `runtime/analysis/411/swings.py` shows another such stand that costs health.
## Checks
- `tests/test_aim_from_him.py` (the stand of live152 with the old cursor's 104 degrees, eight headings at five places in three window shapes as the point is sent, seven places beside an edge or in a corner, no picture, the fight loop, a pot); with `test_env_combat`, `test_macro_rules`, `test_petrify_escape`, `test_call` and `test_rail`: 850 passed. `pyflakes scripts agent` clean. Nine planted faults, all caught.
- Not tried in the game.
## Live check
`runtime/analysis/413/eighth.py LIVE`: his facing after standing presses, with him over 60 units off the middle, against the nearest of the eight headings. It does not depend on the formula here. Base, more than 10 degrees off: 62 of 111 in live150, 84 of 169 in live151, 151 of 185 in live152; with him in the middle 13 to 14% (171 of 1,181, 141 of 1,087, 137 of 964). After 60 presses off the middle pass at 20% or less, look at more than 35%. Look at presses in A_Combat02 (the cursor may have come near a bar). Revert if a press reaches anything outside the game or a menu opens by it.
## Review
Claude: merge. Codex: merge after fixes. Taken: the cursor could enter the black bars (8 of 4,417 presses of live152, by Claude's replay) and could end on him at the very edge, where a rounding error decides the heading (Codex); a place in the bars of a wide window counted as in the picture; `offaim.py` cannot judge the new aim, so the live check is another one. The fixes are the lead's, tested, not re-reviewed.
Left as it is: the rail's bomb reckons with a fixed throw of 270 units, which was wrong with bars before (about 312) and now changes beside an edge; the agent plays the sword. The input watchdog's second press repeats a cursor one step old, as before.

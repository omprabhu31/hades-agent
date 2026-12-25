# 205: out of the rings of the Hydra's falling rocks
Status: DONE, merged 2026-12-25 (not yet live)
Owner: Claude (lead)

## Goal
He walks out of a ring drawn by a falling rock before it lands.

## Rule 5
The ring (`BlastWarningDecal`) is drawn on the ground, still, from the rock's spawn to its landing 0.75 s later. The policy gets kind, centre and age, only from an age of 0.35 s and only inside the view box, by the gates of handoff 091.

The mod's rows (204) have not been live yet. The landing points, however, are in the older logs (projectile deaths of probe 163), so the rings of past fights can be rebuilt: spawn is death less 0.75 s.
- **Clip check:** live107, `room_0024` and `room_0089`, 133 rocks on screen with no other near, crops of 24 looked at (`runtime/analysis/204/clip.py`). Where nothing covers the spot, the red ring with its cross is at the logged point, clear by an age of 0.07 to 0.13 s, in a few by 0.27 s. With 0.07 s of alignment uncertainty, rounded up, that gives 0.35 s (the method of 091).
- **Log check:** all 20 rock hits of live107 (161 HP, two fights, 893 rocks) had his centre inside the 180 by 90 ellipse of a rebuilt rock, at 0.99 of it at most.

## Change
- `agent/env/lightning.py`: `HydraSlamRockFall` at 0.35 s in `VISIBLE_AGE`.
- `agent/policy/heuristic.py`, `_lightning_threats`: a zone of 210 by 105 for rocks (30 of clearance). Everything else is the lightning dodge as it is: walk out, dash only when the walk is too late, no landing in another zone. The landing inset for circles just off the screen stays with the Furies (`_lightning_drawn`).

## Evidence
- **Open-loop replay** of live107's Hydra fights with rebuilt rings: 307 of 3,802 decisions change; attacks 517 to 511. An order that clears the ring is given in time before 2 of 20 hits without the rings, before 20 of 20 with them. On 13 of 82 decisions inside a shown ring he stands still, as the old version does there: the blast of a slam leaves few headings, and in 11 of the 13 the replay's stall memory (he never moves in it) rules out the rest; without that memory only 2 remain, boxed in on every side (Antigravity).
- **Closed-loop model** (`runtime/analysis/204/sim.py`, open floor, only rocks hurt, 20 seeds of 60 s): 5.1 to 0 hits a minute at 0.12 s decisions, 2.7 to 0 at 0.25 s; swings 84.0 to 83.0 and 48.0 to 44.9. A model, not live play.

## Live check
Fights with a Slammer main head. First from 204: the share of rocks with a row, and each row against the logged landing of the same rock (within 10 units). Then hits: 20 in 893 rocks before (2.2 a 100). At 400 rocks pass at 1.0 a 100 or less, revert at 2.2 or more, or if swings a minute at such heads fall by a quarter, or at more lava entries. If a row is off its landing by more than 60 units in more than 1 of 50, switch it off (take the kind out of `VISIBLE_AGE`).

Full suite: 3,620 passed, 10 skipped, 1 xfailed; pyflakes clean. `tests/test_fury_lightning.py` now runs over the Fury kinds only.

## Reviews
Codex and Antigravity, of `57f37f5e`: both merge after fixes. Done since, by the lead:
- **Held back (Codex, rule 5):** the clips prove the place of rebuilt landings, not yet that of the mod's rows, and a row at a wrong place would move him for nothing. So 204 merges first and only logs; this merges once a live session shows the rows within 10 units of the landings.
- A ring beside his way no longer costs him the dash out of a slam: dash landings are checked against the ellipse itself (185 by 92), not the walking margin.
- A ring that lands before a walk could reach it no longer holds him in a magma pool.
- Only a ring on him or on his way to the enemy stops the sword combo, and none may lie on its thrust.
- A reflex dash does not land in another ring (Antigravity).
- Tests for each, and for the 30 units of clearance.

After these: suite 3,632 passed, 10 skipped, 1 xfailed; pyflakes clean. The replay's figures are unchanged. Model: 4.7 to 0 hits a minute at 0.12 s (swings 84.0 to 84.1), 2.8 to 0 at 0.25 s (48.0 to 46.8).

**Not solved:** in a frenzy (a rock every 0.033 s, so up to 13 rings shown at once) he often finds no clear step in a narrow place and stands still inside a ring: 53 of 97 crowded snapshots in Codex's probe.

**Open, to settle before merging:** in Codex's model with a lava strip beside the head, he goes into lava more often with the rings (272 entries against 128 in 19 runs at 0.12 s; with the live runner's lava set-up added 1,093 against 466, and swings 60 to 25; at 0.25 s 662 against 663). The model walks him further in one decision than the policy allows for, so the counts themselves mean little, and few entries are dashes out of a ring (8 of 272). But a dash out of a ring can put him on the far side of lava from the head, where he attacks less. Next: a rule that prefers a way out on the head's side, or a model with measured steps to show it is not needed.

## Settled before merging (2026-12-25)
- **204's rows, live109** (one fight with a Slammer main head): 192 rocks landed, 192 rows, all within 0.1 units of the logged landing and 0.75 s before it; no request dropped. The three hits lay inside a row's ellipse (0.39, 0.85 and 0.96 of it).
- **The lava question:** replays of the Hydra fights of live101, live105, live107 and live109 with the rings: 25 dashes from inside a ring, none across lava, and no new dash across lava. On 800 recorded poses 353 of 6,400 dash headings cross mapped lava and the lava check certifies none of them. So a rule that prefers the head's side is not needed at the places he stands. Open-loop: the poses are those of the old behaviour.
- The lead's fixes after the two reviews were tested, not reviewed again.

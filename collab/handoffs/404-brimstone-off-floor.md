# 404: a Brimstone behind a rail
Status: DONE (built by the lead; two reviews: merge after fixes, both; the fixes tested, not re-reviewed); live check open
Owner: Claude (lead)
## Goal
He no longer walks up and down for minutes before a Brimstone that floats where he cannot stand.
## Finding
live148, third attempt, A_Combat03 (5780 to 6028 game seconds): about 250 s without an attack. The Brimstone hung over the river behind a rail, 150 to 440 units from the nearest ground, at 55% health. It ranks before the Witch in the kill order, so it stayed his target; the approach looks only for places to swing from, found none and kept him at the rail under its beam. He held three stones and lost no health. The room's limit of 1,800 steps ended the visit; the second try went on in the same way until he came to a clear line at 6028: one throw killed it. The map has 15 to 90 cells (of 40 to 220 in range) from which a throw gets there. The code before 402 makes the same decisions (2,582 of 2,582). It is rare: no other visit with a Brimstone in live145 to live148 has it; three other long visits to Tartarus since live110 (live114 A_Combat15, live118 A_Combat13, live124 A_Combat20) were not looked into.
## Change
- `FarCrystals.off_floor`: no place on his floor within his sword's 240 units has a clear line to it. Once so, it counts as back only when the ordinary approach (190) finds one, so that one drifting to and fro does not turn him round. Between the two he walks to a place to swing from, as 380 does. One he can swing at from where he stands is never left.
- `HeuristicPolicy._past_the_floor` (no lava, a map that fits, not in a pit room of the Styx, not after a stall): such a Brimstone as target. With a stone: the throw, or the walk to where one gets there (380's way). Without one, or with no way: another enemy, also one he only remembers, by the kill order. None left that he sees: 380's walk to a stone, or out of the beams.
- `_to_far_crystals` and the new rule share `_far_work`; Snakestones as before.
- The way is asked for only where nothing else comes first (an enemy beside him, a beam, a blow just taken).
- A map with a hole (RoomOpening) is flooded again only 200 units on, not at every look (0.1 s each).
## Checked
- `runtime/analysis/404/closed.py a03.jsonl A_Combat03 5779 5940`, enemies as recorded, the hero as the policy says, 12 starts in the stall: before, no throw with a clear line in 30 s from 10 of them; the first version had one within 1.4 s from all 12. Final version, `5780 6028`: 19 starts, one within 1.6 s from all.
- `runtime/analysis/404/side2.py LIVE`, final version, recorded looks, the whole action with its aim: 42 visits with a Brimstone in live145 to live148, other decisions only in the stalled one.
- Tests in `tests/test_far_crystals.py`.
## Not known
`REACH` and `HALF` of the cover are those of a Snakestone (1,330 units; a Brimstone's beam goes 870), so without a stone he goes farther than he must. Whether the rail stops a throw in the game: the map says so, 380 measured that for the Styx only.
## Review
Claude: merge after fixes. The first version asked for a place within 190 units and so walked away from Brimstones his sword reached (170 to 230 units off the edge); it also turned him round when one drifted across that limit, and lost its patience while he fought another. All three fixed as above, with tests; the reviewer's scripts no longer show them. Codex: merge after fixes, of the same first version: the same three, the hole in the map that switched the rule off for the whole visit (fixed), and the limits of the scripts: `closed.py` counts a throw pressed with a clear line on the map, not a hit. Left: he may throw while the Brimstone winds up.
## Live check
Visits of 60 s or more to a Tartarus room with a Brimstone (`episodes.jsonl`): look at each; revert if he dies in a walk of this rule or stalls in it for over 30 s.

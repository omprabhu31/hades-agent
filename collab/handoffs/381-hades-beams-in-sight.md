# 381: Hades' turning beams with him in sight
Status: DONE, reviewed by a fresh Claude session and a fresh Codex session (merge after fixes, taken); live check open
Owner: Claude (a session: analysis, patch), Claude lead
## Goal
Hades' turning beams hit him clearly less often while Hades is in the picture.
## Context
- live138 and live139: nine beam hits, 150 HP, in five casts, all with Hades in sight, 0.84 to 2.85 s after the launch (`runtime/analysis/readout-139/report.md` section 4, `beamhits.py`, `spokes.py`). The dash at the launch worked each time; the turning beams caught him afterwards.
- Five hits: he stood, had just begun to move or walked straight outwards, his bearing from Hades changing by 3 degrees or less in the last 0.3 s, while the nearest beam closed the last 5 to 10 degrees. The other four: 154 to 405 units from Hades, crossing several beams where the gaps are narrow.
- No dash protected him at any hit; eight came 0.27 to 0.87 s after his last dash order.
- `agent/policy/styx.py`: `_turn_beams` (375) keeps the beams turning while Hades is not drawn. 329's guard counts beam hits: 5 and 4 in these two fights.
- Unknown: why the policy chose those moves. Replay the decisions first (`runtime/analysis/375/` has cuts and scripts).
## Wanted
He walks round with the beams, in the middle of a gap wide enough for him, or dashes through a beam in time; also when a swing, a cast or another dodge would have him stand or walk outwards. No change to fights without a cast of beams.
## Acceptance
Cause of each of the nine hits; the smallest change; unit tests; a replay over the recorded fights with Hades (which decisions change); a what-if with its assumptions; a live check with pass and revert marks. Only `obs`, never `info`.
## Report
**No single cause for all nine; two faults in the policy explain four hits.** Both are mended; in the model that surely saves the two of fault A, mostly the first of B, and the second of B only if he goes the right way early. Files: `agent/policy/styx.py` (`_wound_up`, `_beams`), `tests/test_styx_fights.py`. Scripts and results: `runtime/analysis/381/`.

### Cause of each hit (decisions replayed on the recorded looks)
| Hits | HP | What the policy knew and chose | Last word | A safe move? | Cause |
|---|---|---|---|---|---|
| live138 2368.79 (fan) | 14 | Three beams, right place. At 2368.42 the beam was 94 units off, his zone 83: clear, so he stood (a walk to Hades was refused) | none for 0.37 s | Probably, a walk round at 2368.42, had it been held through the stall; not shown: the model, with the same stall, still burns once or twice | **Stall**: no decision for 0.37 s |
| live138 2369.48, 2369.59 | 28 | Same: clear at 2369.20, stood; next decision 0.26 s later with the beam on him, then the right walk, too late | none, then the beam step | Yes, a walk down from 2369.10 (no burn in the model) | **Stall**: 0.26 s |
| live138 2473.58, 2473.69 | 28 | **Took eighteen beams for three**: Hades' bar read 0 and `self._hp or 1.0` made that a full one. It saw itself outside the fan | `_round_the_beams`, round Hades at 150 to 290 units | Yes, up to 0.5 s after the launch (no burn in the model from 0.1, 0.3 and 0.5 s; two from 0.6 s) | **Fault A** |
| live139 5723.33, 5723.43 | 40 | Poseidon's Call, pressed 0.51 s after the launch, carried him to Hades. A dash was ordered at 5722.92, in the last 0.4 s of the surge (`_CALL_SHIELD_MARGIN`); the surge went on, and that dash counted as spent | the Call, then the beam step | Not tested: the model has no Calls. He was 280 to 405 units off, where the gaps are narrow, without a dash | **The Call** |
| live139 5731.27 | 20 | Eighteen beams, right place. It widened each beam to both sides alike, so the best way was straight outwards (up left, twice), then a dash the same way at 5731.00 | the beam step and its dash | Yes in most runs: from 0.55, 0.75, 0.85 and 0.95 s no burn, from 0.65 s two (old code: 1, 1, 0, 0 and 1) | **Fault B** |
| live139 5739.68 | 20 | The same: seven walks outwards while the beam came from 83 to 7 units; the dash 0.01 s before the hit | the beam step | Only early: no burn when the new rule decides from 0.05, 0.25 or 0.35 s; from 0.45 to 0.95 s one or two (old code from 0.55 s on: 2 to 6) | **Fault B** |

No swing, cast or other dodge had the last word before any hit. "Stall": the bridge's looks went on, but no order was sent, and the policy itself thought for 4 ms; why is not known.

### The change
- **A**: a bar at 0 counts as a bar at 0, for beams only (kind, and time of the launch).
- **B**: the beams turn after him, so the room for that now lies on the side they turn to, over 0.3 s (`_BEAM_LEAD`, already there), not on both sides over one decision. So the way out leads round with them.
- The **dash** still answers a beam that is there before his next step, but not by the very same measure: that room, too, now lies on the side they turn to. With the 0.3 s look for both he spent it on beams he was already outwalking.
- **The beam Hades faces along** (after the review) also keeps room for one step's turning on both sides. Once he has crossed it they all turn back after him, and a dash had counted as clear just behind it. It has no say in when he dashes. The review's patch did this only within 40 degrees; a limit there, or one from the dash's reach (390 units), gave the same what-if burns, so there is none: out of reach the zone changes no choice.
- Hard rule 5: Hades' drawn facing, his bar, the hero's place and the known rate of turning; nothing from `info`.

### Checks
- **Tests**: 18 new cases. Seven mutants of the change, among them the shortened wind-up at a bar of 0 and the fan's own rate, each fail at least one. The 13 test files that name the Styx or D_Boss01: 891 passed. Pyflakes clean on both files. The full suite was not run.
- **Replay**, all 31 casts of the eight fights with any since live121 (live124 and live126 have none): 479 of 2,434 decisions differ, 477 of them with beams wound up or out. The other two come 0.2 to 0.3 s after the beams' end, through what the policy remembers of its last decisions.
- **Time per decision** in a cast: median 0.28 ms before and after.
- **What-if** (`whatif.py`), each cast from five moments (0 to 1.2 s after the launch). Assumed: 540 units/s, a new heading after 0.03 s, a dash of 320 units over three decisions (live139) protecting from 0.05 to 0.29 s, decisions when recorded, a burn each 0.1 s within 31 units of a beam, no pillars, no Calls.

| Burns: old, first version, now | At 540 units/s | At 290 units/s | Dashes at 540, old and now |
|---|---|---|---|
| live121, live125, live138, live139 (worked on) | 312, 185, 110 | 697, 480, 425 | 209, 95 |
| live128, live131, live134, live136 (kept aside) | 108, 27, 21 | 262, 184, 144 | 82, 32 |

  290 is a slow walk, as a test of the assumption; his steady pace in these casts was 582 (median).
  By cast, at 540: 25 better, 5 the same, 1 worse (live121's first, 0 to 1).
  **live125's last cast** (30, 53, 24): the first version was worse there by its own fault, not by the 1.1 s stall as this report said. Outside the stall it burnt 28 times against 13, mostly after a dash that ended just behind the beam Hades faces along; now 12. Such dashes, landing within 5 degrees behind it: 0, 8 and 1 in all casts.
  The model burns too much: on the recorded paths about a third of the looks on a beam came with a real hit. Only the direction counts. The fights kept aside have by now been run with three forms of the change, so they are not unseen, but nothing was chosen by them.
- **Nearer to Hades**: he ends a cast 667 units from him on average in the what-if, 868 before (the review's own figure: 656 and 749). Looks within 435 units after 2.6 s: 109 of 3,277, 78 before. So the next swing finds him in reach more often.
- **Other blows** in the what-if, old and now: rings that hit 10 and 13 (at 290 units/s 9 and 7); looks inside the urns' hands 153 and 164 (162 and 205); presses 42 and 44. The hands may cost him a little more.
- **The repository's own model** (`tests/offline_hades_fight.py`, not used for tuning, same seeds), HP a minute:

| | Beam | All | Others |
|---|---|---|---|
| Second bar from half, eighteen beams, 120 seeds | 632.0, -335.3 (SE 29.5) | 1040.7, -342.7 (32.2) | each within 1.3 SE of none |
| Second bar from full, 80 seeds | 255.8, -76.8 (14.4) | 585.4, -74.3 (14.9) | thrust 20.6, +2.6 (1.2); the rest within 0.5 SE |

### Live check
Count casts of beams with at least one beam hit while Hades is in the picture, whatever else caused it. Base: 8 of 31 casts in eight fights. Two more casts (live125 at 2720.6, live136's second) had their hits with him out of the picture; those are 375's.
- **Pass**: at most 1 of the next 12 casts. That is consistent with a gain and no proof: unchanged code would do it about 14 times in 100 (none of 12: 3 in 100).
- **Revert**: 6 or more of 12 (unchanged code: 6 in 100), or 2 hits by Hades' swings, spin or thrust within 1 s after a cast's end in those 12. Base for these: none after 31 casts (the nearest came 1.24 s after, live125's last).
- Told separately: hits after a gap of more than 0.2 s between decisions, and after a Call; this change does not touch their causes.

### Open
- **The Call**: in the last 0.4 s of Poseidon's surge the policy orders a dash that does not come and then counts as spent. It also steers into Hades while his beams are out. Seen once (40 HP); the code is not only for beams, so it is left alone.
- **The stalls** cost 42 HP. Over 0.2 s between decisions: 4 times in live138's casts, once each in live125's and live131's, never in the other five fights.
- **`self._hp or 1.0`** also stands in the times of his other blows (`_wound_up`, `_blows`): with his bar at 0 they are expected a fifth too late. Left, as this handoff is for beams only.
- Close to Hades, inside 340 units, little has changed: live121's second cast burns 23 and 18 in the model.

## Second review (a fresh Codex session, 30 December)
Taken by the lead, tested, not re-reviewed:
- Where the gaps are narrow the room of a beam is cut short, and a beam just behind him, nearer than its own width, no longer called for the dash (360 units out, 30.7 degrees from the facing). The beams as they are now count for that too.
- The what-if gives the same totals with it: 131 burns at 540 units/s, 569 at 290.
- Open: what standing nearer to Hades costs in swings, rings and urns shows only live.

# 410: Tiny Vermin's ram and burrow
Status: DONE (live check open)
Owner: Codex (implementation), lead (analysis)

## Goal
The giant rat of the Temple of Styx (`CrawlerMiniBoss`, room `D_MiniBoss03`) costs the agent far less health, with no change in any other fight.

## Context
live151 met it for the first time on record: 260 HP in 97 s (175 by nine rams, 82 by eight burrow shockwaves), and the next fight with Hades was lost. `runtime/analysis/410/live151.jsonl` holds the visit's raw rows (its `live148.jsonl` is another mini-boss in the same room), `tl.py live151 FROM TO` prints a timeline, `rams.py` every ram.

- **Ram** (`CrawlerRushMiniBoss`, WeaponData.lua: PreAttackDuration 1.5, tracks him while it charges). The cue is `windup.name == "CastDustBullRushLeft"`, an effect drawn on screen; it is gone from the row after about 1.2 s. The ram starts 1.51 to 1.64 s after the cue (one at 1.84) and hits 0.09 to 0.39 s later: nine hits in 14. `_LUNGE_REACH` in `heuristic.py` (reach 500) makes him dash at the cue's first look and again as often as he can, so the dash is spent when the ram comes.
- **Burrow** (`CrawlerReburrow`): it goes under for 1.5 s, its place jumps (584 units in one look at 23.25 s), and a shockwave (`CrawlerReburrowShockwave`) follows 0.8 s or so after the jump: 14.22, 24.08, 31.92, 41.72, 44.82, 47.70, 74.30, 105.77 s. He walks up to it and swings in that time. Measure the times and the shockwave's reach yourself, hits and misses.
- A dash protects him 0.05 to 0.29 s after its order and recharges in 0.85 s; decisions come about every 0.106 s. He walks 540 units/s.
- The same idea for Asterius' charge: `_bull_rush`, `_bull_dash` in `heuristic.py` (handoff 310).

## Scope
A small module of its own in `agent/policy/` with its hooks in `heuristic.py`, tests in `tests/test_tiny_vermin.py`, and this file's Report. Gated by the enemy's name, so every other fight stays exactly as it is. The policy reads `obs` only: visible information, no hidden timers. Timing from the moment a cue or a jump became visible is fine.

## Acceptance criteria
- Ram: no dash for it early in the wind-up; one is kept back and ordered so that its protection covers the moment it reaches him; no swing or cast that would still hold him then. He may fight on earlier in the wind-up.
- Burrow: after the visible jump he is out of the shockwave's reach, or dashes through it, when it comes.
- Walls, poison pools, rats and other shots keep the checks other dodges have (`check_reflex` or the like).
- Tests that fail without the change, among them one with recorded rows' numbers; a test that another enemy with the same cue is untouched.
- A replay of the 14 rams and all burrows with the new code: when each dash is ordered, and what share would be covered. Say plainly what a replay cannot show.
- `tests/test_heuristic*.py` files that touch wind-ups pass; pyflakes clean.

## Report

Implementation complete. Pending independent review and a live check.

- `agent/policy/tiny_vermin.py` tracks the observed ram cue past its disappearance, estimates contact from visible range and closing movement, and detects a burrow from consecutive on-screen positions of the same enemy. The ram estimate uses a nominal launch time only at close range. Late or distant launches need visible closing movement. The tracker resets on a room visit.
- `agent/policy/heuristic.py` exempts this enemy's cue from the generic immediate dodge in this room. Early attacks can continue. Attack, special and cast are withheld before predicted contact. The ram prefers a dash across its line. A burrow starts a guarded walk out of a 400-unit circle, followed by a hold outside it. If the wave is due and the wall leaves no improving step, a safe dash can still shield the hero. The existing terrain, landing, poison, rat-bite and shot checks apply. A competing bite can still take the dash.
- `tests/test_tiny_vermin.py` covers the recorded ram and burrow positions, early and late weapon presses, another enemy sharing the cue, visibility and room reset.

### Offline replay

Scripts and outputs are kept in `runtime/analysis/410/`. `replay410.py 0` and `1` feed alternate pairs of frames through `HeuristicPolicy.act`. Both phases use the same recording and are a check on sensitivity to which frame lands on a decision. Damage timestamps are used only for scoring. `project` additionally advances the hero from the first visible jump using the commanded heading, nominal dash distance and 540 units/s walk speed. The recorded boss and hazards stay in place on their recorded timeline. Distances are the last projected positions sampled at or before the hit.

Fourteen rams completed. A further cue at 106.259 s had no resolved ram in the recording. The table gives the dedicated dash orders in seconds after cue onset. A dash covers an old hit on timing alone if ordered 0.05 to 0.29 s before it. The orders cover **8/9** and **5/9** of the recorded contacts in phases 0 and 1 respectively. The five rams without logged contact cannot be scored for protection. No attack, cast or special was ordered while the late-ram weapon hold was active.

| Cue in visit (s) | Recorded contact after cue (s) | Phase 0 order and coverage | Phase 1 order and coverage |
| ---: | ---: | --- | --- |
| 14.713 | 1.717 | 1.589, covered | 1.536, covered |
| 18.399 | No hit | 1.630 | 1.680 |
| 24.582 | 1.804 | 1.675, covered | 1.624, covered |
| 35.450 | No hit | 1.956 | No ram dash |
| 48.204 | 1.736 | 1.625, covered | 1.573, covered |
| 55.406 | 1.609 | 1.568, late | 1.618, late |
| 58.774 | 1.955 | 1.676, covered | 1.625, early |
| 62.758 | 1.959 | 1.706, covered | 1.656, early |
| 69.086 | 1.688 | 1.477, covered | 1.529, covered |
| 74.795 | 1.842 | 1.747, covered | 1.799, late |
| 80.992 | No hit | No ram dash | No ram dash |
| 85.793 | No hit | 1.657 | 1.710 |
| 92.680 | 1.752 | 1.615, covered | 1.666, covered |
| 96.623 | No hit | 1.560 | 1.612 |

Separate rat-bite dodges spent the dash during the 35.450 and 80.992 s rams. The late ram at 80.992 s was moving away when seen to start. The fast hit at 55.406 s remains a timing risk with either phase. The two later contacts at 58.774 and 62.758 s show how estimates based on the first approach can be early when the rat takes longer to close.

The recording shows 13 abrupt displacements of the boss and eight logged shockwave hits. The eight hits were 0.820 to 1.373 s after the jump, at sampled radial distances of 89 to 338 units. The 400-unit clearance is a policy margin. The five other jumps have a nearby generic visible fire cue, whose weapon is unlabelled, so the table marks those times as estimates. The original hero was outside 400 units at four of those cues. No damage event identifies the exact wave timing or hitbox for the other jumps.

The movement projection covers **8/8** logged shockwave hits in each phase. For each jump, the table shows projected range at the hit or estimated fire time and any dedicated dash order relative to the jump.

| Jump in visit (s) | Hit or estimated fire after jump (s) | Original range (units) | Phase 0 range and dash | Phase 1 range and dash |
| ---: | --- | ---: | --- | --- |
| 9.721 | 1.095 estimated | 431 | 405, no dash | 420, no dash |
| 12.850 | 1.373 hit | 171 | 422, no dash | 421, no dash |
| 23.253 | 0.832 hit | 91 | 96, dash at 0.723 | 333, dash at 0.781 |
| 30.913 | 1.012 hit | 182 | 192, dash at 0.784 | 187, dash at 0.732 |
| 40.818 | 0.899 hit | 166 | 422, no dash | 426, no dash |
| 43.765 | 1.057 hit | 338 | 451, no dash | 446, no dash |
| 46.839 | 0.865 hit | 190 | 412, no dash | 411, no dash |
| 53.574 | 0.925 estimated | 1332 | 1332, jump unseen | 1343, jump unseen |
| 67.597 | 0.852 estimated | 141 | 409, no dash | 408, no dash |
| 73.483 | 0.820 hit | 89 | 500, no dash | 470, no dash |
| 91.083 | 0.883 estimated | 446 | 453, no dash | 446, jump unseen |
| 101.561 | 0.959 estimated | 504 | 597, no dash | 612, no dash |
| 104.546 | 1.221 hit | 142 | 435, no dash | 403, no dash |

This is a timing check and movement projection using one recorded visit. It cannot establish damage saved, whether an order becomes a successful in-game dash, actual wall collision, weapon recovery, later tracking from the hero's changed trajectory, or how the adds and boss react. The two wall-limited burrows rely on the dash window and the projected 403-unit exit has little margin. Occluded or small jumps can go unrecognised, and the policy keeps its ordinary priority for poison and other incoming attacks. Check these in a subsequent live visit.

### Verification

- Under the shared lock, `-m pytest -q -p no:cacheprovider tests/test_tiny_vermin.py tests/test_policy_heuristic.py tests/test_asterius_swings.py tests/test_chariot.py` passed all 418 tests. Five selected regressions were also run against the previous policy and all failed as expected.
- The locked `-m pyflakes scripts agent tests/test_tiny_vermin.py` and `git diff --check` passed.
- `compare410.py` replayed the other mini-boss in the same room from live148. All 1,282 actions matched the previous policy across the two phases.
- The full suite and live check are for the lead. The game, mod and saves were untouched.

### The two reviews and the lead's fixes (tested, not re-reviewed)

Both (a fresh Codex and a fresh Claude session) said: merge after fixes. The tables above are of the first version; the ram orders are the same after the fixes.

- A jump of 229 units on a decision later than 0.112 s was not seen: after a stand of 0.3 s a lower speed is enough.
- Poisoned he kept his dash back and never used it: now the dash at the blow itself comes before the way to the pool.
- Outside the circle he stood still: now he fights on, and only what would take him back in is held (`_keep_off_wave`). The hold ends 0.35 s after the first shot seen (the hits came with it or up to 0.27 s later).
- A short walk no longer stands in for the dash once no walk can get him out in time; without a safe dash the walk stays.
- A dash that was never sent is not counted as spent.
- Before there is a camera picture the common dodge stays in place.
- No dash for the wave after its last blow.

Replayed again: 8 of 8 recorded shockwave hits avoided in both phases, two of them by the dash; ram orders unchanged (8 and 5 of 9). The other mini-boss of the room: 1,282 actions, none different. Nine planted faults were each caught by a test. The ram's times were left alone: no variant either reviewer tried was clearly better on nine hits.

### Live check

`CrawlerMiniBoss` met once in all sessions so far. `runtime/analysis/410/cut.py LIVE`, then `rams.py` with that log: hits per ram, base 9 in 14; shockwave hits per jump, base 8 in 13. After 14 rams pass at 4 hits or fewer, revert at 9 or more; shockwaves pass at 3 or fewer. Look at any stand of over 3 s in the room.

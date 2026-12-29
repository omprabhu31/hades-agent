# 345: The dash out of a god's marks keeps clear of the pair

Status: DONE, for review (not merged)

## Goal

Before any of Theseus' god marks (342) is opened to the policy, the dash out of one (about 7 HP a hit) must not end in, or lead through, something worse: the line of his spear, his spin, the reach, swing or charge of Asterius, or either body.

## Context

- The second review of 342 showed that `check_walk` vets a short stride only, and that `_safe_dash` knows walls, traps and shots but nothing of the two bosses. Its cases: a dash across a spear lane 250 units away, and one through Asterius 240 units away.
- All kinds stay out of `VISIBLE_AGE`, so nothing of this is live yet.

## Change

- `_stadium_threats` keeps this decision's zones in `_stadium_zones`, also a charge or throw he is clear of at the moment. Its return value and every other state are as before.
- `_dash_off_the_pair` (new, `agent/policy/heuristic.py`) judges a heading with these zones and their own `clearance`. It adds what `_stadium_threats` leaves out because the hero fights on or walks for now: the wind-up of a swing or a charge (`_BULL_CLEAR`, 560), the spear in flight, and the lane through the hero while the spear can be let go before he has landed and walked out of a lane.
  - The landing range (0.75 to 1.3 of the dash) must be outside every zone, also one he stands in now, because the dash is gone when the blow comes. The way must be clear of every zone he is outside of.
  - Bodies: the way comes no nearer than 220 units to Asterius (`theseus_spin.BULL`) and 140 to Theseus (`_SHIELD_ORBIT`), or, if he is nearer already, no nearer than he is. Only a boss in the picture has a body.
  - If he can't tell where a spear about to come is thrown from, no dash.
- `_out_of_marks` has an optional `dash_clear`. A refused heading ranks last and is never taken, so another heading, the best walk or the original action takes its place. Only the god marks pass it. Wrath and the Pest's bombs do not.
- `GodMarks` leaves out marks that neither a walk nor a dash can reach before they strike. They could not count before either.

## Verification

Scratch and outputs: `runtime/analysis/345/`. "Before" is the branch's start (ac708389).

- `tests/test_theseus_marks.py`: 18 passed. Before the change 9 of the 11 new cases fail. The two that pass on both are the dash that is still taken because it is safe, and the boss out of the picture. The new cases replace nothing of the policy, except that the one for the aim switches off the walk across the spear's line, which otherwise goes first.
- The reviewer's first case has no Theseus in it, only a replaced `check_walk`, so `check_harm.py` still prints that dash. The test has the real thing: the lane on which the spear comes back, 250 units away. In the second case he now dashes west, 526 units from Asterius at the nominal landing (before: 60).
- Stadium and mark tests (the four files of the task, `test_theseus_back`, `test_theseus_spear`, `test_stadium`, `test_asterius_swings`, `test_bull_charge`, `test_shield_spin`, `test_fury_lightning`): 209 and 197 passed. `pyflakes` clean on the changed files. The full suite was not run (a game was running).
- No mark in view (`same.py`): identical actions before and after over 1,482 decisions of live126 and 1,434 of live128.
- 342's constructed marks (`replay.py`; centres are proxies at the hero, so this is no forecast):

| Cut | Hits without marks | Hits before | Hits after | New dashes before / after | Attack time lost before / after (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| live121 | 1 | 0 | 0 | 4 / 4 | 224 / 224 |
| live126 | 2 | 2 | 2 | 12 / 12 | 103 / 103 |
| live130 | 11 | 5 | 4 | 11 / 11 | 1,082 / 1,082 |

- In both passes of the same three replays (`veto.py`) 18 dashes stayed as they were, 10 went another way and none was given up. No look had all eight headings refused.
- Cost of a whole decision, processor time, beside the running game (`cost.py`, two runs each, 42 marks at random places): median 1.00 and 0.99 ms before, 0.75 and 0.71 after; over a wider field 0.75 and 0.72 before, 0.38 after. Slowest decision after: 1.67 ms. The first reviewer's own script gave 1.4 to 2.3 ms before and 1.3 to 1.7 after, not the 5 to 8 ms noted then.

## Open

- Only the dash is checked. A walk out of a mark is still vetted by `check_walk` alone, which knows the drawn attacks but no body, so he may walk up to Asterius. It is looked at anew at each decision.
- The rule is strict: within 560 of a swing being wound up hardly any dash qualifies, and he walks or takes the mark.
- Artemis' real slots were not used for the cost, only random places and the reviewer's grid.

## Live check

Nothing to see until a kind passes 342's live gate and is opened. Then, for each dash out of a mark (`_mark_due`): no hit by the spear, the spin or Asterius within 0.5 s after it that began from a place clear of that attack. One such hit with the attack drawn before the dash is a fault of this check: close the kind again. Also count the marks that hit him while a dash was ready and refused. If they cost more than 342's bar allows, relax the 560 first.

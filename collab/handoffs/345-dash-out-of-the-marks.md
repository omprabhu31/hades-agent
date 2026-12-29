# 345: The dash out of a god's marks keeps clear of the pair

Status: DONE, merged 30 December 2026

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

- (First version; for the numbers after the review see "First review".) `tests/test_theseus_marks.py`: 18 passed. Before the change 9 of the 11 new cases fail. The two that pass on both are the dash that is still taken because it is safe, and the boss out of the picture. The new cases replace nothing of the policy, except that the one for the aim switches off the walk across the spear's line, which otherwise goes first.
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
- The rule is strict: within 560 of a swing being wound up, or 780 of a leap, hardly any dash qualifies, and he walks or takes the mark.
- Artemis' real slots were not used for the cost, only random places and the reviewer's grid.

## Live check

Nothing to see until a kind passes 342's live gate and is opened. Then, for each dash out of a mark (`_mark_due`): no hit by the spear, the spin or Asterius within 0.5 s after it that began from a place clear of that attack. One such hit with the attack drawn before the dash is a fault of this check: close the kind again. Also count the marks that hit him while a dash was ready and refused. If they cost more than 342's bar allows, relax the 560 and the 780 first.

## First review (Antigravity, 29 December): merge, with small gaps; closed

1. **Tilted lanes.** `_Aside` turns the lanes of the charge and the pair's throw by up to 40 units at the hero, to steer his walk. A dash could land 119 units from the true line of a charge (130 wanted). `_as_aimed` now puts both lanes straight through the hero for this check. The walk still uses the turned ones. The reviewer's `probe_geom.py` counts 0 violations (1 before). Its notes on a charge that keeps to its facing of 180 degrees remain: he turns with the hero as he runs.
2. **The leap before the take-off.** Guard added: from the wind-up until he is in the air, no dash may land within 780 units of him (`_LEAP_REACH`, the length the lane already had). In the air his lane counts, as before. The data, from ten recorded cuts (`leaps.py`, `leap_stats.py`; live115 to 117, 121, 123, 125, 126, 128, 130, 131):
   - 261 leaps, 9 of which hit (11 to 16 HP a blow, one leap struck twice). The middle flight was 571 units, nine in ten up to 581.
   - Of the 253 that flew 100 units or more, 63 came down 25 degrees or more off the line from him to the hero at the first look. 6 of those hit, against 3 of the other 190. So the lane of the first look does not tell where he comes down.
   - He does not simply follow the hero: of 90 leaps in whose wind-up the hero moved 20 to 120 degrees round him, only 10 flew nearer to the new line than to the first.
   - All 9 hits caught a hero within 400 units of the landing (158 leaps). None of the 103 that landed farther off did.
   - Limits: nine hits are few, the turn includes what he walked during the wind-up, and none of these dashes was one out of a mark. The guard costs at most a mark or so for the 0.3 to 0.4 s of a wind-up, and keeps the dash for the leap.
3. **Tidied.** Each zone is kept once, and `_stadium_zones` and `_rush_zones` are reset with the room.
4. **Tests.** The Minotaur's body asks for 219. New cases: the charge's true line and the throw's, each with all eight headings sent before; the spear just thrown, by its flight alone; a leap before and after the take-off; a spin under way; all eight headings refused (the original action, or a walk if one saves a strike; with the check switched off he dashes in both); zones kept once and none for the next room. The spear, leap, throw, spin and charge cases ask `_dash_off_the_pair` directly, because another dodge often decides first.

Verification after these changes:

- `tests/test_theseus_marks.py`: 39 passed. Of the 21 new cases 11 fail on the first version (f43a4f58): the charge, the throw, the leap and the zone kept twice. The spear, the spin and the refused headings were right already and are now covered.
- With the stadium, mark and Elysium test files: 448 passed. `pyflakes` clean on the changed files. The full suite was not run.
- No mark in view: the same hashes as before over live126 and live128.
- The three replays and the counts of `veto.py` are unchanged from the first version: no wind-up of a leap changed a decision there.
- Cost with 42 marks: median 0.69 ms, slowest 1.59 ms.

## Second review (Codex, 29 December): fix first; done by the lead

- A living boss below half a hundredth of his health is sent with a bar of 0.0 and lost his body in the check. The dead have no row at all, so the bar is no longer asked.
- A charge that had run past the hero still forbade every heading. The circle of 560 now holds only until the launch; after it the lane counts, as long as he comes on.
- Open, for the live check: a leap from just over 780 units that turns by 35 degrees can come down 287 units from the end of an allowed dash. No recorded hit shows it.
- Three new cases; they fail without the change.

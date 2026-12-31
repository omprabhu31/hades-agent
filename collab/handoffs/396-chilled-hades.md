# 396: Hades slowed by Demeter's Chill
Status: IN PROGRESS
Owner: Claude (a session, while Codex is out of usage)
## Goal
He answers Hades' blows at the right moment also when Demeter's Chill slows Hades.
## Context
- Lead, `runtime/analysis/396/waits.py LIVE` (time from the drawn wind-up to the launch; live143's first fight without Chill against live141, live142 and live144 with a boon of Demeter): cast 0.51 against 0.57 s, first arc swing 0.66 against 0.74, thrust 0.35 against 0.40, chained spin 0.35 against 0.40 to 0.42, eighteen beams 1.21 against 1.36, spin 0.61 against 0.69. So all about 1.13 times as long, as 355 found for Asterius (`_BULL_CHILLED`). Some waits in the chilled fights are the ordinary ones: the Chill builds up and wears off (8 s).
- `agent/policy/styx.py` knows nothing of it: `_wound_up` takes the ordinary waits (times 0.8 below half of the second bar). Four of the last five fights had a boon of Demeter that chills. In those five fights 943 of 2,266 HP came after dashes pressed early or already spent (395); how much of it is due to the Chill is not known, and with 0.05 to 0.09 s for most blows it may be little.
- Precedent and pattern: `collab/handoffs/355-chilled-asterius.md`, `heuristic.py` (`_bull_pace`, `_chilling_blows`, `_chills`). 395's additions in `styx.py`: `reckoned`, `_BEAM_EARLY`, `_BEAM_LATE`.
- Cuts of the five fights: `runtime/analysis/395/live14{1,2,3,4}.jsonl`; replay and what-ifs there (`replay.py`, `whatif.py`, `review-claude2/hide.py`); offline model `tests/offline_hades_fight.py`.
## Wanted
1. How well his pace can be known from what is drawn: his last wind-ups seen from pose to launch, the hero's boons (HUD), the hero's blows on him. How often would each way be right, by blow, and what does a wrong guess cost each way?
2. Which hits of the five fights would the right pace have changed? Count them (dash too early for the blow, dash in time with the right clock).
3. If it pays, the smallest change: the waits scaled while he is known to be slowed, the other parts (enraged, out of hiding, chained) in the right order. If it does not pay except for the beams, do only the beams. "No change" is valid.
## Rules
Visible information only: the policy reads `obs`, never `info`; no effect flag that is not drawn, no change of the mod, no gate for estimated shots. Nothing outside `D_Boss01` may change, and nothing without a boon of Demeter.
## Scope
`agent/policy/styx.py`, `heuristic.py` only where it hands something to it, tests, this handoff; scripts in `runtime/analysis/396/`.
## Acceptance
Tests that fail without the change; replay over live131 to live144 with the count of changed decisions with and without her boons (none without); a what-if with its assumptions; live marks (base, pass, revert).
## Report

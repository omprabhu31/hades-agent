# 085: Tisiphone avoidance from her drawn charges (084 proposals 1-3)
Status: DONE (merged; Grok APPROVE at 06806e5; Antigravity's test gaps closed in round 2, c281e12, each new test checked against its mutation). Open: attacks about halve in replay (slower kill); age cut-offs and the clockwise ring come from three charges; side beams and lightning (084 proposals 4 and 5) not handled. Needs a live Tisiphone fight.
Owner: Claude subagent (Codex out of usage until 20:24 GMT)

## Goal
Against Tisiphone (`Harpy3`, A_Boss03) the hero stops attacking through her drawn charges: it moves away from `Fury3BeamCharge` (whip chain or orb ring) and sidesteps `TisiphoneWhipLassoCharge`, and keeps clear of the orb ring after a ring-length charge. These caused both kills in session 070.

## Context
- Read the 084 Report first (`collab/handoffs/084-tisiphone-deaths.md`) and the Furies section of `docs/knowledge/enemies_bosses.md`. Proposals 1-3 are this task. Proposals 4 (side beams after the lunge) and 5 (lightning centres into obs) are not.
- Key facts from 084:
  - `Fury3BeamCharge` is exported in `obs` (enemy `windup`). If it is still showing after 0.55 s, it was the whip chain in every sample. If it ended by 0.50 s, it was the 36-spoke `HarpySlowBeam360` ring, whose orbs hit 1.1 to 2.1 s later.
  - Whip combo 3 is a 450-radius burst.
  - `TisiphoneWhipLassoCharge` is in `obs` for the full 1.0 s before each lasso hit, but not in the dodge tables, so the agent stood and attacked through it. The lasso reaches about 1100.
- Existing machinery to reuse: the wind-up reflex and dodge tables in `agent/policy/heuristic.py` (`_windup_reflex`, the Alecto rage hold from 064/069/076, and Meg's fan reconstruction). Shot positions in `info.shots` are logging only and must not be used as policy input. The orb ring must be reconstructed from Tisiphone's visible position and facing when the pose ends, as Meg's fan is.

## Scope
- May edit: `agent/policy/heuristic.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/env/navigation.py` (083 is changing it), `agent/macro/`, `scripts/`. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input (drawn poses as exported in obs, positions, facing, HUD); hidden values (info.shots, AI timers) only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files; quote game scripts only as short cited excerpts.
- British English, no em-dashes.

## Acceptance criteria
- Tests (fail before, pass after):
  - With `Fury3BeamCharge` on Tisiphone within reach, the policy does not attack and moves away; it does not dash back towards her centre while a ring may follow.
  - After a charge that ends by 0.50 s, the hero keeps out of the reconstructed ring band until the tick window passes.
  - With `TisiphoneWhipLassoCharge` within about 1100, the hero sidesteps rather than standing and attacking.
- Replay check: run the policy offline on the two session 070 fights. live070b A_Boss03 is in `runtime/logs/live070b.jsonl`. live070d A_Boss03 is in `runtime/logs/live070c.jsonl`, where live070d also logged. Report how many decisions in the 1 s before each recorded hit would now differ (move away or no attack instead of attack), and confirm Megaera and Alecto decisions are unchanged.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` are clean. `git diff --check` is clean.
- Commit on branch `fix/085-tisiphone-avoidance` only. Do not push.

## Report
Claude subagent (Opus 5.5), 2026-12-06. Branch `fix/085-tisiphone-avoidance` from main at 748c224 (main had moved on from da1f1f9 to the 083 merge; 083 does not touch these files). No game launch, no input sent, no `info` field read by the policy.

### Changes
- `agent/policy/heuristic.py`
  - New `_tisiphone_threats` (scored with the other ranged threats in `_choose`, like Alecto's). Inputs: Tisiphone's visible position, facing and `Fury3BeamCharge` age, and game time from bridge frames.
    - While the charge is drawn: a 520-unit disc round her (combo3 radius 450 plus the hero), urgent so a dash out is allowed. The escape dash is scored by clearance, so it never heads back to her centre.
    - When the charge ends, the last sampled age decides what follows. At 0.50 s or later: whip, disc held 1.6 s (combo1 to combo3 was 1.3 to 1.4 s in session 070). Below 0.35 s: the combo2 charge, disc held 0.8 s for combo3. From 0.35 to 0.52 s: ring. 0.50 to 0.52 counts as both.
    - Ring: `_tisiphone_ring_lanes` rebuilds each orb's path over the next decision from where she stood and faced when the charge ended. Data from the game files: 3 ticks 0.9 s apart, 36 orbs 0.025 s and 10 degrees apart, speed 475, range 2000. The orbs turn clockwise from her facing. That sense was fitted to the eight live070b ring hits: every hit fell within 14 to 78 units of a predicted orb, against 69 to 235 for the other sense. The shot ledger was used only for this offline fit. Each orb path is a lane 40 units wide with one bridge frame of clock pad.
    - Inside about 460 units of her, neighbouring orbs leave no gap the hero fits through, so a core disc of that radius stays up until the last tick's orbs have passed it. The ring expires once every orb is past 2000 units.
    - Whenever the hero is inside any Tisiphone zone, `act` turns ATTACK/SPECIAL into IDLE (an attack roots him).
  - `TisiphoneWhipLassoCharge` added to `_LUNGE_REACH` at 1100, so the generic sidestep runs. New `_DASH_FROM_AGE` makes it walk across her line until the pose is 0.75 s old and dash only after that, because she tracks the hero through the 1.0 s charge.
- `tests/test_tisiphone.py` (new, 6 tests) uses positions, facings and ages from live070b.
- `tests/offline_tisiphone_replay.py` (new) replays the old and new policy on the recorded decisions.
- `docs/knowledge/enemies_bosses.md`: ring geometry (tick timing, spiral, clockwise fit, dense core) and what 085 does. Two sentences reworded to past tense now that the heuristic has these cases.

### Tests: fail before, pass after
Checked by swapping main's `heuristic.py` in: all 6 fail on main and pass on this branch.
- `test_whip_charge_leaves_instead_of_attacking` (live070b 39925): main attacks from 26 units.
- `test_whip_hold_after_long_charge_keeps_off_her`: main attacks after a 0.62 s charge ends.
- `test_ring_charge_does_not_dash_back_to_her_centre`: hero at 155 units, facing her. Main attacks or closes; new moves away during the charge and does not attack or dash towards her after it.
- `test_ring_band_is_avoided_until_the_ticks_pass` (live070b 39838 to 39859, hit at 39860): the new step ends at least 40 units from every orb path, recomputed independently in the test. Main walks into the third orb's path (20 units). After 7 s the decision equals a fresh policy's.
- `test_lasso_charge_sidesteps_instead_of_attacking`: crosses her line, no attack, no dash before 0.7 s, one dash after.
- `test_other_furies_unchanged_by_tisiphone_state`: fails on main only because the new state attribute is missing. It guards that Meg and Alecto rooms are unaffected.

### Replay check
`PYTHONPATH=.:tests conda run -n hades python tests/offline_tisiphone_replay.py <main heuristic.py> <main checkout>`, open loop on recorded obs, with a "decision" being a logged action frame:
- live070b A_Boss03: 616 decisions, 32 hits. In the 1 s before a hit there were 251 decisions; 92 now move away or hold fire where the old policy attacked or did not move away. Attacks in those windows: 26 before, 5 after. By weapon (decisions changed / window decisions): ring 44/100, combo1 18/30, combo2 14/20, combo3 15/20, lasso 33/70, lasso lunge 1/10, side beams 0/70.
- live070d A_Boss03 (in `live070c.jsonl`): 226 decisions, 12 hits. In the windows 50 of 111 changed. Attacks 17 before, 6 after. By weapon: combo1 17/30, combo2 23/30, combo3 10/10, lasso 9/10, lightning 0/30, side beam 0/10.
- Megaera and Alecto, identical decisions (corrected in round 2): the committed script replays only live070b and live070c, so it reproduces A_Boss01 live070b 556 and live070c 237, 339, 711, and A_Boss02 live070b 351, with 0 differing decisions in each. The session058, session059 and live070 counts listed in round 1 (A_Boss01 live070 1065; session058 734, 399, 924; session059 1013, 676, 1001; A_Boss02 session058 593, 586, 670; session059 434, 326) came from an ad hoc run that was not committed. They cannot be reproduced from the repo and were not re-run in round 2.

### Verification
- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q tests`: 1321 passed, 16 skipped. The skips are all missing local data (live032 Asphodel extract, A_Combat11 and A_Story01 geometry, agent3 log), not this change.
- `conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check`: clean.

### Open issues
- An open-loop replay only shows that decisions change, not that hits are avoided. Whether the hero actually escapes needs a live fight.
- Over the whole fight the policy attacks less: 60 to 32 in live070b and 26 to 15 in live070d. This is the cost of keeping 520 and 460 units off her through charges and rings. It may slow the kill. Watch the boss bar in the live check.
- The 0.35 / 0.50 / 0.52 cut-offs and the clockwise sense come from three ring charges and session 070 only. If her facing changes between the last charge sample and the first orb, the lanes will be off. The dense-core radius uses a 40-unit margin, which is an estimate.
- The lasso dash at 0.75 s is untested live. Its root (0.75 s) is still not an observation.
- Not done, as scoped: side beams after the lunge (proposal 4, 0 of 80 window decisions changed) and lightning (proposal 5, 0 of 30).

### Round 2 (lead, after review of 06806e5)
Grok APPROVE: the age bands match both fights; she is still attacked, though more slowly; the ring geometry matches the scripts. Antigravity CHANGES REQUESTED. It found no correctness, visible-information or safety defects, but three rules are not load-bearing: mutating each leaves every test passing. Round 2 (tests; code only if a test exposes a bug):
- P2: `_TISIPHONE_COMBO2_HOLD` (the 0.8 s disc after a charge that ended below 0.35 s) is untested. Add a post-charge case: within 0.8 s the hero keeps off her and does not attack.
- P2: ring expiry is untested. Mutating `_TISIPHONE_RING_RANGE = 1e9` (never clears `_tisiphone_ring`) passes. Assert the ring state clears after the window, and that behaviour then equals a fresh policy.
- P2: the urgent `tisiphone_dash` flag is never required. Add a case where only a dash escapes in time: a walk step would leave the hero inside the orb path or the whip disc.
- P3 (Antigravity, optional): the whip-hold cancellation on a later non-charge pose, and ring retention when `boss is None` mid-room.
- P3 (Grok, note only): the replay script covers live070b and live070c only. Correct the Report if it implies session058, session059 or live070 were replayed.

### Round 2 report
Claude subagent (Opus 5.5), 2026-12-06. Branch `fix/085-tisiphone-avoidance` at 06806e5, with main (afca4dd and the later log commit e7a637d) merged in; the only conflict was this handoff's Report section, resolved by keeping the round 1 report and the round 2 brief. Tests only: no test exposed a bug, so `agent/policy/heuristic.py` is unchanged. No game launch, no input sent.

New tests in `tests/test_tisiphone.py`:
- `test_combo2_charge_holds_off_her_for_combo3` (P2): a combo2-length charge (ages 0.03 and 0.08) ends; for the next 0.35 s the hero does not attack and every step moves away from her.
- `test_ring_state_clears_once_the_last_orb_is_past_range` (P2): after the live070b ring charge, `_tisiphone_ring` is still set 5 s after the charge and is `None` 8 s after, and the decision then equals a fresh policy's.
- `test_whip_charge_dashes_when_a_walk_stays_in_the_disc` (P2): a whip charge first seen at 0.55 s with the hero 300 units from her. The action is a dash; a 54-unit walk on that heading would end inside the 520 disc and the 300-unit dash ends outside it.
- `test_another_pose_ends_the_whip_hold` (P3): after a long charge the whip hold is set; a lasso pose clears it, and on the next frame without a pose the hero is not inside any Tisiphone zone.
- `test_ring_is_kept_through_a_frame_without_her` (P3): one frame in the same room with no enemies leaves `_tisiphone_ring` unchanged, and the next decision holds fire and ends at least 40 units from every orb path (recomputed in the test).

Mutation check (each applied alone to `heuristic.py`, then restored from git), on `tests/test_tisiphone.py`:
- `_TISIPHONE_COMBO2_HOLD = 0.0`: only `test_combo2_charge_holds_off_her_for_combo3` fails.
- `_TISIPHONE_RING_RANGE = 1e9`: only `test_ring_state_clears_once_the_last_orb_is_past_range` fails.
- `tisiphone_dash` forced to False (`release_dash |= False`): only `test_whip_charge_dashes_when_a_walk_stays_in_the_disc` fails.
- Whip-hold cancellation line replaced by `pass`: only `test_another_pose_ends_the_whip_hold` fails.
- Room-only reset (`key is None and ... != room` reduced to `key is None`): only `test_ring_is_kept_through_a_frame_without_her` fails.
- Unmutated: 11 passed.

Replay re-run: `PYTHONPATH=.:tests conda run -n hades python tests/offline_tisiphone_replay.py <748c224 heuristic.py> <main checkout>` gives the same numbers as round 1 for live070b and live070c (92 of 251 and 50 of 111 window decisions changed; Megaera and Alecto 0 differing). The Megaera and Alecto line above is corrected (P3, Grok).

Verification:
- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q tests`: 1326 passed, 16 skipped (1321 + 5 new; the skips are the same missing local data as round 1).
- `conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check`: clean.

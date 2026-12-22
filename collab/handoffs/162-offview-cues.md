# 162: No attack cues from enemies out of view

Status: DONE, awaiting review
Owner: Codex (saw pose, audit), then Claude (general filter)
Branch: `fix/162-offview-cues`

## Goal

No policy site uses an enemy's pose, wind-up, attack flag or `firedAgo` while
that enemy is off screen (AGENTS.md hard rule 5).

## Context

Codex's first step (eb25384) hid only Alecto's saw pose outside the shared
lightning inset, 910 by 450 around the hero. Its audit, kept below, found the
same gap at most other cue sites. The older whole-row filter
(`filter_offscreen_enemies`, handoffs 099 and 107) stays off.

## Scope

`agent/env/camera_view.py`, `agent/policy/heuristic.py`, tests,
`docs/knowledge/camera_view.md`, this handoff.

## Report

### Change

`CueView` (`agent/env/camera_view.py`) filters the observation once, at the
start of `HeuristicPolicy.act`, and replaces `_alecto_saw_view`. The rules and
their effect on reflex timings are in `docs/knowledge/camera_view.md`, "Attack
cues". No local gate was removed. The splitter's 800 by 400 gate and the
petrify room gate stay.

### Box: the inset, with a wider box as an option for the lead

- The camera centre at room edges is now modelled from the recorded clamp
  requests and checked against 62 clips (same document).
- Inside the inset 74,047 rows had a fresh attack cue; none was outside the
  modelled picture.
- Beyond it, cue by cue (decisions, main, live084 to live095). "Band" is
  between the inset and 1067 by 600; "in picture" uses the modelled centre
  and the recorded zoom, for the enemy's ground point:

| Site | Off inset | Beyond 1067 x 600 | Band | In picture | Band, not in picture |
| --- | ---: | ---: | ---: | ---: | ---: |
| clock samples | 7,932 | 4,330 | 3,789 | 4,315 | 87 |
| bolt state | 2,443 | 1,819 | 676 | 753 | 54 |
| general reflex | 1,304 | 583 | 721 | 737 | 7 |
| stuck veto | 1,013 | 588 | 425 | 638 | 1 |
| Hydra pose / fire | 820 / 529 | 581 / 361 | 242 / 183 | 505 / 294 | 0 / 0 |
| Spreader pose / release | 552 / 348 | 138 / 115 | 428 / 236 | 437 / 247 | 0 / 0 |
| waves | 446 | 315 | 135 | 146 | 0 |
| Witch release / pose | 439 / 376 | 249 / 219 | 202 / 162 | 203 / 172 | 22 / 12 |
| cone fire / pose | 293 / 189 | 92 / 48 | 214 / 156 | 235 / 159 | 0 / 0 |
| Brimstone rows | 240 | 65 | 178 | 174 | 16 |

  Several enemies can count in one decision, so columns need not add up.
- The band is nearly always in the picture by ground point, but near the top
  edge the body is cropped (six of eleven frames inspected). Only the sides
  and the bottom could be widened. That would return 50 of 327 lost dashes.
- Main sources out of the picture: Witches in A_Boss01 (1,361 cue events),
  elite Witches in A_Combat08B (388), the main Hydra head (256). In the
  picture: the main Hydra head (623), Witches in A_Boss01 (446), the
  B_MiniBoss02 Spreader (435).
- Time in view before the threat: of 658 recorded hits by a unit type whose
  off-inset cue main had used in the 1.5 s before, that unit was first in the
  picture a median of 17 s before the hit (minimum 0.55 s). In 134 it had not
  been in the inset. Hits are matched by unit type, not by unit.

### Replay, main against branch

181,082 decisions of live084 to live095 (live085 has no input trace), with
room geometry. Open loop: presses only, no outcomes.

| | Main | Inset (branch) | Wider box |
| --- | ---: | ---: | ---: |
| Changed decisions | | 11,689 | 10,317 |
| Dashes | 4,531 | 4,359 (-327, +155) | 4,392 (-277, +138) |
| Swings | 14,664 | 14,719 (-363, +418) | 14,709 (-287, +332) |

| Room (branch) | Decisions | Changed | Dashes | Swings |
| --- | ---: | ---: | ---: | ---: |
| B_Combat07 | 4,244 | 1,556 | 83 -> 108 | 183 -> 184 |
| A_Boss01 | 9,935 | 1,223 | 422 -> 427 | 781 -> 812 |
| B_Boss01 | 9,590 | 1,048 | 248 -> 183 | 1,106 -> 1,098 |
| B_Combat05 | 4,005 | 1,013 | 72 -> 42 | 238 -> 241 |
| A_Boss03 | 8,619 | 810 | 429 -> 406 | 311 -> 310 |
| B_Combat01 | 3,211 | 756 | 85 -> 56 | 160 -> 162 |
| B_Combat02 | 3,854 | 734 | 48 -> 49 | 163 -> 163 |
| Tartarus, all | 116,234 | 4,611 | 3,023 -> 2,987 | 9,126 -> 9,168 |
| Asphodel, all | 54,794 | 6,822 | 1,336 -> 1,199 | 4,763 -> 4,777 |
| Elysium, all | 6,352 | 244 | 146 -> 147 | 508 -> 507 |

| Unit with an off-inset cue in that decision | Changed / decisions | Dashes | Swings |
| --- | ---: | ---: | ---: |
| Tisiphone | 97 / 143 | 17 -> 1 | 0 -> 0 |
| Hydra, main head | 147 / 879 | 21 -> 13 | 106 -> 112 |
| Wave Maker, B_Combat05 | 112 / 148 | 8 -> 1 | 1 -> 2 |
| Wave Maker, B_Combat01 | 114 / 154 | 8 -> 2 | 0 -> 0 |
| Megaera | 77 / 156 | 5 -> 0 | 1 -> 4 |
| Witches, A_Boss01 | 705 / 1,056 | 24 -> 40 | 40 -> 80 |

Of the 327 dashes lost, 99 had an off-inset cue in the same decision, 306 one
in the 2.5 s before. In the second after those dashes the recordings hold 64
hits (388 HP) by the same unit types, 24 of them (146 HP) within 0.5 s. The
largest shares are the main Hydra head (11 hits, 76 HP), the B_MiniBoss02
Spreader (8, 40) and B_Combat05 Wave Makers (4, 28). The recorded hero took
these hits, so they show exposure, not what either policy would have taken.

### Shots inferred only from the shooter

The bridge exports no ordinary enemy projectiles to the policy. Wave, Hydra,
Spreader, Witch, cone, Pitcher and bomber shots, dive blasts and estimated
Brimstone beams are all inferred from the shooter. Main read 2,558 such cue
events from outside the inset. The branch drops them, so it does not know
about a shot fired off screen even once that shot is drawn on screen. Closing
that needs an export of projectiles in view, which is outside this task.

### Open

- The learned-policy encoder (`agent/env/observations.py`) still reads these
  fields unfiltered. The heuristic does not use it.
- Off-view enemies keep their position, facing and line-of-sight flag.
- `firedAgo` of traps that are not aimed has no view gate in the bridge.
- An enemy that stops being exported (invisible) and returns in view keeps its
  exported ages, of launches too. None did so in live084, live089 and live093.
- A second launch read at the same age as the one before (two decisions at
  0.01 s) is taken for the first and stays hidden if that one was. 74 cases in
  the same three logs, nearly all in one lunge of Alecto's. It errs safe.
- 50 geometry test cases in 7 files place or record the attacker beyond the
  box. They use the `open_view` fixture, which lets their cues through. Five
  are recorded cases that play would no longer reproduce: two Spreader fans
  (`test_bc05_hazards.py`), one Chariot pursuit, one live073 Tisiphone case and
  the Hydra fan.

### Verification

- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2,363 passed, 23 skipped after merging main.
- `/opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent`: clean.
- With `CueView.apply` disabled, 15 of the 26 tests in `tests/test_cue_view.py` fail.
- Measurement scripts and outputs: `runtime/analysis/162-offview/` (ignored) in the implementation worktree.

### Reviews and lead changes

Grok (completeness; no off-view cue left on three logs) and Claude (state,
reference model, figures) approve with changes. Taken on the merge: a launch
already seen stays known when the enemy leaves view and comes back (Grok); a
finished bolt dodge survives its caster leaving view, and a Hydra pose first
seen late no longer decides fan or aimed darts by its length (Claude).
Antigravity approves with changes: its documentation points are in. Not taken:
a tighter test for two attacks of one enemy between decisions (`_renewed`).
Its random sequences find errors both ways, but on the recorded decisions of
live084, live089 and live093 the only ones are the 74 hidden launches above,
and a tighter test could mistake clock jitter for a new attack and show an
unseen one. The inset stays (lead decision, 2026-12-19).
Suite on the merge with these changes: 2,402 passed, 10 skipped, 1 xfailed.

### Off-inset cue audit

Read-only instrumentation of main on 181,082 distinct, matched live084 to
live095 input decisions. This includes live085b. Live085 had no matching
input trace. Counts are per cue site per decision when a source centre
outside the inset reached the indicated policy branch. Counts can overlap
between sites. The probes count cue consumption on recorded inputs, so a
later guard can still choose the same action. Rows are ranked by their
highest site count. Paths refer to `agent/policy/heuristic.py` unless named.

| Rank | Policy site | Off-inset decisions | Effect of the cue |
| ---: | --- | ---: | --- |
| 1 | `_calibrate` | 7,932 / 6,198 | Wind-up samples entering the pose clock and the subset producing a calibration span. Main counts include the saw samples fixed here. |
| 2 | `_windup_reflex*`, `_beam_dodge`, `_windup_escape_zone` | 2,443 / 1,304 / 0 | Bolt state, general reflex and beam reflex or volley state. The escape zone consumes the same cue. |
| 3 | `_drawn_stuck_threat` | 1,013 | A wind-up can suppress stuck recovery. Main counts include the saw samples fixed here. |
| 4 | `_hydra_threats`, `_hydra_main_fire`, `_hydra_hug` | 820 / 529 | Dart/lunge pose and releases or Roar sequence updates. The hug uses cached timings. |
| 5 | `_asphodel_threats (Spreaders)` | 552 / 348 | Anticipated volley and accepted launch. |
| 6 | `_observe_waves` | 446 | Fresh wave release. The concurrent pose can select the pre-recoil facing. |
| 7 | `_ranged_threats`, `_note_witch_volley` | 376 / 439 | Witch charge and bolt lane. Elite volley timing also consumes the cue before the bolt range gate. |
| 8 | `_circle_cone_threats` | 189 / 293 | Anticipated and reconstructed cone pellets. |
| 9 | `estimate_brimstone` | 240 | Estimated launch rows from obs.beams, measured at the exported source. |
| 10 | `_ranged_threats (bombers)` | 151 / 58 | Lob pose memory and fresh fire into lob or cluster classification. |
| 11 | `petrify_shots.PetrifyShots.observe` | 132 / 61 / 3 | Outside the shared inset, 132 decisions supplied a fire-age sample. The existing room-specific gate admitted 61 of those sample decisions and created shots on 3. The tracker also compares age samples before applying its local gate. |
| 12 | `_meg_lanes` | 100 | Beam/lunge pose or replacement pose. |
| 13 | `_asphodel_threats (Pitchers)` | 86 / 36 | Charge lane and accepted launch. |
| 14 | `_asphodel_threats (Divers)` | 72 / 16 | Charge and release blasts. The separate death-bomb predictor has view checks. |
| 15 | `_tisiphone_threats`, `_tisiphone_lunge_threats` | 27 / 72 | Ring/whip and lunge cues. |
| 16 | `_alecto_threats` | 50 / 20 | Rage build and non-saw charge lanes, including the lunge-fan anchor. |
| 17 | `_stadium_spear_lane` | 28 / 3 | Theseus charge/release and recall. |
| 18 | `_chariot_pursuit`, `_chariot_other_windups`, `_elysium_ballista` | 8 / 0 / 0 | Ram tracking, other wind-ups while evading and ram veto while dodging Ballista. |
| 19 | `_ranged_threats`, `_choose`, `_choose_combat`, `_beam_fire_move` | 6 / 0 / 6 | Brimstone joint guard, cue refresh and stand-alone recent-release movement. |
| 20 | `_stadium_bull_lane` | 5 | Leap/swing pose, leaping flag or recent release accepted. |
| 21 | `_ranged_threats (Doomstones)` | 3 | Fresh settled fire accepted for split beams. |
| 22 | `_observe_touchdowns` | 0 | Crusher falling-shadow pose and time. |
| 23 | `_sword_combo_opening` | 0 | Any target’s pose or recent release can veto a local opening. |
| 24 | `_retry_lava_approach` | 0 | Wind-up excludes a matching Crusher from the route retry candidates. |
| 25 | `_choose_combat (recovery punish)` | 0 | Recent release inside a local punish range. |
| 26 | `_adjacent_target`, `_spawner_defence`, `_choose` (burn attribution), `_elysium_close_escape`, `_flame_wheel_escape`, `_choose_combat` (close retreat and aimed swing) | 0 within the accepted close-range or blast bounds | Adjacent cues and burn attribution have local distance limits. A retreat check can also read a distant bomber wind-up to clear retreat state. |
| Checked | `elysium_splitter.SplitterThreat.observe` | 0 accepted outside the shared inset | Its pose-driven point-blank launch estimate already uses a smaller 800 × 400 view box. |

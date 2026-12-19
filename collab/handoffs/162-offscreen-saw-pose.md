# 162: Gate Alecto's saw pose on the camera inset

Status: DONE
Owner: Codex
Branch: `fix/162-offscreen-saw-pose`

## Goal

Start or renew the saw orbit only when Alecto's charge pose enters the
hero-centred camera inset. Keep an active window running when she leaves it.

## Context

The starting main commit was `4f41d0f`. The filter uses the shared
`CAMERA_HALF_WIDTH` and `CAMERA_HALF_HEIGHT` from
`agent/env/lightning.py`. Camera clamps can offset the rendered view near
arena edges, as documented in `docs/knowledge/camera_view.md`.

## Scope

Alecto's saw pose handling in `agent/policy/heuristic.py`, tests in
`tests/test_alecto.py`, the camera note and this handoff. Other pose and
release readers were audited offline.

## Acceptance criteria

- Reject a saw pose outside either axis of the inset. Start the six-second
  window from the first in-view decision, preserve it while she leaves view
  and expire it on game time.
- Compare main and the branch on recorded Alecto fights and other rooms with
  the archived room geometry. Run the full suite and lint.

## Report

The filter removes the off-inset wind-up from the policy's per-decision
copy. This covers both the departure-lane and orbit reactions and keeps the
sample out of the pose clock calibration. A single visible sample gives no
reliable animation age for dating the orbit, so the window uses the game
clock at first sighting. A continuous sighting keeps that date. Finding the
pose again after a gap can renew the window. The existing departure lane
still uses the observed pose age when Alecto is inside the inset.

### Replay

The open-loop comparison used the 26 fights from the 154 evaluation set,
plus the archived live077 fight as a check. Both policies received the same
recorded hero and enemy observations and frame deltas on a six-bridge-frame
sampling cadence. The replay loaded the archived `runtime/geometry` data
and asserted a populated Alecto room grid (90,468 clearance cells).
Counts are policy decisions to press dash or attack. The recording supplies
subsequent positions and outcomes.

| Sample | Decisions | Changed actions | Dash decisions, main → branch | Swings, main → branch |
| --- | ---: | ---: | ---: | ---: |
| 26 evaluation fights | 9,821 | 36 | 1,165 → 1,165 | 622 → 620 |
| Additional live077 fight | 295 | 0 | 37 → 37 | 26 → 26 |
| Other rooms, live084 to live095 | 172,104 | 0 | 4,067 → 4,067 | 14,177 → 14,177 |

Other rooms were replayed at the recorded input frames, with both policies
reset at recorded segment boundaries. The replay covers policy outputs
under fixed observations. Live damage and fight outcomes remain unverified.

The working replay and audit scripts are in the ignored
`runtime/analysis/162/` directory in the implementation worktree.

### Verification

- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests/test_alecto.py -k 'off_view_saw or enters_view or leaving_view'` on the main implementation reproduced all four failures.
- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests` reported 2,257 passed and 23 skipped.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` and `git diff --check` passed.

- `PYTHONPATH=. nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/162/replay.py fights` and the same command with `controls` produced the comparisons above.
- `PYTHONPATH=. nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/162/audit.py` and the companion `audit_petrify.py` produced the audit below.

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

# 094: Keep the stall memory when terrain is unknown
Status: DONE (merged 5a86549, 2026-12-12; needs a live check)
Owner: Codex

## Goal
When every mapped heading fails the aligned terrain check (`terrain_unknown`), the combat policy must stop re-pressing headings it has already seen fail (its stall memory, `_failed_moves`), as long as some other heading is left. The hero must not stand pressing into a wall while a Fury attack lands.

## Context
- Source: live session 072, Tisiphone fight (episode 36, A_Boss03). Analysis in the main checkout at `runtime/analysis/live072/093_check.md` (section 3 and follow-up 1; git-ignored, read only). The hero stood at (5474, 5381), the south edge of the floor beside the colonnade, and pressed `down` without moving: 17.65 to 18.16 s (6 decisions, the combo2 dash `down` did not move him, combo3 hit for 8) and 20.24 to 22.15 s (15 decisions, 4 ring hits, 12 raw). `terrain_unknown` was set on all of these decisions and the pressed heading was in `_failed_moves` on 16 of 17. That is 20 of the fight's 50 raw damage. Other such runs in the same fight (no hit): 36.44 to 36.96 s, 44.47 to 44.69 s, 45.10 to 45.31 s, 98.20 to 99.78 s.
- Code: `agent/policy/heuristic.py`, around line 3055:
  `moves = [move for move in range(1, AIM_SECTORS + 1) if terrain_unknown or move not in self._failed_moves]`
  The `terrain_unknown or` exemption came in f49c3a7 (handoff 040, "recover from blocked ranged terrain"): when all eight headings fail the aligned terrain check, terrain is treated as unknown so the policy still moves. Also look at other places where `terrain_unknown` bypasses stall memory or `_failed_moves` (e.g. around lines 3205-3210 `rank >= start or terrain_unknown`, and dash choice via `_pick_dash`), and decide with evidence whether they share the bug. Stall memory is set around lines 1715-1732.
- Replay tooling: `tests/offline_tisiphone_replay.py` (matches recorded fights to decisions; covers live070b, live070c, live071b) and, in the main checkout, `runtime/analysis/live072/extract_boss03.py` and `b03_replay.py` (the 093 checker's per-decision replay of live072 episode 36; replay reproduced 1,401 of 1,472 live decisions). Bridge logs `runtime/logs/live072.jsonl` and earlier are in the main checkout (stream them; they are 0.5 to 1.1 GB). Use `HADES_TEST_RUNTIME=/Users/om-prabhu/projects/hades-agent/runtime` for tests needing runtime geometry.
- Decision already made: the direction of the fix is to keep excluding stall-failed headings under `terrain_unknown`, falling back to the full list only if that leaves no heading. You may propose something better with evidence.

## Scope
- May edit: `agent/policy/heuristic.py`, tests under `tests/` (new or existing), `tests/offline_tisiphone_replay.py` if it needs live072 added, and this handoff's Report section.
- Must not touch: `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, other handoffs, `mod/`, `docs/blog-draft.md`, `docs/meg-fights.png`.
- Keep the change narrow. Do not change the 040 behaviour that the policy still moves when all headings fail the terrain check.

## Hard rules
- Visible information only: the policy uses `obs` (what is on screen) and its own input history; hidden values (`info`) only for reward, logging and offline evaluation.
- Do not launch the game, touch saves or install the mod.
- Repo is public: no absolute home paths, secrets or personal details in committed files. British English, no em-dashes in docs and comments.
- Commit on branch `fix/094-terrain-unknown-stall` only (your worktree). Stage specific paths. Commit trailer is fine.
- Every number in the report traces to a command you ran.

## Acceptance criteria
- A test built from the live072 situation (aligned A_Boss03 map or a minimal grid where every heading fails the terrain check, `down` in `_failed_moves`, a threat to escape) fails on main and passes after the fix: a non-failed heading is chosen.
- A test that with every heading in `_failed_moves` and terrain unknown the policy still moves (040 behaviour kept).
- Replay of live072 episode 36 at the stall windows (17.65-18.16 s, 20.24-22.15 s): show what the fixed policy picks instead of `down`, and whether that heading is clear of the visible threats. Report how many decisions change over the whole fight and across the earlier A_Boss03 fights (`tests/offline_tisiphone_replay.py`), and confirm 0 changed decisions in Megaera and Alecto fights if the replay covers them.
- `HADES_TEST_RUNTIME=/Users/om-prabhu/projects/hades-agent/runtime /opt/miniconda3/bin/conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`, `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` clean.

## Report
- The ranged walk and dash scorers now share a heading list that excludes
  `_failed_moves`. With unknown terrain and every heading tried, the list
  reopens and the existing pit and hazard checks still apply. The reflex
  `rank >= start or terrain_unknown` condition relaxes threat ranking over
  that same list. It does not reopen failed headings. Neither replay called
  `_pick_dash` in either stall window. The dashes there use the ranged
  scorer, so no separate `_pick_dash` change was needed.
- An aligned synthetic grid in `tests/test_tisiphone_whip.py` puts every
  heading inside mapped clearance during the recorded ring-charge pose.
  Against the main policy, the partial-memory case picked the known failed
  `down` and failed, while the all-failed case passed. Both pass after the
  change, and both check that the resulting walk gains distance from Tisiphone.
- The live072 audit replayed episode 36's extracted observations
  (`runtime/analysis/live072/b03_072_fight0.jsonl`) and matched input frames
  with `live_actions` from `tests/offline_tisiphone_replay.py`. Both policies
  ran inside `UnstickPolicy` on the recorded positions and elapsed frames,
  with maps from the main checkout. The baseline matched 1,401 of 1,472
  live movement/button decisions. The fix changed 60 of 1,472 replay
  decisions versus baseline, all in movement or button.

| Live072 window | Replay choices and clearance |
| --- | --- |
| 17.65-18.16 s | Changed 5 of 6 decisions. The first `down` walk stayed, with an empty failed set. At 17.75 s the dash changed to `down_right`, followed by walks `down_right`, `down_right`, `right`, `down_left`. All 5 improved the worst active threat's clearance from the recorded start. |
| 20.24-22.15 s | Changed 11 of 17 decisions. The first three `down` walks had no ranged threat, and the 20.54 s `down_right` dash stayed. The replacements were `down_left` three times, `left`, `down_right`, `right`, `up_right`, an `up_left` dash, then walks `up`, `up_left`, `up`. The `up` walks at 21.74 and 21.95 s worsened the worst clearance. The other 9 improved it. The last two `down` walks are the all-headings-tried fallback in the fixed replay. |

- For clearance, the audit used the policy's visible threat shapes and
  applied the ranged scorer's walk endpoint and guard or its dash landing
  range. None of the 16 replacements reached full clearance of all active
  threats in one decision. None entered a modelled threat it started clear
  of. The recorded positions belong to the original actions, so the replay
  cannot establish whether the alternative headings could move the hero
  past the wall or avoid a hit.
- `tests/offline_tisiphone_replay.py BASELINE_HEURISTIC.py MAIN_CHECKOUT`
  found 403 changes over 4,528 earlier Tisiphone decisions. Per fight,
  live070b changed 24/616, live070c 20/226, and live071b 159/1,126,
  88/1,115 and 112/1,445. Megaera changed 0/5,072 and Alecto 0/3,041.
  The recorded-origin side-beam model found 22 contacts versus 19 at
  baseline across the earlier Tisiphone fights, with no change in its
  recorded hit windows. The three extra modelled contacts were in the
  first two live071b fights.
- Verification with the main checkout's `runtime` as `HADES_TEST_RUNTIME`.
  `conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`
  passed (1,528 passed, 16 skipped).
  `conda run -n hades python -m pyflakes scripts agent` and
  `git diff --check` passed.
- No disagreement with the fix direction. In the second window the audit
  matched 17 decisions through 22.15 s, including the three threat-free
  walks, the early dash and the last two retries. Live movement and damage
  remain open.

### Round 2

- Unknown-terrain ranged evasion now tries the full heading list once if
  the untried headings yield no move. The retry uses the same pit, trap,
  fuse, lava and threat checks as the first pass.
- In Tisiphone's ranged cue, each failed heading expires 105 units from
  the position of the failed input. This is one combat terrain guard
  step, the same displacement used to clear the motion stall headings.
  A trial that applied expiry to every ranged cue also changed Megaera
  and Alecto decisions in replay, so expiry is limited to Tisiphone's room.
- Both new tests in `tests/test_tisiphone_whip.py` fail with the heuristic
  from `67c72cd` loaded. The pit test observes a stationary decision with
  the only untried heading vetoed. The open-floor test observes a stale
  exclusion of `down` after a 350-unit displacement. Both pass with this
  change, along with the round 1 cases.
- The live072 episode 36 audit used the same recorded positions, timings,
  actions and clearance model as round 1. The round 2 policy changed
  58 of 1,472 decisions versus main, all in movement or button. Main
  matched 1,401 live movement/button decisions.

| Live072 window | Round 2 replay choices and clearance |
| --- | --- |
| 17.65-18.16 s | Changed 5 of 6 decisions. The first `down` walk stayed. The dash turned `down_right`, followed by walks `down_right`, `down_right`, `right`, `down_left`. All 5 improved the worst active threat's clearance from the recorded start. |
| 20.24-22.15 s | Changed 11 of 17 decisions. The first three `down` walks, the early `down_right` dash and the last two `down` walks stayed. The replacements were walks `down_left` three times, `left`, `down_right`, `right`, `up_right`, an `up_left` dash, then walks `up`, `up_left`, `up`. Nine improved worst clearance. The two `up` walks worsened it. |

- Across both windows, none of the replacements cleared all active threats
  in one decision or entered a modelled threat that it started clear of.
  The replay uses the original hero positions, so live movement past the
  wall and damage remain unverified.
- `tests/offline_tisiphone_replay.py BASELINE_HEURISTIC.py MAIN_CHECKOUT`
  changed 376 of 4,528 earlier Tisiphone decisions versus main. By fight,
  live070b changed 45/616, live070c 20/226, and live071b 142/1,126,
  66/1,115 and 103/1,445. Megaera changed 0/5,072 and Alecto 0/3,041.
  Recorded-origin side-beam contacts were 23 versus 19 on main across the
  whole fights, and 8 versus 7 in the recorded hit windows.
- `conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`
  with the main checkout's `runtime` as `HADES_TEST_RUNTIME` passed with
  1,530 passed and 16 skipped. `conda run -n hades python -m pyflakes scripts agent`
  and `git diff --check` passed.
- The pre-existing close-damage `_pick_dash` path still omits
  `_failed_moves` and remains open under the round 2 scope.

### Lead round 3 (Claude)
- Round 2 reviews: Antigravity APPROVE (P3s: `_ranged_walk` left set when a reflex retry accepts `preferred`; expiry limited to A_Boss03). Grok CHANGES REQUESTED, P2: outside A_Boss03 a stuck spell under unknown terrain fills the failed set heading by heading (eight still decisions: seven or eight headings), and those never expire, so on open floor the hero idles (A_Boss01, A_Boss02, A_Combat01 probes: move 0; main moves).
- Fix: the policy keeps the terrain state of the previous decision (`_previous_terrain_unknown`), and a ranged stall failure also gets a distance expiry (105 units) in any room when its input was pressed while terrain was unknown. Failures on known floor outside A_Boss03 keep their old lifetime, so known-floor behaviour elsewhere is unchanged.
- Test `test_unknown_terrain_failures_expire_on_open_floor_in_any_room` (A_Boss03, A_Boss01, A_Combat01): on aa4d8d2 the A_Boss01 and A_Combat01 cases fail, A_Boss03 passes; all pass after the fix.
- `tests/offline_tisiphone_replay.py` against main: Tisiphone 45/616, 20/226, 142/1,126, 66/1,115, 103/1,445 (376 of 4,528, as round 2); every Megaera and Alecto fight 0 changed.
- Full suite in the worktree with the main runtime: 1,533 passed, 16 skipped (local-data skips); pyflakes and `git diff --check` clean.
- Left open (P3): the close-damage `_pick_dash` omits `_failed_moves` (pre-existing); `_ranged_walk` set before a reflex retry; a general distance expiry for all ranged stall failures (Antigravity's trial removed 75 stale-memory idles in live072 outside A_Boss03) needs its own replays.

### Lead round 4 (Claude)
- Round 3 re-checks: Antigravity APPROVE (P3: the new test uses the Tisiphone fixture in other rooms; native-enemy probes in A_Boss02 and A_Combat01 behave the same). Grok CHANGES REQUESTED, P2: after a stuck spell fills every heading, a first known-floor position 80 to 104 units from the stall idles (`(0, 0, 1)`) in A_Boss01, A_Boss02, A_Combat01 and A_Boss03, and stays idle because the hero never reaches the 105-unit expiry.
- Fix: failures pressed while terrain was unknown are tracked (`_unknown_terrain_failures`) and dropped as soon as the terrain check is back (`terrain_unknown` false), since the mapped check then vetoes walls itself. A heading that later fails on known floor is removed from that set and keeps the normal lifetime. The 105-unit expiry stays for A_Boss03 known-floor failures.
- Test `test_unknown_terrain_failures_expire_on_open_floor_in_any_room` now runs nine stuck decisions and shifts of 80, 90, 104 and 350 in A_Boss03, A_Boss01, A_Boss02 and A_Combat01: on feb1bc4 the 12 short-shift cases fail and the 4 at 350 pass; all 16 pass after the fix.
- `tests/offline_tisiphone_replay.py` against main: unchanged from rounds 2 and 3 (Tisiphone 45/616, 20/226, 142/1,126, 66/1,115, 103/1,445; recorded-origin side-beam contacts 23 vs 19 whole-fight, 8 vs 7 in hit windows); all 13 Megaera and Alecto fights 0 changed.
- Worktree suite with the main runtime: 1,546 passed, 16 skipped; pyflakes and `git diff --check` clean.

### Lead round 5 (Claude)
- Round 4 re-checks: Antigravity APPROVE (P3 cosmetic: distance expiry does not also discard from `_unknown_terrain_failures`; harmless). Grok CHANGES REQUESTED, P2: a hero stuck on the wall's west edge reads 1 unit inside (unknown) and outside (mapped) on alternate decisions; each mapped sample wiped the inside failures, so inside it re-pressed `down` (a step that stays in the wall) and never tried the remaining headings (sequence U6 K6 U5 K5 U4 K4 U7 K0 U7 K0 ...); main settles on U6 K0.
- Fix: on mapped floor an unknown-terrain failure is dropped only once the hero is `_UNKNOWN_STALL_CLEAR` (20 units, four times the 5-unit stall test) from where it failed. The 80 to 104 band from round 3 is still cleared.
- Test `test_wall_edge_jitter_keeps_unknown_terrain_failures` (A_Boss03, A_Boss01, A_Combat01): on 80360d6 the inside presses are 6, 5, 4, 7, 7, 7 ... and the test fails; after the fix each heading gets a turn before any repeats twice. The band test (16 cases) still passes.
- `tests/offline_tisiphone_replay.py` against main: unchanged (376 of 4,528; contacts 23 vs 19 whole-fight, 8 vs 7 in windows); all 13 Megaera and Alecto fights 0 changed.
- Worktree suite: 1,549 passed, 16 skipped; pyflakes and `git diff --check` clean.

### Lead round 6 (Claude)
- Round 5 re-checks: Antigravity APPROVE with a P3, Grok CHANGES REQUESTED with the same case as a P2: after every heading failed inside the wall, the neighbouring mapped cell 1 to 19 units from the stall (under `_UNKNOWN_STALL_CLEAR`) idled for good, because the all-failed reopen runs only with terrain unknown and an idle never covers the 20 units (Grok: main and round 4 walk out on a mapped-clear heading).
- Fix: on mapped floor the move list does not exclude failures recorded with terrain unknown (the mapped terrain check vetoes walls there itself). They stay stored, so the next unknown sample still skips them (round 5's jitter fix), until the hero is 20 units away.
- Test `test_full_unknown_stall_moves_on_the_next_mapped_cell` (A_Boss03, A_Boss01, A_Combat01; gaps 1, 11, 19): fails 9 of 9 on eadbbc8, passes after. Jitter and band tests still pass.
- `tests/offline_tisiphone_replay.py` against main: unchanged (376 of 4,528; contacts 23 vs 19 whole-fight, 8 vs 7 in windows); all 13 Megaera and Alecto fights 0 changed.
- Worktree suite: 1,558 passed, 16 skipped; pyflakes and `git diff --check` clean.

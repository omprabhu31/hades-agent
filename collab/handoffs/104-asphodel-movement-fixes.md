# 104: Asphodel movement fixes (close-range ping-pong, lava-exit loop, spawn-wait shuttle)
Status: DONE (merged 2026-12-14, 1cdc3a0; needs a live check)
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
Cut the back-and-forth movement the user saw in Asphodel, and the lava damage that goes with it, without making Tartarus or Fury play worse. Measured offline by replaying recorded observations.

## Context
- Read `AGENTS.md`, handoff `103-asphodel-movement.md` (Report section) and `runtime/analysis/asphodel/report.md` (git-ignored; full numbers, clip times, scripts).
- Offline replay tooling from 103: `runtime/analysis/asphodel/replay.py` (feeds recorded observations through the current policy and tags the return line of each move), `metrics.py`, `lava.py`, `attrib.py`, extracted data `frames.jsonl.gz`, `replay_B.jsonl.gz` (Asphodel), `replay_A_Combat.jsonl.gz` (Tartarus). Reuse or copy them; the bridge log `runtime/logs/live075.jsonl` is 2.4 GB, so stream it if you need it again.
- Causes found in 103 (line numbers at main cc799bd, `agent/policy/heuristic.py`):
  1. Close-range ping-pong, 322 of 404 Asphodel reversals: under 100 units and facing the target the hero steps away (4413-4415; bombers included even in reach via `threat == "bomber"`), which turns him, so the next decision walks back because he no longer faces it (4422-4424, returned at 4477/4453). Two thirds against SelfDestruct, Pitcher and Grenadier.
  2. Lava-edge loop: the lava exit (3737) runs only inside mapped lava (3705-3708); one step later the approach route (4409), walk-toward (4477) or the move sent with a cast (4476) heads back in.
  3. Spawn-wait shuttle: `_await_spawns` (4027-4049, `agent/policy/navigation.py:218`) alternating with the lava-margin escape, 22 reversals.
- Decisions already made: fix 1 first (largest effect). Suggested shape (you may do better, with evidence): in attack range and not facing, stand and swing (the cursor is aimed before a standing attack); once a retreat starts, commit to it until a distance or a decision count; retreat from a bomber only while its wind-up is drawn. For 2: a short memory of the lava contact point that vetoes moves ending near it (including the move sent with a cast). For 3: hysteresis.
- Not in scope: exporting temporary magma puddles from the mod (needs a separate visible-information decision).

## Scope
- May edit: `agent/policy/heuristic.py`, `agent/policy/navigation.py`, tests under `tests/` (new or existing), and offline scripts under `tests/` or `runtime/analysis/asphodel/` (git-ignored).
- Must not touch: the mod, `agent/env/*` reward code, `scripts/quit_game.py`, `AGENTS.md`, collab files except this handoff's Report section.
- Work on branch `fix/104-asphodel-movement` from main; commit there; do not merge or push.

## Hard rules
- Visible information only (AGENTS.md rule 5): policy changes may read only `obs`, never `info` (`info.hero.onLava` may be used to measure, not to decide).
- Do not launch or touch the game. Run heavy offline scripts with `nice -n 19`, well under 8 GB of RAM.
- Repo is public: no absolute home paths in committed files. British English, no em-dashes in prose.

## Acceptance criteria
- Offline replay on live075, before and after, reported per area (Asphodel combat, Asphodel mini-boss, Tartarus combat, each Fury room A_Boss01-03): 135-180 degree reversals per minute, idle fraction, decisions changed, and for Asphodel the replayed lava entries (moves whose end point is in mapped lava or near a recorded contact). Asphodel reversals must fall clearly (target: at least halved); Tartarus and Fury rooms must not get worse on reversals, and changed decisions there must be explained.
- Unit tests for each fix (ping-pong case, bomber wind-up gating, lava-exit memory including a cast's move, spawn-wait hysteresis).
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean.
- Note the replay is open loop; say what it cannot show.

## Report

Implementation commit `2da8032` on `fix/104-asphodel-movement`. The policy changes are scoped to Asphodel combat and mini-boss rooms.

- A close retreat can continue after movement turns Zagreus away, for at most 0.35 seconds or until the target is 180 units away. Within clear sword reach he can stand and aim the attack. The ordinary bomber backstep requires a drawn wind-up. Drawn blast and dive reflexes still take priority.
- The policy remembers the last visible lava contact for one second, using the aligned footprint or the start of the visible vignette. An ordinary walking pulse cannot approach the contact within 35 units. The guard can remove movement from a cast while keeping the cast and its aim. Active hazard escapes take priority.
- Spawn wait remembers the last applied heading for 0.6 seconds. When a dry, safe stance is available, the policy holds instead of immediately reversing by 135 degrees or more. Movement off lava margins, plates or other active hazards still takes priority.

### Live075 offline replay

Both versions received identical recorded visible observations and applied-input feedback, then ran through the heuristic, Unstick and Navigator. The baseline used `6f4d143`. The Fury observations came from a streaming pass over the original bridge log using the same input join as handoff 103. Reversals count A, B, A within 0.6 seconds, skipping stationary decisions, with B 135–180 degrees away from A. Idle means no movement and includes stationary attacks and casts. A changed decision differs in the final movement, button or aim.

The lava column counts moving decisions with a projected landing on aligned mapped lava or within 35 units of a recorded lava-contact onset in the same room, depth and log epoch. Walks use the 50-unit nominal pulse, capped at the timed bank reach when applicable. Dashes use the projected landing span. The recorded contact ledger was used only to score replay output.

| Area | Decisions | Reversals/min before → after | Idle before → after | Changed decisions | Projected lava entries before → after |
|---|---:|---:|---:|---:|---:|
| Asphodel combat | 8,961 | 16.64 → 2.44 | 29.6% → 40.2% | 1,582 (17.7%) | 165 → 150 |
| Asphodel mini-boss | 130 | 7.70 → 0.00 | 42.3% → 46.2% | 7 (5.4%) | 0 → 0 |
| Tartarus combat | 68,875 | 8.02 → 8.02 | 32.0% → 32.0% | 0 | |
| Fury `A_Boss01` | 7,713 | 14.25 → 14.25 | 33.1% → 33.1% | 0 | |
| Fury `A_Boss02` | 6,146 | 8.22 → 8.22 | 27.7% → 27.7% | 0 | |
| Fury `A_Boss03` | 10,104 | 13.76 → 13.76 | 26.1% → 26.1% | 0 | |

Asphodel combat reversals fell 85% (402 to 59). The lava reduction came from fewer endpoints near recorded contacts (134 to 119). Mapped lava endpoints were 43 in each replay. Stationary attack decisions rose from 461 to 906, contributing to the rise in idle fraction. The single 15.6-second mini-boss sample had two reversals before the patch. All 92,838 Tartarus combat and Fury decisions were identical between versions, consistent with the Asphodel room scope.

Baseline movement matched the recording in 96.7% of Asphodel combat decisions and 97.8% of Tartarus combat decisions. The Fury matches were 97.3%, 85.1% and 94.7% in room order. The paired Fury comparison still tests identical replay inputs, with the weakest live fidelity in `A_Boss02`.

### Verification and open issues

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` finished with 1,563 passed and 86 skipped in the fresh worktree. With `HADES_TEST_RUNTIME` pointing at the main checkout fixtures, the same command finished with 1,633 passed and 16 skipped. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
- Offline extraction, replay and comparison commands ran with `nice -n 19` and the `hades` interpreter. In `runtime/analysis/asphodel/104/`, run `extract_furies.py <main-checkout>`, `replay.py <baseline-source> baseline B_ A_Combat A_Boss`, `replay.py <patched-checkout> patched B_ A_Combat A_Boss` and `compare.py` with Python. Baseline source was extracted with `git archive 6f4d143 agent`. The compressed inputs and outputs and the comparison log are in the same ignored directory.
- Replay is open loop. Positions, enemy states, and input feedback follow the recording regardless of policy output. It measures proposed heading and lava-endpoint changes. Live lava damage, clear times, survival and the effect of additional stationary attacks still require live validation.

### Round 2

- The Asphodel stand-and-swing branch now takes a stationary swing only when the attack can be pressed. During recovery an in-range bomber can be strafed even when Zagreus is facing away. This also covers the elite Grenadier cluster mortar whose idle-pose wind-up leaves the ordinary retreat without a cue.
- A known lava footprint now gets a 105-unit contact buffer for one second. The vignette-only buffer remains 35 units. The contact veto is available when the lava guard ranks substitute headings and when spawn wait rechecks them before input. The existing exemptions for active hazard exits still apply.
- Spawn wait can reverse immediately when inside a spawn circle's standoff. The room gate stays on Asphodel combat and mini-boss rooms. Live075's replay extract contained no `B_Wrapping01` combat decisions.

| Area | Decisions | Reversals/min main → round 2 | Idle main → round 2 | Changed decisions | Projected lava entries main → round 2 |
|---|---:|---:|---:|---:|---:|
| Asphodel combat | 8,961 | 16.64 → 3.02 | 29.6% → 35.9% | 1,410 (15.7%) | 165 → 155 |
| Asphodel mini-boss | 130 | 7.70 → 0.00 | 42.3% → 42.3% | 2 (1.5%) | 0 → 0 |
| Tartarus combat | 68,875 | 8.02 → 8.02 | 32.0% → 32.0% | 0 | |
| Fury `A_Boss01` | 7,713 | 14.25 → 14.25 | 33.1% → 33.1% | 0 | |
| Fury `A_Boss02` | 6,146 | 8.22 → 8.22 | 27.7% → 27.7% | 0 | |
| Fury `A_Boss03` | 10,104 | 13.76 → 13.76 | 26.1% → 26.1% | 0 | |

| Asphodel combat measure | Main | Round 1 | Round 2 |
|---|---:|---:|---:|
| Idle with bomber in sword reach, facing away (498 decisions) | 24 | 246 | 12 |
| Projected endpoints within 35 units of a recorded lava contact | 134 | 119 | 124 |
| Projected landings on mapped lava | 43 | 43 | 43 |
| Projected mapped-lava landings from a dry start | 0 | 0 | 0 |

Bomber idle counts require zero movement and no button. The mini-boss sample had zero in-range, facing-away bomber decisions and zero projected lava entries in all three versions. Asphodel combat reversals fell from 402 on main to 73 (82% lower). Round two restored movement during cooldown and had 14 more reversals and five more near-contact endpoints than round one.

The 43 mapped-lava projections all start on mapped lava in each replay. Thirty-three are moves already identified by the policy as lava exits. A regression test exercises the wider buffer on a side approach that misses the old buffer and checks that the lava guard chooses a dry sector while preserving a cast. The recorded poses give no dry-to-mapped entries to score, so live effects on re-entry and lava damage remain open.

Ran the same live075 replay with `nice -n 19`, the `hades` interpreter and the stored `6f4d143` baseline. From the ignored `runtime/analysis/asphodel/104/` directory, run `replay.py <round-2-checkout> r2/patched B_ A_Combat A_Boss`, `r2/compare.py` and `r2/extra_metrics.py`. The full open-loop replay evaluated 101,929 decisions. It follows recorded poses and input feedback, so live movement, damage, enemy reactions and survival remain unverified.

The two focused files passed with 275 tests. Running the new cases against `772e628` produced four expected failures for bomber recovery, side approaches with and without cast ammo, and spawn-circle exits. The stationary swing with cooldown zero passed on both versions. `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` completed with 1,566 passed and 86 skipped. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

With `HADES_TEST_RUNTIME` pointing to the saved fixtures in the main checkout, the full suite completed with 1,636 passed and 16 skipped.

### Round 3

- The same target can trigger a fresh close retreat after the 0.35-second commitment expires, provided the ordinary spacing conditions still apply. While the commitment is active, backing away can turn Zagreus without interrupting the retreat. A bomber still needs a drawn wind-up.
- While the recent-lava buffer is active, stall recovery applies it when ranking substitute walks, alongside the existing ranged checks. It can try another sector when its preferred heading leads towards the previous contact. A regression test reproduces a dry heading that passed the mapped terrain check, approached the recent contact and was previously zeroed.

| Retreat rule, with Round 2 lava recovery | Asphodel combat reversals/min | Suppressed retreats | Standing idle within 100 units facing target | Tartarus changed vs main | Fury changed vs main |
|---|---:|---:|---:|---:|---:|
| Round 2 latch | 3.02 (73) | 187 | 427 | 0 | 0 |
| Restart on expiry with a fresh cue | 3.10 (75) | 0 | 365 | 0 | 0 |
| Wait another 0.40 seconds before accepting a fresh cue | 3.23 (78) | 104 | 405 | 0 | 0 |

The counters use all 8,961 Asphodel combat decisions. A suppression requires the late spacing branch to see a fresh retreat opportunity, including a target under 100 units, facing it and a drawn wind-up for bombers, and then reject it because of the expired timer or cooldown. This replay counted 187 latch suppressions and reproduced the cited frames 6707, 7342 and 7518. The review reported 205. Counting only the review's stated range, facing and wind-up conditions at the spacing branch gave the same 187. Close idle requires zero movement and no button after navigation. There were 270 attack decisions within that facing and distance band for each variant.

The immediate restart cleared every measured suppression and reduced close idle by 62 decisions. It added two reversals relative to the latch and produced three fewer than the cooldown. The timed commitment still prevents switching back towards the target on the next decision merely because the first retreat turned Zagreus.

| Area | Decisions | Reversals/min main → Round 3 | Idle main → Round 3 | Changed decisions | Projected lava entries main → Round 3 |
|---|---:|---:|---:|---:|---:|
| Asphodel combat | 8,961 | 16.64 → 3.10 | 29.6% → 34.2% | 1,262 (14.1%) | 165 → 160 |
| Asphodel mini-boss | 130 | 7.70 → 0.00 | 42.3% → 42.3% | 2 (1.5%) | 0 → 0 |
| Tartarus combat | 68,875 | 8.02 → 8.02 | 32.0% → 32.0% | 0 | |
| Fury `A_Boss01` | 7,713 | 14.25 → 14.25 | 33.1% → 33.1% | 0 | |
| Fury `A_Boss02` | 6,146 | 8.22 → 8.22 | 27.7% → 27.7% | 0 | |
| Fury `A_Boss03` | 10,104 | 13.76 → 13.76 | 26.1% → 26.1% | 0 | |

Projected lava entries were five higher than Round 2 and five lower than main. All 43 mapped-lava projections still started on mapped lava. Applying the recovery veto to the immediate-restart variant changed zero final replay actions. Its effect is covered by the synthetic regression. The open-loop replay keeps recorded poses, enemies and input feedback fixed. Live route safety, damage and survival remain unverified, and the sample still has no `B_Wrapping01` combat decisions.

From the ignored `runtime/analysis/asphodel/104/` directory, run the replay commands with `nice -n 19` and the `hades` interpreter. `r3/prepare_variants.py <round-2-source>` takes the source at `9eedd45`. Run `r3/replay.py r3/<variant> r3/<variant> B_ A_Combat A_Boss` for `latch`, `immediate` and `cooldown`, followed by `r3/variant_metrics.py latch immediate cooldown`. Run `replay.py <round-3-checkout> r3/final B_ A_Combat A_Boss`, `r3/compare.py` and `r3/recovery_metrics.py` for the final policy. Each full replay evaluated 101,929 decisions.

`/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1,568 passed and 86 skipped. With `HADES_TEST_RUNTIME` pointing to the saved fixtures, it passed with 1,638 passed and 16 skipped. Both regression cases failed as expected against the Round 2 policy. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

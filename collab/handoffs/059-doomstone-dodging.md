# 059: Stop the heuristic dodging through the whole Doomstone fight
Status: DONE (offline implementation, live validation pending)
Owner: Codex

## Goal
In Tartarus' Doomstone mini-boss room (A_MiniBoss04, `HeavyRangedSplitterMiniboss`, the crystal that fires eight staggered rays and splits), the heuristic must spend most of the fight attacking the mini-boss, not dodging. Get its fight length back near the 25-90 s range of late November without raising the damage taken by much.

## Evidence (from `runs/*/episodes.jsonl`; `navigation.paused_steps` counts steps where `reflex_movement` was set, so navigation was paused for a dodge or hazard escape)
- Heuristic, 2026-11-27 to 11-29: about 22 Doomstone fights, mostly cleared in 24-92 s, reflex on 0-19% of steps (one outlier at 95%, 138 s).
- Heuristic, 2026-12-04 to 12-05 (live052*, live053, live058, live058b): reflex on 92-96% of steps in every fight that has the counter. Clears took 84-316 s, three fights hit the old 3-minute step limit (`step_limit`) and two ended in death. Example: live058b episode 41, 214.6 s, 78 kills, 2,039 of 2,145 steps reflex. Episode 52: 122.6 s, 1,132 of 1,223 steps reflex.
- Learned policies (BC/PPO, no counter) in the same period mostly cleared the room in 20-90 s.
- The contact sheet of live058b `clips/room_0049.mp4` shows Zagreus on the edges of the arena while the stone fires rays, with many small split stones about.
- The Doomstone avoidance came in 15a5426 (2026-11-29, `_SPLITTER_WINDOW`, `_splitter_cues`). Something between 2026-11-29 evening and 2026-12-04 made reflex near-constant; candidates include f49c3a7 (reflex escapes preserved), the ranged-walk path that sets `self.reflex_movement = self._ranged_walk = bool(move)`, the 041 beam timing commits (10b1b6d, 8cc0240: seconds per frame from pose ages) and 046 (Bomber lobs). Establish the actual cause; do not assume it.
- Run data is in the main checkout's git-ignored `runs/` and `runtime/logs/heuristic-live058b.txt`; the bridge observation log for the session is `runtime/logs/session058.jsonl` (large; each line is a prefix then JSON with `d.obs`). The lead gives the absolute path to the main checkout in your task message.

## Context
- `agent/policy/heuristic.py`: Doomstone code near `_DOOMSTONE`, `_SPLITTER_*`, the ranged-threat builder (~line 1695-1817), `stone_damage` (~2103), `_choose_combat` (~2580: the boss is targeted unless an add is within `_ADD_CLEAR_RANGE`; mini-bosses carry `boss` via `UseBossHealthBar`).
- `scripts/run_agent.py` `policy_episode` sets `env.navigation_paused` from `reflex_movement`.

## Hard rules (repeat)
- Policy input is visible information only (positions, drawn rays and telegraphs, health bars as shown). No hidden values such as AI timers that are not drawn.
- Do not touch `mod/`, saves or the game. Do not launch Hades or send input to it.
- No absolute home paths in committed files.
- Keep earlier reviewed behaviour (Meg, Alecto, Bomber, lava, pit and fuse guards); existing tests must pass.

## Scope
May edit: `agent/policy/heuristic.py`, tests under `tests/`. Must not touch: `mod/`, `agent/env/` (unless you show the cause is there; explain and keep it minimal), `agent/learn/`, saves, the game, `runtime/` and `runs/` (read only).

## Task
1. Find from the logs and code why the heuristic flags reflex movement on about 95% of Doomstone steps since 2026-12-04 (for example a ray zone that never expires, a frame clock that makes cues look fresh, split stones treated as splitter origins, or the ranged walk never ending). Show it with logged observations replayed through the policy where possible.
2. Fix it so the hero dodges a ray volley when one is due and otherwise closes in and attacks the Doomstone (or a split stone that is actually in its way).
3. Tests: a replay or synthetic test that reproduces the near-constant reflex and shows it drops with the fix, plus a test that a fresh volley still causes a step-off.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes; `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` is clean.
- Report the reflex share on the replayed fight before and after.
- Commit on branch `fix/059-doomstone-dodging` only. Fill in the Report below.

## Report

The regression starts with task 040. The last pre-merge visit in live032l took 45 s with 19% navigation pauses. The first post-merge visit in live032m took 138 s with 95% pauses. On the same live058b episode 41 frames, the pre-040 source at `5c05e3b8` flags 337/2,145 decisions (15.7%) and the merged source at `5ec5f81a` flags 2,039/2,145 (95.1%). That reproduces the problem before the December frame-clock and Bomber changes.

The bridge's generic `firedAgo` resets for fragment spawns as well as rays. At frame 52505, for example, the source has the same origin and facing as the real launch at 52492, but its fire age resets with no corresponding ray in the shot ledger. The old 0.3 s re-anchor rule added another 4.25 s spoke pattern for these resets. Baseline episode 41 had an active pattern on 1,949 decisions and multiple patterns on 1,350, with up to nine at once. The ranged guard also counted safe holds and guarded approaches as reflex. The episode's visible observation reports the main stone as `boss: false`, letting ordinary priority favour distant split stones.

Keep a bounded pattern for the observed origin and axis. Reject cues from a moving source and expire early patterns when the source visibly moves away and turns. Keep the existing full expiry for a volley that has reached its late phase. A distinct settled release still triggers a dodge. Prefer Doomstone when it can be hit or when all adds are out of reach. If the preferred approach crosses a spoke, try a checked step towards the main stone or a checked dash into sword range. A safe stationary hold with only Doomstone rays does not set the movement veto. Shot records were used solely to check attribution and calculate offline projection metrics.

Replay uses the 2,145 `event: action` records for live058b episode 41 (bridge frames 51925–56214). Join them by frame to `session058.jsonl`, feed only `d.obs` and the frame deltas to a fresh `UnstickPolicy(HeuristicPolicy())`, and load the original room geometry from the main checkout. Baseline at `6795654` matches the logged pause count. Fixed-position replay:

| Measure | Baseline | Fixed |
| --- | ---: | ---: |
| Reflex/navigation pause | 2,039/2,145 (95.1%) | 632/2,145 (29.5%) |
| Multiple inferred ray patterns | 1,350 | 184 |
| Stationary decisions without Attack | 1,563 | 1,290 |
| Attack presses | 132 | 162 |

Keeping the old stationary reflex flag with the rest of the fix gives 1,738/2,145 (81.0%) pauses and the same stationary and Attack counts. The flag therefore explains much of the headline pause reduction. As a separate movement check, the room-clamped projection in `tests/offline_ranged_replay.py` over 32 logged ray windows from the visit gives 126 → 80 ray-exposed decisions and 83 → 84 Attack presses across 1,298 projected decisions per policy.

Verification: `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` gave 1,051 passed and 19 skipped. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` were clean. Both added regressions fail on the baseline source.

Open: fixed-position replay preserves the old path, and movement projection does not simulate kills or HP loss. A live run is needed for clear time, damage and whether the stone ever repeats exactly the same firing pose without a quiet gap in the generic cue. The existing bridge cannot reliably distinguish such a release from continued fragment spawns.

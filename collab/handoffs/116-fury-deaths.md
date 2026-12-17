# 116: Win more Fury fights, Alecto first
Status: DONE (merged; live check pending)
Owner: Codex
## Goal
Cut the health lost to the Furies, above all Alecto, with fixes backed by the recorded fights.
## Context
- live078 and live078b (17 December 2026, bridge logs `runtime/logs/live078*.jsonl`, runs `runs/20261217T092408Z*` and `runs/20261217T101726Z*`): Furies 4 of 9, Alecto 0 of 3, Megaera 1 of 2, Tisiphone 3 of 4; five of eight deaths. live076 the day before: 5 of 5 with nearly the same code, so part of this may be noise. Say so if the evidence points there.
- Alecto work so far: handoffs 064, 069, 076, 097, 100, 105 and `_alecto_*` in `agent/policy/heuristic.py`. Known gaps: enraged saws are not handled, and the rage pose is not always exported. Analyses: `runtime/analysis/alecto`.
- Mirror, gift and Contractor changes (113 to 115) are separate.
## Work
1. Table every Fury fight of live076, live077, live078 and live078b: health on entry, revives used, duration, health lost by attack, the boss's health left. Was the fight lost on dodging, on damage output, or on entering weak?
2. For Alecto: for each hit, what was drawn before it, what the hero did, and whether `obs` carried enough to dodge in time.
3. Implement at most three fixes, best expected health saved first. Replay them over all recorded Fury fights (Tisiphone and Megaera included) to show what changes and that other rooms do not.
## Scope
`agent/policy/heuristic.py`, related `agent/policy/` and `agent/env/` files, tests, this handoff. Task 117 works on Asphodel bombs in the same file: keep changes to Fury code paths. No mod changes; if a visible cue is missing from obs, describe it.
## Acceptance criteria
Report the table, the fixes with replay evidence, and what only a live run can show. New tests fail on the old code.

## Hard rules
- A live game batch is running on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and no full pytest suite: run only the test files your change touches, plus pyflakes. The lead runs the full suite between batches. Stream the large logs (`runtime/logs/*.jsonl`, up to 2.4 GB) line by line.
- Never launch, focus, stop or send input to the game, never touch saves, never install or uninstall the mod, never write to `runtime/STOP`.
- Visible information only (AGENTS.md rule 5): the policy and macros read obs, never `info`. The mod is read-only and exports only what is drawn on screen; anything else is for measurement only. No change to gameplay, RNG or difficulty.
- Work in your own worktree and branch. Git-ignored data (`runs/`, `runtime/`, `backups/`) is only in the main checkout (first entry of `git worktree list`); read it there, and write analysis output only under its `runtime/analysis/NNN/`. Planner maps are in the main checkout's `runtime/` too: symlink what a replay needs, and never commit the symlink.
- Public repo: never commit clips, logs, frames, saves or game files; quote game scripts only as short cited excerpts. No absolute home paths or personal details in committed files.
- Do not touch `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents. Commit on your branch only; do not push or merge.
- British English, no em-dashes. Every number traces to a command you ran; label inference; report negative results. Commit trailer: your own tool's attribution is fine.

## Report
Fill in a Report section in this handoff (changes, verification with commands and results, open issues) and return its summary plus branch and head commit as your final message.

Implemented offline on `fix/116-furies`, based on `35f939e`. The five Alecto fights contained 145 HP-loss events, including 69 saw events. Saws cost 469 HP, 441 from the enraged variant. Both variants use the same visible charge pose (see the inheritance in `WeaponData.lua`). The saw sprite has no trackable position in the current policy observation.

### All recorded Fury fights

Entry is the first combat frame with the boss present. Duration is wall time from that frame to the first cleared or dead bridge frame. Revives are the change in cumulative revives. HP lost sums ledger `hpLost`, retaining repeated same-tick events when the ledger contains multiple copies. Boss HP on death is the last reported bar fraction before the endpoint. Loss assessments are inferences from entry HP, damage mix and boss progress.

| Batch | Fury visit | Entry HP | Revives | Seconds | Boss HP left | HP lost | HP lost by attack | Assessment |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| live076 | Meg 1 | 133/175 | 1 | 181.0 | 0% | 214 | Meg beam 144, ranged add 30, Meg lightning 27, Meg lunge 13 | Cleared. |
| live076 | Meg 2 | 39/175 | 1 | 103.8 | 0% | 103 | Meg beam 54, ranged add 25, melee add 14, Meg whirl 10 | Cleared. |
| live076 | Alecto 1 | 150/150 | 0 | 86.3 | 0% | 140 | rage saw 112, thug 24, rage lunge beam 4 | Cleared. |
| live076 | Tisiphone 1 | 105/150 | 0 | 185.4 | 0% | 95 | whip 1 30, beam ring 24, cardinal lightning 18, whip 2 10, lasso 9, lunge beam 4 | Cleared. |
| live076 | Tisiphone 2 | 51/150 | 1 | 149.6 | 0% | 85 | whip 1 20, whip 2 20, lunge beam 12, whip 3 11, beam ring 10, cardinal lightning 9, lasso 3 | Cleared. |
| live077 | Alecto 1 | 94/175 | 0 | 87.8 | 50% | 94 | thug 48, chase lightning 26, rage burst 12, rage whip 4, rage lunge beam 4 | Weaker entry contributed. Half her bar remained after 87.8 s, with thugs and chase lightning inflicting most of the loss. |
| live077 | Tisiphone 1 | 131/175 | 0 | 114.6 | 0% | 95 | beam ring 32, whip 1 20, whip 2 20, lunge beam 12, whip 3 11 | Cleared. |
| live078 | Meg 1 | 110/200 | 0 | 196.3 | 0% | 77 | Meg beam 31, ranged add 20, Meg whirl 10, Meg lunge 9, melee add 7 | Cleared. |
| live078 | Alecto 1 | 112/175 | 2 | 93.7 | 25% | 288 | rage saw 210, rage burst 32, Alecto lunge 26, rage lunge beam 16, rage whip 4 | Saw evasion dominated. Two revives and 112 entry HP were spent with a quarter of the bar remaining. |
| live078 | Tisiphone 1 | 81/150 | 1 | 184.5 | 0% | 103 | whip 1 31, lasso lunge 26, beam ring 21, lunge beam 9, cardinal lightning 9, whip 2 7 | Cleared. |
| live078b | Meg 1 | 72/150 | 0 | 96.9 | 22% | 72 | Meg lunge 52, ranged add 15, Meg lightning 5 | Lunge evasion and weaker entry both mattered. The lunge accounted for most damage. |
| live078b | Alecto 1 | 29/150 | 2 | 98.2 | 31% | 179 | rage saw 78, rage burst 37, normal saw 28, rage lunge beam 16, thug 8, rage whip 7, spikes 5 | Weakest Alecto entry, but two revives extended the fight. Saw evasion remained the largest loss. |
| live078b | Alecto 2 | 148/175 | 0 | 157.1 | 16% | 148 | rage saw 41, thug 40, rage burst 31, rage whip 24, rage lunge beam 7, whip arc 5 | High entry HP and no revives. Damage accumulated from several sources, with most of her health removed. |
| live078b | Tisiphone 1 | 81/150 | 1 | 178.0 | 0% | 115 | whip 1 30, beam ring 26, whip 2 20, line lightning 18, lasso lunge 13, lunge beam 8 | Cleared. |
| live078b | Tisiphone 2 | 75/175 | 1 | 165.4 | 0% | 101 | lasso lunge 39, whip 1 21, whip 3 11, whip 2 10, cardinal lightning 9, lunge beam 4, beam ring 4, lasso 3 | Cleared. |
| live078b | Tisiphone 3 | 69/150 | 1 | 195.1 | 23% | 144 | whip 1 38, beam ring 24, whip 3 22, whip 2 20, cardinal lightning 18, line lightning 14, lunge beam 8 | Lower entry HP and sustained whip damage over a long fight. Damage output could also have reduced exposure. |

Live076 cleared all five, including a full-HP Alecto entry that took 140 damage. Live078/078b cleared four of nine. Small samples and different entry conditions can explain some of the change in win rate. The 112 and 148 HP Alecto entries still ended in deaths, and rage saw damage was substantial even in the live076 clear. The longer Tisiphone death and the live077 Alecto death suggest that damage output could also matter. The records cannot isolate output from time spent evading, attacking adds or waiting for an opening.

### Alecto hit audit

`runtime/analysis/116/live*-A_Boss02-*.hits.tsv` in the main checkout has one row per hit. Each row gives the bridge frame, time in fight, HP lost, latest matching exported cue, export and decision lead, last applied movement/button, actions and displacement over the previous 20 frames, other nearby exported cues, and a reaction classification. The audit uses bridge exports as evidence of a drawn cue. Video was not inspected, so an absent export leaves screen visibility uncertain. A matching cue sampled at least three frames before contact indicates a possible reaction. It cannot establish which projectile hit or that a safe route existed.

- **Saws.** Of 469 HP lost, 437 followed a charge pose sampled at least three frames before the hit, 7 followed one sampled within two frames, and 25 had a bridge pose that fell between decisions. Overlapping saws can share or outlast the most recent pose. The last input before the 69 hits was a walk 53 times, idle 13, cast 2 and melee 1. In live078, frame 11209 followed the pose by 16 frames, with five idle and five walk decisions in the preceding 20 frames and only 62 units of net motion. The charge can support proactive movement even without the projectile position.
- **Rage burst.** Of 112 HP lost, 44 had no matching exported pose in the lookback, 8 had an export between decisions, 19 had a sampled cue within two frames, and 41 had an earlier sampled cue. The eight damage rows at live078 frame 10277 account for 32 HP with no matching exported rage pose. The last action was a rightward walk. Pose and bolt observation coverage limit attribution to a specific steering choice.
- **Lunge and whip.** Lunge and its rage beams cost 73 HP combined, with 52 following an earlier sampled lunge pose and 21 following a cue missed by decisions. At live078 frame 10613 the lunge pose appeared on one bridge frame, 11 frames before the hit, and the last input was idle. The whip arc and rage whip cost 44 HP, with earlier sampled beam-charge poses.
- **Other losses.** Chase lightning in live077 cost 26 HP. Nearby visibility-gated warnings appeared in the bridge stream between decisions. Thugs cost 120 HP and spikes 5. The hit audit includes nearby exported enemy poses and trap context separately from the ledger weapon.

### Fixes and replay

1. Keep the saw orbit active for six game seconds from the drawn charge, up from four. The records include late enraged saw hits. The timer uses the pose and age shared by both variants.
2. If the orbit cannot supply a heading and the intended action would plant the hero or swing within attack range, try a nearly radial outward walk. It must pass the existing walls, pits, traps, fuses, lava, ranged and stall checks. The step retains the current orbit side and records the blocked decision so normal side-switch timing still applies.

Replayed the recorded input decision frames with the main checkout's room grids and the visibility gate for lightning. The damage ledger labels pre-hit windows. Both policies start every decision at the recorded hero position. The first comparison disabled stall inference because actions that differ from the recording cannot be credited with moving that hero.

| Fury | Replayed decisions | Changed, six-second window only | Changed, both fixes |
| --- | ---: | ---: | ---: |
| Megaera | 5,344 | 0 | 0 |
| Alecto | 4,698 | 95 | 106 |
| Tisiphone | 10,994 | 0 | 0 |

| Alecto measure | Baseline | Window only | Both fixes |
| --- | ---: | ---: | ---: |
| Moving decisions within 20 bridge frames before a saw hit, 274 unique decisions | 218 | 223 | 227 |
| Melee decisions in those windows | 2 | 0 | 0 |
| Moving decisions immediately before saw hits | 50 | 51 | 51 |
| Active saw window in the 274 decisions | 196 | 242 | 242 |
| Melee decisions, whole fights | 238 | 228 | 228 |
| Cast decisions, whole fights | 127 | 125 | 125 |
| Dash decisions, whole fights | 212 | 212 | 212 |
| Heading changes between consecutive moving decisions | 1,194 | 1,228 | 1,241 |
| 180° there-and-back turns | 26 | 27 | 27 |
| Orbit-side flips | 17 | 17 | 17 |

The radial fallback adds four moving decisions in saw-hit windows beyond the timer change. Both fixes cost ten melee and two cast decisions across all five fights. The extra heading changes and one extra 180° reversal should be checked in live footage. In the non-Fury control, all 3,584 sampled decisions matched the baseline, using up to 32 combat observations per room name per batch.

With inferred stalls enabled, 106 of 4,698 Alecto decisions changed, and moving decisions in the saw-hit windows rose from 206 to 217. Megaera and Tisiphone still matched the baseline. See `stalls.txt`.

### Verification and open issues

- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_alecto.py` passed all 61 tests. Loaded the saved baseline as `agent.policy.HeuristicPolicy` before collecting the two new tests. Both failed on their movement assertions. An initial fallback variant that allowed diagonal steps broke two existing side-persistence tests. Restricting the fallback to a nearly radial walk fixed both. Updated the existing expiry tests to exercise the new boundary.
- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests/test_alecto.py` and `git diff --check` passed. The handoff limits pytest to touched test files.
- The main checkout's `runtime/analysis/116/` holds the streamed fight extracts, hit TSVs and the analysis scripts `report.py`, `table.py`, `replay.py` and `other.py`. Ran them under `nice -n 19` using the Hades conda interpreter and `PYTHONPATH` set to this worktree and its `tests/` directory. The report and replay scripts receive the main checkout path. The replay optionally accepts a saved candidate heuristic as its second argument. See `fights.txt`, `window.txt`, `replay.txt` and `other.txt`.
- A live run must establish how many hits are avoided and whether the mobility gain offsets lower melee uptime. Missing rage frames, missed chase-lightning warnings and individual saw positions remain open. Open-loop replay cannot model changed trajectories, collisions, invulnerability, hits or kills.

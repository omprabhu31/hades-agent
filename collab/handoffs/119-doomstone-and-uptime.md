# 119: Doomstone fragments, and hits taken while standing idle
Status: IMPLEMENTED (offline, review and live validation pending)
Owner: Codex
## Goal
Cut the two largest remaining Tartarus losses found by 118: the Doomstone mini-boss, and health lost while the hero stands still doing nothing.
## Context
- 118's report (branch fix/118-attrition, `collab/handoffs/118-tartarus-attrition.md`; data and scripts in `runtime/analysis/118/`): Doomstone fragments cost 731 health over 13 visits in `A_MiniBoss04` (769 in the room, five revives). 1,264 of 5,795 health was lost with an idle input. Only 5,813 of 32,951 decisions with a visible enemy within 240 units in line of sight pressed attack, special or cast. Longer fights lose more health (r = 0.61 within room names; not shown to be causal).
- Doomstone work so far: handoffs 040, 059. The policy is `agent/policy/heuristic.py`.
- 118 also found that buying the Heart first at 47/150 health left too little for an affordable meal in one pre-boss visit (`agent/macro/rules.py`).
## Work
1. Classify the idle decisions and the in-reach decisions without an attack: attack recovery or cooldown (the hero cannot act), a deliberate hold by a named rule, no safe heading, waiting for a cue, or unexplained. Count decisions and health for each, per rule. Cooldown is not waste; say how much really is.
2. Where a rule holds the hero still or keeps it from attacking without a matching visible threat, fix it. This is the main prize: shorter fights at no more risk.
3. Doomstone: what is drawn before the fragments hit, what the hero does, and the one change with the best evidence.
4. Pre-boss shop: at low health, buy an identified affordable meal before the Heart when both cannot be afforded.
## Scope
`agent/policy/`, `agent/env/`, `agent/macro/rules.py`, tests, this handoff. Not the Alecto saw, elite Witch or Grenadier and Pitcher code. No mod changes. Branch fix/119-uptime from fix/118-attrition.
## Acceptance criteria
The classification table; each change as its own commit with replay evidence across Tartarus, the Furies and Asphodel and a test that fails on the old code; what only a live run can show.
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


### Idle and in-reach decisions

I streamed live076, live077, live078, live078b and a bounded live080 snapshot. I joined actions by frame and wall time, replayed the parent, and attributed HP from each distinct damage ledger entry to the most recent joined input within 0.5 s in that visit. A replay rule was assigned when its final movement and button matched the recorded input. The reach proxy is a visible, non-invulnerable enemy within 240 world units with line of sight. The two cohorts overlap. This re-join on its own snapshot includes 74,326 pre-Fury Tartarus decisions and attributes 1,294 HP to idle input. Use these totals for this classification. Handoff 118 used its earlier join and reported 73,807 decisions and 1,264 idle HP. Each cell gives decisions / HP lost. The rule-level breakdown lives in `runtime/analysis/119/classification-by-rule.tsv`.


**Idle**

| Reason | Other Tartarus | Doomstone | Furies | Asphodel |
| --- | ---: | ---: | ---: | ---: |
| Policy attack cooldown | 8,520 / 441 | 2,090 / 145 | 1,758 / 34 | 1,111 / 88 |
| Waiting for a cue or search | 3,691 / 5 | 182 / 0 | 0 / 0 | 501 / 63 |
| Ranged hold in clear gap | 1,689 / 420 | 3,921 / 150 | 2,253 / 131 | 217 / 68 |
| No accepted or safer heading | 520 / 47 | 280 / 22 | 959 / 180 | 3,086 / 15 |
| Threat avoidance and detours | 66 / 22 | 0 / 0 | 310 / 76 | 54 / 7 |
| Approach or bank route | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Unexplained ordinary combat or final veto | 371 / 21 | 0 / 0 | 57 / 11 | 306 / 4 |
| Replay mismatch | 68 / 20 | 27 / 1 | 261 / 25 | 173 / 67 |
| Total | 14,925 / 976 | 6,500 / 318 | 5,598 / 457 | 5,448 / 312 |

**In reach without offense**

| Reason | Other Tartarus | Doomstone | Furies | Asphodel |
| --- | ---: | ---: | ---: | ---: |
| Policy attack cooldown | 10,977 / 567 | 2,459 / 199 | 2,523 / 39 | 2,212 / 118 |
| Waiting for a cue or search | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Ranged hold in clear gap | 628 / 104 | 2,513 / 121 | 193 / 14 | 65 / 24 |
| No accepted or safer heading | 34 / 6 | 219 / 6 | 68 / 9 | 7 / 5 |
| Threat avoidance and detours | 6,019 / 1,086 | 944 / 92 | 2,322 / 456 | 556 / 56 |
| Approach or bank route | 744 / 47 | 13 / 0 | 19 / 0 | 30 / 0 |
| Unexplained ordinary combat or final veto | 2,162 / 542 | 282 / 36 | 462 / 108 | 125 / 15 |
| Replay mismatch | 237 / 43 | 79 / 6 | 434 / 81 | 191 / 94 |
| Total | 20,801 / 2,395 | 6,509 / 460 | 6,021 / 707 | 3,186 / 312 |

In pre-Fury Tartarus, policy attack cooldown accounts for 10,610 idle decisions and 586 HP. That interval is the configured press spacing. The available records do not establish the engine's exact recovery lock. A further 5,610 idle decisions were ranged holds in an inferred gap, at 570 HP. These are decisions to stay put under a guard, with some opportunities to swing from the same pose. The ordinary-combat category includes final input vetoes that were not resolved to a single rule, and replay mismatches remain unexplained. The replay measures identifiable attack opportunities. It cannot say what fraction of all remaining idle time was avoidable.

### Changes and replay

- **Shop** (`a31b31a`). Give a priced, identified meal the first approach slot. The buyer still checks the drawn prompt, health deficit and live balance. The closed-loop regression uses the live078b budget and health (47/150 HP, 153 Obols) with both products identified. On the parent, the nearer 125-Obol Heart wins. The revised rule buys the 50-Obol meal and leaves the hero at 107/150 HP with 103 Obols. The ordering hook is shared by shop rooms and also gives an identified meal first approach when both purchases fit. An unlabelled meal remains subject to normal approach ordering.
- **Ordinary combat** (`c02bf19`). When a sword target is in reach and line of sight, let the cursor turn the hero on the attack press. The new branch requires a visible line of sight and no target wind-up, ranged guard or lava escape. The existing cooldown, fuse and terrain checks still apply.
- **Doomstone** (`205e1d4`). Use stationary aim when the spoke guard would reject the turn and hold in a gap. The main stone must be in sword range, with visible line of sight and a clear attack line. The hold keeps the movement veto, including a cached Unstick escape. Killing the main stone clears its descendants (`EnemyData.lua`, Doomstone's `WipeEnemyTypesOnKill`).

Fixed-position replay used recorded observations, frame deltas, terrain maps and applied-input feedback through HeuristicPolicy, Unstick and Navigator. The columns add the policy commits in order on the same live078 frames. Each variant kept the recorded input history, so consecutive hypothetical attacks can count as separate opportunities. These totals cannot establish live press rates, hits or damage.

| live078 sample | Visits | Decisions | Offensive commands, parent / ordinary aim / + Doomstone | Idle commands, parent / ordinary aim / + Doomstone | Dash commands |
| --- | ---: | ---: | ---: | ---: | ---: |
| Other Tartarus | 32 | 8,412 | 885 / 1,038 / 1,038 | 2,053 / 2,047 / 2,047 | 168 |
| Doomstone | 3 | 2,661 | 256 / 299 / 764 | 1,547 / 1,547 / 1,082 | 42 |
| Furies | 3 | 4,385 | 302 / 351 / 351 | 982 / 982 / 982 | 182 |
| Asphodel | 4 | 5,459 | 264 / 264 / 264 | 3,743 / 3,743 / 3,743 | 55 |

The ordinary aim change primarily replaces walking turn commands. The Doomstone change added 465 stationary attack opportunities to recorded holds. Six changed decisions preceded logged fragment damage by up to three bridge frames. The new decision still holds position, so the replay cannot establish reduced contact.

The separate shop scan found four pre-boss frames with an identified affordable meal and zero with both an affordable Heart and meal identified simultaneously. The closed-loop purchase order is therefore verified on the reconstructed situation. The 47/150 HP visit does not establish that both labels could be read before the Heart purchase.

### Fragment evidence

The fragment weapon targets the nearest friendly unit. Its projectile inherits a drawn laser preview and origin flare from `EliteBeams` (`WeaponData.lua` and `EnemyProjectiles.sjson`). The main stone's radial spokes are a separate weapon. The fragment beams track their target, so the spoke proxy cannot identify where the beams will cross the hero's path. The damage ledger names the fragment weapon. The observations identify visible fragments and give generic release ages, which supply timing for some hits and leave the beam endpoints and responsible fragment uncertain. Of the 731 fragment HP in the visit ledger, 729 HP matched a prior joined input. None of those observations carried a drawn beam row. A visible fragment had a generic release age of at most 0.15 s for 232 HP, and the main stone spoke guard was active for 395 HP. The prior command was idle for 296 HP, walking for 292 HP, a dash for 27 HP and an attack for 114 HP. These are observations of the commanded action around impact, with several ticks possible from the same beam. I chose to use the established gap to attack the main stone.

### Verification and open issues

- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_policy_heuristic.py tests/test_preboss_shop.py` passed all 309 tests. All three new regression tests failed against code loaded from the parent branch.
- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. The checks were targeted during the live batch.
- The analysis scripts and outputs are in the main checkout's ignored `runtime/analysis/119/`. Live runs must measure landed swings, fragment damage, room clear time, any new exposure from rooting to attack, and the shop labels available before purchase.

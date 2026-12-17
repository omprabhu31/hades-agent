# 118: Reach the Furies with more health
Status: DONE (merged; live check pending)
Owner: Codex
## Goal
Find what costs the agent most health and revives in Tartarus before the Fury room, and implement the fixes with the best evidence.
## Context
- live080 (17 December 2026, Mirror maxed for survival: three Death Defiances, +25 health): its second run still entered the Alecto fight on 18 of 150 health and died. Handoff 116's table shows most Fury losses began well below full health.
- Bridge logs `runtime/logs/live076.jsonl`, `live077`, `live078`, `live078b`, `live080` (still being written: read, never lock); runs under `runs/` with `episodes.jsonl`. Earlier ledger work: `runtime/analysis/damage_by_attacker_029_030.txt`, `runtime/analysis/live076/dmg.json`, handoffs 040, 046, 047.
- Policy: `agent/policy/heuristic.py`. Boon, hammer, shop and door choices: `agent/macro/rules.py`.
## Work
1. Over those sessions: health lost and revives spent per Tartarus room, by attacker, by room, and by what the hero was doing. Normalise by how often the attacker is present.
2. Damage output: time to clear, share of decisions spent attacking while a target is in reach, idle or walking time with no threat near, and how dealt damage and clear time vary with the hammer, boons and casts held. Is slow killing a cause of the health loss? Say what the data can and cannot show.
3. Health economy: healing offered and not taken (fountains, shop food, hearts, wells), using visible information.
4. Implement at most three changes with the best expected health saved, each replayed over the recorded rooms. Prefer simple, general changes over enemy-specific ones where the evidence allows.
## Scope
`agent/policy/`, `agent/macro/rules.py`, `agent/env/`, tests, this handoff. Not Alecto saw code (116) and not Grenadier or Pitcher code (117). No mod changes.
## Acceptance criteria
A ranked table of causes with health figures and sample sizes; each change with replay evidence and a test that fails on the old code; what only a live run can show.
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

### Attrition before the Furies

Streamed live076, live077, live078, live078b and a bounded snapshot of live080. The sample covers 275 pre-Fury Tartarus visits (238 combat), 5,795 HP lost and 25 Death Defiances. Damage is the ledger's HP lost, including the fatal portion before a revive. I counted each ledger event once and assigned it to the room where it first appeared. I matched combat inputs to frame and wall time, and assigned hits to the most recent joined input within 0.5 s. This measures what the agent had recently commanded, with some lag between input, damage and bridge export.

| Session | Visits | HP lost | Death Defiances |
| --- | ---: | ---: | ---: |
| live076 | 89 | 1,955 | 8 |
| live078b | 78 | 1,537 | 6 |
| live077 | 36 | 889 | 5 |
| live080 | 33 | 792 | 4 |
| live078 | 39 | 622 | 2 |

| Attacker, ranked by total HP lost | HP lost | Damaging hits | Visits hit / present | HP per visit present |
| --- | ---: | ---: | ---: | ---: |
| Elite Witch | 868 | 178 | 21 / 23 | 37.7 |
| Doomstone fragment | 731 | 731 | 13 / 13 | 56.2 |
| Swarmer | 697 | 234 | 67 / 91 | 7.7 |
| Brimstone | 480 | 480 | 28 / 53 | 9.1 |
| Elite Inferno-Bomber | 457 | 43 | 9 / 9 | 50.8 |
| Elite Brimstone | 439 | 439 | 14 / 15 | 29.3 |
| Elite Lout | 427 | 57 | 15 / 16 | 26.7 |
| Lout | 418 | 53 | 28 / 46 | 9.1 |
| Elite Thug | 358 | 36 | 18 / 22 | 16.3 |
| Witch | 330 | 66 | 29 / 53 | 6.2 |

Presence means the attacker appeared among visible enemies or dealt a recorded hit in that visit. One beam contact can produce repeated one-HP ticks. The rooms with the most attrition were Doomstone (`A_MiniBoss04`, 769 HP and five revives across 13 visits), `A_Combat07` (529 HP and three revives across 13 visits), and Inferno-Bomber (`A_MiniBoss01`, 457 HP and one revive across nine visits). `A_Combat20` cost three revives across four visits. In aggregate, walking accounted for 3,561 HP, idle for 1,264 HP, stationary offence for 745 HP, dashing for 110 HP, moving offence for 89 HP, and unmatched inputs for 26 HP. These totals do not adjust for time spent in each action or threat density.

### Damage output

There were 73,807 matched combat decisions. Of 32,951 with a stationary sword-range proxy (a visible enemy with line of sight within 240 world units), 5,813 (17.6%) requested attack, special or cast. This includes cooldown gaps and movement used to escape. Across 7,962 sampled wall seconds bounded by joined inputs at most 0.5 s apart, 427 s were spent walking and 169 s idle without a visible threat within 600 units. That proximity test cannot identify projectiles or hazards absent from the observation.

| Build or action, 233 matched clears | Clears | Median game s | Median damage dealt | Median damage/game s | Median HP lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| All clears | 233 | 27.05 | 1,010 | 35.76 | 15 |
| No tracked sword hammer | 145 | 24.05 | 840 | 34.07 | 10 |
| Flurry Slash | 37 | 30.15 | 1,050 | 34.98 | 12 |
| Breaching Slash | 18 | 29.55 | 1,570 | 51.31 | 19 |
| Double Edge | 17 | 39.80 | 1,550 | 38.85 | 20 |
| Piercing Wave | 16 | 34.30 | 1,700 | 51.70 | 30.5 |
| Attack boon present | 165 | 27.85 | 1,110 | 38.10 | 18 |
| No attack boon | 68 | 25.85 | 840 | 30.68 | 8 |
| Cast boon present | 74 | 37.02 | 1,760 | 46.87 | 24.5 |
| No cast boon | 159 | 23.70 | 830 | 32.16 | 10 |
| Recorded cast fire | 160 | 27.38 | 1,015 | 36.94 | 12.5 |
| No recorded cast fire | 73 | 26.90 | 1,000 | 31.83 | 20 |

Build groups use the first visible trait tray and overlap. Cast fire uses the measurement ledger's RangedWeapon entries. Total dealt damage comes from the episode record. Longer clears went with greater losses (Pearson r = 0.679 overall, 0.613 after centring within room name, 233 clears). This is consistent with longer exposure contributing to attrition. Enemy composition, armour, later depths, movement interruptions from getting hit, and excluding uncleared fights prevent a causal estimate. The raw build comparisons give no basis to change boon, hammer or cast priorities.

### Healing economy

- Of 14 visible, priced shop meals across 26 shop or pre-boss visits, eight had a disappearance and named heal, restoring 396 HP. One of the other six cost more than the visible balance, one had an eight-HP deficit, and four became identifiable after a Heart purchase left fewer than 50 Obols. In the live078b pre-boss visit at 47/150 HP, the agent had 153 Obols before buying the Heart. A 50-Obol meal, had it been identified and reachable first, would have been affordable and could have restored 60 HP immediately versus the Heart's 25 HP and 25 max HP. The prices appeared locally, so the logs do not establish that the agent could identify both before buying.
- Four of six priced shop Hearts disappeared with a 25-HP and max-HP gain. The remaining two were unaffordable when visible. Across 269 visits with eligible door snapshots, 28 offered Hearts and the baseline scorer selected 25. In the three other snapshots it preferred a boon at 146/150, 96/125 or 132/150 HP. This replays the scorer against visible options. The logs do not directly identify each chosen door.
- No healing reward door, pre-Fury fountain or Well screen was observed in these snapshots. The ten post-Fury fountain visits were outside the sample. An unopened Well or an unlabelled shop ware cannot be counted as a known missed heal.

### Change and replay

Elite Witch bolts are now tracked on the policy's game clock through the portion of their flight reachable in the next few decisions. The previous guard expired at about 0.7 s. The projectile has a nominal speed of 570 world units/s and a range of 1,200 (game `EnemyProjectiles.sjson`, `LightRangedWeapon`), so some bolts can still be approaching after the old cutoff. The policy uses the observed source, facing and release age. At longer ages it guards a finite forward segment and frees space behind the projectile. The fix does not infer individual pellet spread or unseen releases. I picked this change over a broader targeting or economy change because the rule had a concrete timing defect and a replayable outcome. Doomstone fragments and other high-loss sources still warrant investigation.

Replayed 6,655 joined decisions across all 23 elite-Witch visits with visible input only, aligned room maps when available, and feedback of the recorded movement and buttons to both policies. At 4,287 decisions with an inferred later-flight lane, nominal endpoint exposure fell from 143 to 13. Among the 207 such decisions within three bridge frames before a logged elite-Witch hit, exposure fell from 35 to two. Across the replay, offensive decisions went from 486 to 484 and dashes from 126 to 135. Both policies were scored against the same reconstructed lane at each recorded position. Endpoint projections use nominal walks and dash landings and do not model the change in later hero or enemy positions, actual projectile spread, obstacle impacts or damage. A live run must establish whether the change reduces hits and preserves clear times and HP entering the Furies.

### Verification

- With the `hades` interpreter I ran `analyse.py`, `summarise.py` and `replay.py` under `nice -n 19`. The scripts and per-visit loss, revive and action records are in the main checkout's ignored `runtime/analysis/118/` (`visits.jsonl`, `summary.txt`, `replay.json`). The first replay completed the decisions but failed to serialise NumPy integers. I corrected the analysis output and reran it.
- The new late-bolt test fails on the `integration` policy. A draft fixture with a single 22-frame gap also failed on the changed policy. The checked-in fixture uses normal two-frame decisions to exercise the expiry and subsequent approach.
- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_policy_heuristic.py tests/test_fury_lightning.py` passed all 291 tests. `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. Verification was offline and targeted during the live batch.

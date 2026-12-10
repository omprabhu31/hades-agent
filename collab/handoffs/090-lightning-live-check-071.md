# 090: Lightning warning live check from session 071 (analysis only)
Status: OPEN
Owner: Grok

## Goal
Decide, with evidence, whether the drawn Fury lightning warnings the mod logs in `info.groundWarnings` are trustworthy enough to move into `obs` for a step-off policy: rows appear when the decal does, sit where it is drawn, and retire when it detonates. Lightning is now the largest damage source in Fury fights.

## Context
- Why now: in live071 the hit ledger (`info.heroDamage`) for the 11 Tartarus boss fights shows Alecto's chase lightning (`HarpyLightningChase` and `...Rage`) at about 520 damage over 4 fights, Megaera's `HarpyLightning` about 210 over 4, and Tisiphone's `HarpyLightningLine` and `HarpyLightningCardinal` about 100 over 3. Tisiphone's lunge side beams (086) did only 4, 0 and 6.
- The checklist to follow is `docs/knowledge/lightning_warnings.md`, section "Live check" (first volley, enraged chase, drawn edge vs the 300 x 150 ellipse, camera view, callback lag, strike retirement incl. after a map load). Also `docs/knowledge/enemies_bosses.md` (Fury sections) and handoffs 050, 066.
- Data (git-ignored, in the main checkout; read only, do not copy into the repo):
  - bridge log `runtime/logs/live071b.jsonl` (every observation; `d.info.groundWarnings`, `d.info.groundWarningDiagnostics`, `d.info.heroDamage`, `d.info.shots`);
  - run dir `runs/20261207T041858Z-heuristic-live071/`: `episodes.jsonl` (room, outcome, clip), `clips/room_NNNN.mp4` (normal-speed room clips), `inputs.jsonl`.
  - Boss episodes: A_Boss02 (Alecto) 8, 20, 43, 131; A_Boss01 (Megaera) 68, 95, 108, 120; A_Boss03 (Tisiphone) 57, 83, 143. Map clip names to episodes through `episodes.jsonl`.
- A quick script that sums `heroDamage` by weapon per boss room is fine to rewrite; it deduplicates ledger rows by (t, weapon, amount, hpAfter).

## Scope
- Analysis only. May write: this handoff's Report section, and a new results section in `docs/knowledge/lightning_warnings.md` (session 071). Throwaway scripts stay outside the repo or under `scripts/` only if they are reusable and clean (then say so).
- Must not change: agent code, the mod, tests, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- Do not launch the game, touch saves or install the mod.
- Every number must trace to a command you ran on the logs or a clip frame you looked at; label anything inferred. Report negative or inconclusive results as they are.
- Repo is public: no absolute home paths, secrets or personal details in committed text; quote game scripts only as short cited excerpts. British English, no em-dashes.
- Commit on branch `research/090-lightning-071` only, staging specific paths.

## Acceptance criteria
For each Fury with lightning in live071:
1. Every lightning hit in `heroDamage`: was there a row covering the hero's position at the hit, its age, and the hero's distance to the centre in ellipse units.
2. Rows vs `groundWarningDiagnostics`: published vs popped vs launches; any desync, overflow, droppedByReset, deathBeforeLaunch; first volley of each fight present or not.
3. Clip checks on a sample (at least 3 volleys per Fury, including one enraged Alecto chase): decal onset vs first row (lag), drawn edge vs 300 x 150, centre position, retirement at detonation, any off-camera rows.
4. A verdict per check: PASS, FAIL (with the failing case) or NOT MEASURABLE (why), and a recommendation: move rows to obs as they are, with named fixes, or not yet.

## Report
(owner fills in: findings per check with commands and numbers, verdict, recommendation, open issues)

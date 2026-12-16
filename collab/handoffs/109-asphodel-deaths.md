# 109: Why the agent dies in Asphodel (analysis only)
Status: DONE (2026-12-16; report in runtime/analysis/asphodel2/report.md, fixes 1 and 2 briefed as 110)
Owner: Grok

## Goal
A ranked, evidenced list of what kills the agent in Asphodel and which visible-information changes would save the most health, so that the lead can brief fixes.

## Context
- live076 (`runs/*live076`, bridge log `runtime/logs/live076.jsonl`): 10 Asphodel rooms, 5 deaths: B_Combat10 (episodes 12 and 70), B_Combat07 (57), B_Combat09 (85), B_MiniBoss01 (35). live075 (`runs/20261214T*live075*`, `runtime/logs/live075.jsonl`, 2.4 GB): 23 rooms, 12 deaths.
- Largest source in live076 Asphodel combat rooms: BloodlessWaveFist, 287 HP in 41 hits; 112 HP in one or both of the B_Combat10 deaths at depth 17 (the lead's count pooled them) and 77 in the B_Combat07 death. Others: BloodlessGrenadier, lava, berserkers. Damage events: `runtime/analysis/live076/dmg.json`.
- Health on entering an Asphodel room in live076 was about 49 to 124; the Fury fights before them ended at 7, 10, 24, 10 and 45 HP.
- Decisions in Asphodel are slow: gaps between sent actions often reach 0.25 to 1.5 s against 0.1 s in Tartarus. Task 108 (another agent) is fixing that. Here, measure how much damage fell inside such gaps: compare each hit with the time since the last sent action in `inputs.jsonl`.
- Prior analysis: `collab/handoffs/103-asphodel-movement.md`, `runtime/analysis/asphodel/report.md`. Threat knowledge: `docs/knowledge/`.

## Work
1. For every Asphodel death in both sessions: entry HP, revives left, damage by attacker, the last 10 s, and the proximate cause. Look at clip frames, not only logs.
2. BloodlessWaveFist: what is drawn before its wave (pose, animation, duration), the wave's reach and speed, what the hero was doing at each hit, and whether `obs` already carries enough to dodge. Cite installed game scripts as short excerpts only.
3. Split the lost health into: hits during decision gaps of 0.25 s or more; hits with a visible warning and time to react; hits without. Give counts, and the uncertainty of each rule.
4. Health economy: how HP on entering Asphodel relates to dying, where healing was available and skipped (fountains, hearts, shop food, boons offered), within visible information.
5. Rank at most five fixes by estimated health saved, each with evidence, risk and the code it would touch. State sample sizes; do not present correlations as causes.

## Scope
No code changes and no commits. Write the report to the main checkout's `runtime/analysis/asphodel2/report.md`, with your scripts beside it, and return its summary as your final message.

## Acceptance criteria
Every number is reproducible by a named script; 17 deaths covered or the missing ones named.

## Hard rules
- The user is working on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and stream the large logs line by line (`runtime/logs/live076.jsonl` is 874 MB). Never launch the game, touch saves or install the mod.
- Visible information only (AGENTS.md rule 5): the policy reads obs, never `info`. Hidden fields are for measurement only.
- Public repo: never commit clips, logs, frames or game files. Analysis output goes in the main checkout's git-ignored `runtime/analysis/` (first entry of `git worktree list`). No absolute home paths or personal details in committed files.
- British English, no em-dashes. Every number traces to a command you ran; label inference. Report negative results.
- Must not touch: `mod/`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents.

# 084: Why the agent loses to Tisiphone (A_Boss03), analysis first
Status: OPEN
Owner: Grok

## Goal
Explain, from the recorded fights, what kills the hero against Tisiphone (`Harpy3`, A_Boss03), and propose (do not yet implement) the smallest changes to the heuristic and, if needed, the read-only mod's visible cues that would most improve the fight. Tisiphone is 0 of 2 in session 070 and has been the weakest Fury since 058.

## Context
- Fights (session 070, speed 1.0):
  - live070b, episode at 14:38:38 UTC: dead after 61.7 game s, 171 damage taken, 2,971 dealt. Run dir `runs/20261206T140111Z-heuristic-live070b`, clip `clips/room_0048.mp4`, observation log `runtime/logs/live070b.jsonl`.
  - live070d, episode at 16:01:26 UTC: dead after 22.9 game s, 95 taken, 1,736 dealt. Run dir `runs/20261206T154755Z-heuristic-live070d`, clip `clips/room_0019.mp4`, observation log `runtime/logs/live070c.jsonl` (live070d shared it).
  - Per-decision inputs: `inputs.jsonl` in each run dir. Earlier Tisiphone fights are in older run dirs under `runs/` (search `episodes.jsonl` for `A_Boss03`).
- Knowledge: `docs/knowledge/enemies_bosses.md` (Furies section), `docs/knowledge/lightning_warnings.md` (`HarpyLightningTisiphone`). History: handoffs 058 (Fury fights), 064/066/069/076 (Alecto cues; the same cue machinery applies). Game scripts (read only): the Steam install `Contents/Resources/Content/Scripts/` (`EnemyData.lua`, `WeaponData.lua`, `EnemyAI.lua`), and `Game/Animations` for drawn poses.
- Damage attribution: the bridge logs hits and damage by weapon name in `info` (see 076's Report on `info.shots` and the hit and damage ledgers).

## Scope
- May edit: `docs/knowledge/`, analysis scripts under `runtime/analysis/084/` (git-ignored) and this handoff's Report. No code changes in this task.
- Must not touch: anything else. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Proposals must use visible information only as policy input (drawn telegraphs, positions, HUD); hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files; quote game scripts only as short cited excerpts.
- British English, no em-dashes.

## Acceptance criteria
- Damage taken per fight broken down by Tisiphone weapon or attack (and other sources), with counts and timings, and the killing hits.
- For each top damage source: is its wind-up drawn (cite the script or animation), is it exported to the agent today (check the observation log), and what did the agent do in the 1 s before each hit (from inputs.jsonl)?
- A ranked list of proposed changes with expected effect, risk, and which files they would touch. Say plainly what cannot be determined from two fights.
- Commit the Report and any docs/knowledge update on branch `research/084-tisiphone` only. Do not push.

## Report
(owner fills in)

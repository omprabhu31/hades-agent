# AGENTS.md: hades-agent (Hades player agent)

Project-specific instructions for every agent in this repo. The global defaults live in `~/projects/agent-collab-setup/global/AGENTS.md` and load automatically. This file adds to them, and wins where the two disagree.

## Project

Hobby project, public on GitHub at `github.com/omprabhu31/hades-agent` (user instruction, 2026-11-26): train an agent that plays the user's own Steam copy of Hades (macOS build, runs under Rosetta) and beats it, meaning it defeats Hades at the end of the Styx at Heat 0, without God Mode. No deadline.

## Hard rules

1. Train only in an empty save slot (Profile2-4). Never write to or delete `Profile1*` in `~/Library/Application Support/Supergiant Games/Hades/`. Back up the save folder to `backups/` before any run that touches saves.
2. The agent plays under the same conditions as a human: it may earn and use every temporary and permanent upgrade a normal player can (Mirror of Night, keepsakes, weapons, Pact, etc.), and nothing a human can't.
3. God Mode is allowed only as a labelled early milestone. The final target and any "beat the game" claim must be without God Mode, at Heat 0.
4. Game-file changes are limited to loading our read-only state mod (approved 2026-11-26). Every change must be reversible by `mod/uninstall.sh`, and the original files must be backed up to `backups/game-originals/` first. The mod must not change gameplay, damage, drops, RNG or difficulty.
5. **Visible information only.** The mod may pass the agent only what a human can see on screen: positions of the hero, enemies, projectiles and obstacles; health bars (as shown, e.g. a fraction, not hidden exact values the UI does not display); attack telegraphs that are drawn; door reward icons; menu and dialogue contents; resources shown in the HUD. Never hidden values: RNG state, unrevealed rewards, AI timers or intentions not telegraphed, enemy stats the UI does not show. Hidden values may be used only for reward computation and logging, never as policy input. When unsure, treat a value as hidden and ask the lead.
6. Game speed may be changed for training. Any evaluation that counts towards a milestone runs at normal speed (1.0).
7. **Only one Hades instance at a time** (user instruction, 2026-11-26). Before launching, check `pgrep -x Game.macOS` and stop any running copy first. The game ignores SIGTERM and SIGINT; stop it with the in-game Quit or, at the main menu, `kill -9`. Code that launches the game must enforce this.
8. Stop the game only through its menus (`scripts/quit_game.py`); a hard kill during play can corrupt the save. Any global table a mod adds must be listed in `SaveIgnores`. When a live session ends, give up the current escape attempt (pause menu Give Up, as a player would) before quitting, so the next session always starts from the House of Hades; `scripts/quit_game.py` does this by default and stops for manual handling when the game state is unclear; its `--keep-run` flag is for debugging outside live sessions only (user instruction, 2026-12-14).
9. Never commit save files, game files, game assets, clips or run logs (`backups/`, `runs/`, `runtime/` are git-ignored). The repo is public: no absolute home paths, secrets or personal details in committed files; quote game scripts only as short cited excerpts.

## Environment

- Game: `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app` (x86_64). Scripts in `Contents/Resources/Content/Scripts/*.lua`.
- Saves and log: `~/Library/Application Support/Supergiant Games/Hades/` (`Hades.log` is the game's log).
- Conda env: `hades` (Python 3.11), defined in `environment.yml`. Use `/opt/miniconda3/bin/conda run -n hades ...` (the shell `conda` function is broken in agent shells).
- PyTorch on `mps` when available, else CPU.

## Verification

Before handing back: `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` (both must be clean).

## Roles

Global default: Claude leads; Codex, Cursor and Antigravity are subagents; Grok is fallback lead. Briefs go in `collab/handoffs/`. Work by one provider is reviewed by another before it counts as done.

Only one agent may drive the game (launch it, send input, install the mod) at a time, because there is one copy, one screen and one keyboard. The lead assigns that; a subagent touches the running game only if its brief says so.

## Collaboration files

- `collab/STATUS.md`: phase, task board, blockers, decisions (lead maintains)
- `collab/LOG.md`: append-only dated log (all agents append)
- `collab/handoffs/NNN-name.md`: one per delegated task

## Questions to the user

The lead asks the user through the host's interactive question tool, not in plain chat text (user instruction, 2026-11-26).

## User instructions

- Target: beat Hades at Heat 0; God Mode only as an early milestone, not the goal (user instruction, 2026-11-26).
- The overarching goal is to train a reinforcement learning agent, not to win with a hand-written policy. The hand-written policy is the teacher and the baseline; training has priority over polishing it, and a win by it is reported as such (user instruction, 2027-01-01).
- Train in an empty save slot; the agent may earn every upgrade a normal player would and should be affected by everything a human player is (user instruction, 2026-11-26).
- Hobby project; originally local only, then published as a public GitHub repo with a status README (user instruction, 2026-11-26).
- Mod limited to on-screen information only, never hidden values (user instruction, 2026-11-26).
- Game speed may be changed as the lead sees fit (user instruction, 2026-11-26).
- Use the global multi-agent setup to collaborate (user instruction, 2026-11-26).
- Scope: first pass focuses on beating the game end to end (permanent buffs such as the Mirror of Night are in scope where they help); the long-term goal is for the agent to do everything a player can do in the game autonomously (talking to characters, side quests, unlocking weapons and permanent boosts, and the rest). See `docs/plan.md` "Scope and roadmap" (user instruction, 2026-11-26).
- Only one Hades instance may run at a time (user instruction, 2026-11-26).
- Record a video clip of each training iteration/episode as visible, measurable evidence of improvement (user instruction, 2026-11-26).
- If Claude is about to run out of usage, it hands the lead to Grok first, with `collab/STATUS.md` and a lead handoff in `collab/handoffs/` current enough to resume from (user instruction, 2026-11-26).
- Save every training run separately with its results, parameters and everything associated with it (user instruction, 2026-11-26).
- Subagent models, always (user instruction, 2026-11-27; Codex, Grok and Claude efforts changed to medium, user instruction, 2026-11-28):
  - Codex: GPT-6.2 Sol, medium effort.
  - Grok: Grok 4.7, medium effort.
  - Cursor: Composer 2.5.
  - Antigravity: Gemini Helium, high effort (user instruction, 2026-12-22; was Gemini 4 Hydrogen).
  - Claude: Opus 5.6, medium effort (user instruction, 2026-12-22; was Opus 5.5).
- Never run subagents in fast mode; it costs more. The host defaults to fast for Codex and Grok, so every delegation must switch it off explicitly: Codex `serviceTier: "default"`, Grok and Cursor `fastMode: false`, Claude `fastMode: false` where the model offers it (Opus 5.6 has no such option) (user instruction, 2026-12-16).
- Fixes are validated by at least two of Codex, Grok and Antigravity. While Grok and Antigravity are out of usage, the two reviewers are a fresh Codex session (not the author) and a Claude session (user instruction, 2026-11-29).
- While Codex is out of usage, Claude subagents (Opus 5.6, medium effort) take Codex's tasks, both implementation and review (user instruction, 2026-12-06; Codex usage reset the same day, so new tasks go to Codex again).
- Claude cannot read its own usage limits, so it keeps `collab/STATUS.md`, `collab/LOG.md` and the lead handoff current after every milestone during long autonomous work, so that a usage cut-off loses at most one step (user instruction, 2026-11-27: save state when near the limit).
- Clips cover each room visit end to end: entering the room, combat, the reward and leaving through the door, not combat alone (user instruction, 2026-11-28).
- After combat the agent does not walk to dropped Bloodstones; the game returns them on leaving the room (user instruction, 2026-11-28).
- Calls and other pop-ups (e.g. a WhatsApp call) must not end a run: the agent pauses on an interruption and resumes on its own once the Mac is idle; a STOP file still ends a run at once (user instruction, 2026-12-04).
- Until 2026-12-16 the lead may start as many Claude subagents (Opus 5.5, medium effort) as the work needs, for implementation, analysis or review, because the user has spare Claude usage that expires then (user instruction, 2026-12-14).
- Approval is needed only to start a live session, because it stops the user from using the Mac. All other work (offline fixes, analyses, reviews, merges, commits and pushes to GitHub) the lead and agents do without asking; this standing permission overrides the global rule to ask before pushing to a public remote (user instruction, 2026-12-14).
- Before every push, review what has changed in the repo since the last push (`git log --oneline origin/main..main` and the diff) and update `README.md` if its status, results or next steps are out of date (user instruction, 2026-12-13).
- When quitting a live session, give up the current run first so the next live session always starts from the House of Hades (user instruction, 2026-12-14).
- Estimated enemy shots: the policy may be given a position calculated from a shot's launch, only while the shot should be visible on screen and with nothing about who fired it or when, i.e. behind all six gates in `collab/handoffs/163-visible-shots.md` section 3. First a live session only logs data to check the estimates against the real shots; a weapon's shots reach the policy only if they pass that check. This is a narrow exception to hard rule 5 (user instruction, 2026-12-22).
- The box of gate 1 of 163 (810 by 350 round the picture's centre) may be widened for the Wave-Makers' ground waves, up to near the picture's edge and never outside it, once the wider box has been checked against recorded waves. The other gates and the other weapons' box stay as they are (user instruction, 2026-12-26).
- Estimated enemy shots may also reach the policy while he holds a boon of Demeter (gate 5 of 168 had switched them off for the whole run), all other gates unchanged, and only after a live session has logged them with such a boon and they match the real shots. The two traits that do slow shots stay out (user instruction, 2026-12-27; `collab/handoffs/282-demeter-gate.md`).
- The saw blade alone keeps its estimated places also while he holds the boon trait `MaximumChillBonusSlow`, as long as no other trait that slows shots or enemies by an unchecked amount is held with it. All other gates stay as they are (user instruction, 2027-01-01; `collab/handoffs/423-saw-colder-chill.md`).
- The area in which an enemy's launch counts as seen (800 by 400 round the picture's centre) may be widened up to near the picture's edge and never outside it, for each kind of enemy only after a check against recorded launches (user instruction, 2026-12-27). The box for the shots' own places (gate 1 of 163) stays as it is.
- An estimated enemy shot may go on past an outline of the room map that never stops shots in the game: only a short list of kinds of outline, each checked first against recorded shots. It still ends at every real wall and at its logged end, and the other gates stay as they are (user instruction, 2026-12-30; `collab/handoffs/358-gate-4-outlines.md`).
- The agent may make any computation, based on what is on screen, that an average human player can (user instruction, 2026-12-22). Lead's reading: tracking and extrapolating things it has seen, remembering where an enemy was last seen, and timing attacks from the moment they became visible are fine; the inputs must still be on-screen information (hard rule 5), and precision or foresight well beyond a person's is not. A shot whose launch was off screen still needs the six gates above.

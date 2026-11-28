# 028: Independent review of the live-session-027 fixes
Status: OPEN
Owner: reviewers Grok (Grok 4.7, high) and Antigravity (Gemini 4 Hydrogen, high). The code was written by Claude and reviewed round by round by Codex (GPT-6.2 Sol, high). The user wants every fix validated by at least two of Codex, Grok and Antigravity.

## Goal
An independent check of every change since Grok's last review, before the next live session and before the heuristic is used as the teacher for behaviour cloning.

## What to review
`git diff 87ca1d8..HEAD`, restricted to code and tests: `agent/`, `scripts/`, `mod/`, `tests/`. `git log --oneline 87ca1d8..HEAD` lists the commits, and each commit message says what live problem it answers.

The main pieces:
1. **Combat navigation** (`agent/env/navigation.py`, wired in `agent/env/combat.py`):
   - stalled walks are re-planned over walked trails first, then the cell walk graph (`agent/macro/walkgraph.py`, including `block`, `trail_route` and `hazard_cells`);
   - a gap dash fires when no walking route exists;
   - a final trap guard runs before input.
2. **Heuristic** (`agent/policy/heuristic.py`):
   - plates and axes became a movement filter (`_keep_off_traps`, with a fixed-sense tangent round a zone);
   - boss-first targeting, plus the boss-room add range;
   - Meg's beam: a dash through her, then circling (`_beam_dodge`, `_circle_beam_source`);
   - the bomber strafe;
   - no melee back-off ping-pong (`retreat_below`);
   - Witch-bolt dodges in boss rooms only;
   - per-cue memory of walled walk directions; shared dash-charge feedback (`note_applied_button`).
3. **`UnstickPolicy`** (`agent/policy/unstick.py`): progress is measured along the applied movement.
4. **Macro** (`agent/macro/driver.py`):
   - bounded `walk_planned`, with re-planning and link blocking;
   - dashes towards a door (Tartarus only);
   - `take_door` within a budget;
   - `seek_conversation`.
5. **Run loop** (`scripts/run_agent.py`): the room watchdog, story rooms (talk to a character), dialogue choices (the top option after 6 clicks), navigation counts, and applied-action feedback.
6. **Map builder** (`scripts/build_door_routes.py`): walked trails and graph links, split on visible evidence only (fast motion, a drop in the visible HP bar, log gaps).
7. **Mod** (`mod/AgentBridge.lua`):
   - `Sections.runCharacters` exports `obs.npcs` (id, x, y, usePrompt; no names);
   - NPC-group units are excluded from enemy and breakable rows.
8. **Door rules** (`agent/macro/rules.py`): shop doors keep their base score until a buyer exists.

## Hard rules that matter
- **Rule 5:** the policy, encoder, heuristic, navigator and macro decisions may use only information drawn on screen. Hidden values (the `info` ledger, exact HP, internal names of undisclosed characters) are for reward and logging only. The hero's own past positions count as visible map knowledge.
- **Rule 4:** the mod is read-only. Wrappers forward unchanged and never write game state. Each section runs under `pcall`. No new unlisted globals.
- **Rule 8:** scripts never hard-kill the game.
- **Rule 6:** milestone evaluations run at speed 1.0.

## Scope
READ-ONLY:
- no edits, commits or pushes;
- do not launch or touch the game;
- no network;
- throwaway files only under `/private/tmp`, deleted afterwards;
- remove any `__pycache__` you create. A stale .pyc once gave a false test result.

Allowed checks:
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests`

For fact checks, the game scripts are in "~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/Scripts/*.lua", with `Game/` sjson alongside.

## What to check
1. Rule 5 and rule 4 violations.
2. Behaviour that is wrong in realistic play:
   - hangs or loops;
   - the hero walking onto armed traps or into pits;
   - dodges that cannot fire;
   - fights where he stops swinging;
   - interactions between the navigator, the heuristic reflexes, unstick and the trap filters.
3. Crashes: None handling, missing fields in old logs.
4. Consequences for the learning pipeline:
   - the BC replay (`agent/learn/dataset.py`, which runs the teacher with `infer_stalls=False` and no navigator);
   - PPO, which records the sampled action while the env may change the sent action;
   - the encoder recording the sent action.
5. Tests that do not test what they claim.

## Report
- First line: `VERDICT: SIGN OFF` or `VERDICT: CHANGES NEEDED`. Use `CHANGES NEEDED` only for a defect that gives wrong behaviour in realistic play, breaks a rule, hangs or crashes.
- Findings ranked blocker / should-fix / optional, each with `file:line`, the problem, a concrete scenario and a concrete fix.
- Concise, no praise.

## Result
(lead fills in)

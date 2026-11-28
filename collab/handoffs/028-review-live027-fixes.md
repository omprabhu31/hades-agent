# 028: Independent review of the live-session-027 fixes
Status: DONE (2026-11-28)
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
Every fix since 87ca1d8 is signed off by at least two of Codex, Grok and Antigravity (user request: "Get any fixes validated by at least two out of Codex, Grok and Antigravity"). Tree at 8727f33: 358 tests pass, pyflakes clean.

- **87ca1d8..3f869df** (combat navigation, heuristic, unstick, macro, run loop, map builder, mod, door rules): reviewed round by round by Codex, which signed off at the end of each round. Grok's review 028 and Antigravity's re-check 028 followed; Antigravity signed off.
- **ae5ff4c, 8eb8bf7** (Grok's and Antigravity's review-028 findings: Meg's beam tracking and orbit progress, the door dash on the quantised direction, PPO storing the sent action and its log-probability on the pre-step copy, a replaced swing freeing the cooldown, the skirt loop fixes): Antigravity signed off (through 18fdef9); Grok confirmed at HEAD with no blocker or should-fix. Its three optional notes were applied in 8727f33 (a mutation-checked PPO test, a beam test that asserts the dash, the env comment).
- **Plate step-off** (4904937..0d67abf, now the shared `walkgraph.step_off`): Grok and Antigravity re-checked each round until both signed off on 0d67abf. Antigravity's optional note was applied in 5ce4383, which Antigravity signed off as well.

Sweeps at 0d67abf (policy and navigator together; hero knocked onto a plate):
- Rotated triangles, 14079 starts: 0 starts entered a plate he did not start on, and 0 got stuck, at every stride pattern tried (35-70, alternating 35/55 and 35/70, random 27-60).
- Clusters, 1000 starts: 2 entries, at strides 60 and 70/35, and 1 stuck, at 70. In each, every direction meets another plate before it leaves the one he is on.
- Antigravity's own sweeps: 3000 tight clusters, 0 entered and 0 stuck.

The comparison sweep at 4033ec6 had 110-165 entries at strides 60-65 and 161 at alternating 35/55.

Trade-off accepted by both reviewers: when the quick way off could carry a long stride onto the next plate, he takes a slower robust way that stays on the plate he is on for longer. A SpikeTrap fires 0.2 s after a unit enters and then rests 2 s, so the plate he is on has usually fired already, while a new plate would fire afresh.

Rejected with reasons: the heuristic and the navigator keep different long strides (60 and 70) on purpose; the navigator's is stricter, to allow for speed boons.

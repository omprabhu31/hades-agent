# 143: Elysium locked exits after the reward (live087, C_Combat05)
Status: DONE
Owner: Claude (Opus 5.5, implementation subagent)

## Goal
Find why live087 ended in C_Combat05 (depth 29) with the exits locked after the Hermes boon, and fix it the way a player would.

## Context
- live087 log (rows {t,k,f,d}), last room from line ~56800. Game scripts read-only; short excerpts only.
- AGENTS.md rule 5 (visible information only), rule 9 (public repo).

## Scope
`scripts/run_agent.py`, `tests/test_macro_walk_detours.py`, this file. No mod change. Game not touched.

## Acceptance criteria
- Tests for the fix; full suite and pyflakes clean.

## Report

### Cause: Thanatos's kill contest
Unit 1000001 is Thanatos, not an enemy or shade. Evidence:
- It is exported as `npcs` (the mod's `isRunCharacter`: `Groups` contains `NPCs`, not a boss, not `RequiredKillEnemies`), it appeared 2.7 s after the room loaded (t=4.1 s), a `Dialog` opened at t=8.9 s before combat started (t=13.3 s; his intro), and it moved round the arena during the fight while the agent and it shared the kills.
- After the fight (encounter 51 `cleared`, t=79.2 s) it walked north from (8130, 9232) to (8228, 8780) and stopped (t=81.0 s). This matches `ThanatosPostCombat` (EnemyAI.lua:3481): he moves to `SelectLootSpawnPoint(...)` ("Mode = Precise"), stops, then waits for the hero within 400 units (`NotifyWithinDistance ... Distance = 400 ... Timeout = 10.0`) before `HandleThanatosEncounterReward`.
- `HandleThanatosEncounterReward` (Interactables.lua:663) drops a Centaur Heart only on a player win (none appeared in the log, so the agent lost the contest or the reward never ran), then: `if thanatos.NextInteractLines ~= nil then UseableOn(...)`, else it clears `ActivatedObjects` and unlocks the exits itself. With lines to say, the exits unlock only in `ThanatosExit` (RoomPresentation.lua:4983, `CheckRoomExitsReady` / `UnlockRoomExits` after `ActivatedObjects[source.ObjectId] = nil`), which runs after his conversation.
- The hero stood at (7994, 9231), about 508 units from him, from t=80.4 s to the end; `usePrompt` never showed (the prompt draws only in range). `run_agent`'s locked-exit branch only ran in rooms named `*Story*`, so nothing walked to him and the room watchdog ended the run after 240 s.
- The other `Dialog`s at t=82.2 s were Hermes's boon dialogue before the `BoonMenu` (t=83.6 s), not Thanatos.

Inference, not verified live: whether the 10 s `Timeout` fires the notify (so the reward ran without the hero coming near) or the reward was still waiting on the hero. Either way walking up to him and talking resolves it, as it does for a player.

### Scan of other logs
`grep` over all `runtime/logs/live*.jsonl` for observations with an `npcs` row, `exitsUnlocked: false` and `combat: false`: apart from story rooms (A_Story01, B_Story01) and brief shop / pre-boss entries (A_Shop01, B_Shop01, A_PreBoss01; Charon while the room loads), the only hit is live087 C_Combat05 (5488 rows). This is the first Thanatos contest the agent has met.

### Change
`scripts/run_agent.py`: the locked-exit character branch now also runs in a room that has had a combat episode this visit (`visit_fought`) when an `npcs` row is present, the exits are locked, no door is lit and nothing is left to collect. It reuses `macro.talk_to` (approach until his drawn prompt shows, press interact, count only a dialogue) and the existing `MAX_STORY_APPROACHES` cap; log lines say `locked room:` instead of `story room:` there. The "seek the character" fallback stays story-only. Requiring a fight first keeps it from walking to Thanatos during his pre-fight intro or to Charon in a shop. No mod change: the policy input is unchanged and visible-only (position and drawn prompt).

### Verification
- New tests in `tests/test_macro_walk_detours.py`: after a fight in C_Combat05 with Thanatos's row and locked exits, the runner calls `talk_to(1000001, 8227.9, 8780.5)`; a fought room that never unlocks stops after `MAX_STORY_APPROACHES`; an unfought C_Combat05 and A_Shop01 with a character row do not approach. The first two fail on the old `run_agent.py` (checked), the third passes on both.
- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2005 passed, 23 skipped.
- `python -m pyflakes scripts agent`: clean.

### Open
- Not tested live. Thanatos can also teleport to an exit door when more than 800 units from the loot point (`ThanatosTeleportToExit`); `talk_to` uses his current row, so it should follow, but that path is unobserved.
- During his post-fight walk (up to ~2 s) the branch may start walking towards a moving target; the next loop pass re-reads his position.
- If the contest is won, the Centaur Heart is a pickup and is collected before the talk (the branch requires no collectable pickups).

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
- Not tested live. When Thanatos is more than 800 units from his target (`PostCombatTeleportIfPastDistance`), he teleports there after a 4 s wait (`ThanatosTeleportToExit`; despite its name the target is the loot point from `SelectLootSpawnPoint`, or the hero; correction from Grok's review). That path is unobserved; `talk_to` now rebuilds its ring when he moves (below).
- If the contest is won, the Centaur Heart is a pickup and is collected before the talk (the branch requires no collectable pickups).

### Review round 1 (Grok approved; Codex requested changes)
1. `talk_to` cached its ring per character and visit, so after Thanatos moved the retries walked his old ring. The ring now stores its centre and is rebuilt, with a fresh straight approach, when the character's row is more than `TALK_RING_MOVED` (100 units) from it; a smaller shift keeps the ring and its cursor (`agent/macro/driver.py`).
2. A collectable pickup appearing, or the exits unlocking, during a `talk_to` walk now ends the leg (`stop`) and returns control to the runner without spending the ring point; it compares against the state when `talk_to` started.
3. At the 12-approach cap in a fought room the runner no longer breaks out of the batch: it stops approaching, logs once ("waiting for the room watchdog") and leaves the stop to the room watchdog, which task 142 turns into Give Up and continue. Story rooms keep the old stop.

Tests (real `talk_to` through `_talk_fixture`): ring rebuilt after a 900-unit move (every walk within `TALK_RING` of his new place); ring kept for a 30-unit shift; hand-back on a new pickup and on unlocked exits; the fought-room cap waits for the watchdog (one log line, no "approaches; stopping", watchdog fires). All five new or changed tests fail on a8c75b5. Full suite: 2010 passed, 23 skipped; pyflakes clean.

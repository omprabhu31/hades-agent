# 431: an interruption nearly stops the game
Status: DONE, first live use open
Owner: Claude lead
## Goal
An interruption of many minutes no longer costs the run its lives.
## Context
- live163, 2 January 2027, B_Combat09: a macOS prompt (`UserNotificationCenter`) was open from 01:02 to 01:19 UTC. No key may go out under a prompt (382), so the game cannot be paused through its menu. It went on at 0.1 of its speed, about 100 s of game time without steering: all lives were lost.
- `InterruptionPause.wait` has always slowed the game to 0.1, the mod's lowest value.
## Change
- `mod/AgentBridge.lua`: the `speed` command goes down to 0.005, the value the game itself uses for its last stand effect (`CombatPresentation.lua:847`). Below 0.1 the bridge's own wait shrinks with the speed, so observations and commands keep the pace they have at 0.1 (about half a second and 2.5 s).
- `scripts/run_agent.py`: `PAUSE_SPEED = 0.005` for every interruption. 17 minutes are then about 5 s of game time, the 30 minutes of the whole budget 9 s.
- Speed is the one thing the mod may change, and only the agent's own pauses go under 0.1. The agent decides nothing while paused, and the run goes on at its normal speed.
## Limits
An older mod cuts the value to 0.1 and behaves as before. Inside one of the game's own slow-motion effects the speed is taken only when that ends, as before.
## Acceptance
Unit tests; then the first `interrupted` row of a session: `resumed` follows, the command is acknowledged (no `pause_speed_unacknowledged`), HP lost during the pause.

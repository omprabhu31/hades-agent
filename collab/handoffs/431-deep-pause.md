# 431: an interruption nearly stops the game
Status: DONE, first live use open
Owner: Claude lead
## Goal
An interruption of many minutes no longer costs the run its lives.
## Context
- live163, 2 January 2027, B_Combat09: a macOS prompt (`UserNotificationCenter`) was open from 01:02 to 01:19 UTC. No key may go out under a prompt (382), so the game cannot be paused through its menu. It went on at 0.1 of its speed, about 100 s of game time without steering: all lives were lost.
- `InterruptionPause.wait` has always slowed the game to 0.1, the mod's lowest value.
## Change
- `mod/AgentBridge.lua`: the `speed` command goes down to 0.005. Below 0.1 the bridge's loop waits on screen time (`waitScreenTime(0.5)`, as the game's own effects at 0.005 do, `CombatPresentation.lua:847-863`) and reads the command file every round. `wait()` would not do: it runs on `_worldTime`, a 32-bit float that grows through the whole session, and from about 1000 s on a frame at 0.005 is too small to move it.
- `scripts/run_agent.py`: `PAUSE_SPEED = 0.005` for every interruption. 17 minutes are then about 5 s of movement in the game, the 30 minutes of the whole budget 9 s (the mod's own clock may not move at all).
- `agent/bridge/tail.py` holds `PAUSE_SPEED`; `wake()` restores normal speed if an agent died during its pause, called when a session starts and before `quit_game.py` looks for a settled state; `still_frames()` tells how many frames belong to interruptions.
- `agent/macro/styx.py`: the milestone's fairness record accepts the new speed during a pause, and 0.1 from an older mod.
- `agent/env/combat.py`: frames of an interruption no longer age a magma pool for the held walk.
- `agent/env/combat.py`: estimated shots from before an interruption are forgotten (the mod's clock may have stood still while they crept on).
- Speed is the one thing the mod may change, and only the agent's own pauses go under 0.1. The agent decides nothing while paused, and the run goes on at its normal speed.
## Limits
An older mod cuts the value to 0.1 and behaves as before. Inside one of the game's own slow-motion effects the speed is taken only when that ends, as before.
## Acceptance
Unit tests; then the first `interrupted` row at more than 1100 s of the game's clock (an earlier one proves nothing): `resumed` follows, the command is acknowledged (no `pause_speed_unacknowledged`), HP lost during the pause, no stuck key or input recovery right after.
## Reviews (2 January 2027)
b (a fresh Claude session, the Python side): merge after fixes. High: a win after any pause would not have counted as a milestone (`Fairness` knew only 0.1). Medium: a game left nearly still by a killed agent was not woken. Low: magma pools aged by frames; re-sync at this speed untested live. All taken except the last, which is part of the live check. 
a (a fresh Claude session, the mod): no, as it stood. Critical: the first version shortened `wait()` instead; its clock would have stopped late in a session and the command to go on would never have been read (two of live163's three pauses). Fixed as proposed, with a test that drives the loop from a 32-bit clock; it fails on the first version at 1100 s (120 frames/s), 2100 s and 6000 s. Minor: shots from before the pause; taken. Second look at the new version: finding 1 gone; the game's hit effects end at full speed and the bridge took up to 0.5 s to take it back: now it looks every 0.05 s (the lead's fix as proposed, tested, not reviewed again).
Codex was out of usage.

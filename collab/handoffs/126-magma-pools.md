# 126: show the agent the magma pools in Asphodel
Status: OPEN
Owner: Codex
## Goal
The agent sees and avoids the temporary magma pools that the Asphodel geysers throw, as a player does.
## Context
- Asphodel rooms spawn 4 or 5 `LavaSplash` hazards every 10 to 11 s (`RoomDataAsphodel.lua` HazardData). Each charges for about 4 s and lobs one shot in a random direction. A warning decal is drawn at the landing point (`ReticleGraphic = "BlastWarningDecal"`), then a pool (`LavaPuddleLarge`: ellipse, 150 units by 0.6, 8 s, a tick every 0.2 s that grows with consecutive hits).
- The geysers themselves are in `obs.breakables`; the shots, warnings and pools are not in the observations at all. Burns in live082 (B_Combat09) were up to 170 units from any mapped lava, some with the hero standing still.
- Lava damage by room: live080 B_Combat10 107, live081 B_Combat07 119, live082 B_Combat09 170 (HP, all with no mapped lava underfoot in the last one; the first two not checked for that).
- No enemy had the Molten perk in these rooms, but it throws the same pools.
- Until this is done the only defence is the escape after the first burn (handoff 125).
## Scope
`mod/AgentBridge.lua` (read-only), `agent/env/` observations, `agent/policy/heuristic.py` (treat a warning or pool as a timed lava zone), tests. Not the game's files, and no change to gameplay, damage or RNG.
## Hard rules
Only what is drawn on screen may reach the policy: no aim, landing point or timing before its decal is drawn, and nothing off screen. Any global the mod adds goes in `SaveIgnores`. Do not start the game.
## Acceptance criteria
- First establish which Lua event reports the landing (for example a projectile event with a location, or the decal's animation), with the script reference. If none does, say so and stop: do not guess positions.
- Tests for the observation and the avoidance; pytest and pyflakes clean.
## Report

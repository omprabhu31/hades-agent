# 126: show the agent the magma pools in Asphodel
Status: BLOCKED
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

The Lua landing signal is `OnProjectileDeath`. The handler in
`Scripts/Combat.lua:2807` reads the projectile name, and its branches at
2856 and 2961 read `LocationX` and `LocationY`. It gives a position when
the lob dies. It cannot supply the warning centre while the decal is drawn
or confirm that the death produced a pool.

- `Game/Projectiles/EnemyProjectiles.sjson:3207–3232` defines the geyser lob's
  native reticle and detonation spawn. `SkipSpawnsIfBlocked` makes a
  landing insufficient evidence that a pool appeared.
- The pool uses a native projectile graphic
  (`Game/Projectiles/EnemyProjectiles.sjson:1669–1708`). The Lua reference to
  the pool in `Scripts/Powers.lua:447–448` reacts to damage after contact.
  `Scripts/RoomEvents.lua:895` can also expire pools before their normal fuse.
- The script search found no draw callback for either graphic. The
  documented projectile API has a name-based existence check and a
  weapon-property query, with no list of live projectile positions
  (`docs/game_state_reference.md:379–400`). There is no verified per-zone
  draw signal to gate by camera visibility.

Stopped at the observation gate. No bridge or policy code changed.
Commands run offline:

- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_asphodel_telegraphs.py` passed all 24 tests.
- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_bridge_mod.py` passed all 140 tests.
- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` passed.

Open: find a read-only signal for both drawn graphics. A later authorised
live check must match any proposed signal to recorded frames at first draw,
camera entry and exit, and removal, including blocked landings. Once the
signal is verified, check overlapping zones during combat and confirm that
the hero still attacks from safe ground.

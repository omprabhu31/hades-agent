# 126: show the agent the magma pools in Asphodel
Status: DONE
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

The lead revised the observation contract to report the impact a player can
see. The bridge publishes only the `x` and `y` of nearby `LavaSplash` and
`EliteLavaSplash` impacts in the first observation after their death callback.
There is no decal export. The bridge has no authoritative live camera
rectangle, so a conservative hero-centred inset accepts impacts within 450
units horizontally and 300 vertically at the callback. Active combat and
the in-game HUD gate the export. The existing save-ignored `AgentBridge`
table owns the transient rows.

`Scripts/Combat.lua:2807` defines `OnProjectileDeath`. Its branches at
2856 and 2961 read the world impact coordinates.
`Game/Projectiles/EnemyProjectiles.sjson:3207–3232` defines the lob's reticle
and detonation spawn. `SkipSpawnsIfBlocked` makes a landing without a pool
possible. The lead accepted the resulting false positive.

Both bridge readers retain a bounded history of the event frames so the
combat environment can deliver impacts skipped between policy decisions.
The heuristic remembers a 150 by 90 unit ellipse for eight seconds of
estimated game time per impact and clears it on a new room visit. It uses
the existing lava view for walk clearance, safe landings and exits.
Same-bank approach searches include pool footprints. Actual mapped lava
still determines when to invoke island routing. The policy leaves a newly
inferred pool on foot by the shortest clear exit, keeps a safe stationary
swing if the proposed attack step is wet, and crosses a pool when no
forward dry step passes and the original heading clears static hazards.
The existing burn escape still covers unobserved impacts.

### Recorded B_Combat09 check

A read-only Python scan of `runtime/logs/live082.jsonl` selected live082b
observations for B_Combat09 at depth 17. Across 6,604 observations, filtering
`info.heroDamage` for weapon `LavaSplash` and deduplicating its rolling rows
by event time and HP after the hit gives 100 damaging ticks and 170 HP lost.
The `info.shots` rows have shooter position, heading and age. The log has no
lob impact coordinates or pool centres, so the number of those 100 ticks
inside a pool inferred from a recorded landing cannot be determined.

### Verification

All commands used `nice -n 19 /opt/miniconda3/bin/conda run -n hades`.

- `python -m pytest -q tests/test_bridge_mod.py` passed 141 tests.
- `python -m pytest -q tests/test_env_combat.py` passed 125 tests.
- `python -m pytest -q tests/test_policy_heuristic.py` passed 271 tests.
- `python -m pytest -q tests/test_asphodel_crossings.py` passed 24 tests with 11 skipped.
- `python -m pytest -q tests/test_combat_approach.py` passed 56 tests with 2 skipped.
- `python -m pyflakes scripts agent` and `git diff --check` passed.

The synthetic checks cover impact timing, type, distance and room gating,
delivery across skipped bridge frames, dry detours, egress, sustained
attacks, forced crossings and expiry. A later authorised session needs to
check the engine callback against the actual visible impact, the inset at
camera transitions, and damage and attack cadence against overlapping real
pools. No live game actions or mod installs were performed.

### Review follow-up on the night batch

Fast-forwarded `fix/126-magma-pools` to `merge/night-batch` at `c059d5c`
before editing. The ranged guard now checks a forced crossing with only
temporary magma relaxed. The projectile, terrain and static lava checks
still apply. Dry forward steps take priority, with rear dry steps tried
if the straight crossing fails. The policy rechecks the crossing from
each new pose. Stationary swings use the ranged hold and cursor-facing
fuse checks.

The bridge now uses an 800 by 400 unit hero-centred inset and retains
impacts through menus and nil screens. It reports elapsed game time
since impact and discards events at eight seconds. The policy subtracts
that age from the pool lifetime. The combat environment also accounts
for skipped observation frames, drops replayed timeout events, and
bounds skipped events by the snapshots' receive times as well as frame
numbers. GameBridge takes its condition lock when copying the history.

`WeaponData.lua:7639–7730` defines the Hydra spit variants.
`EnemyWeapons.sjson:877–915` confirms that Spit 2, 3 and Frenzy share
`HydraLavaSpit`, while Exterior and Interior use
`HydraLavaSpitAccurate`. The latter inherits the former's
`LavaPuddleLarge` spawn (`EnemyProjectiles.sjson:1611–1663`). Both
projectile names now publish impacts. In the Hydra arena a firing head
can still be attacked from dry sword range when the next approach step
would enter a pool. The general movement guard rules out deliberate
pool crossings there.

The ellipse walk margin still uses the short-axis scale as a
conservative bound. A uniform world-space margin would need a different
distance calculation.

Checks run individually with
`nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/<file>`:

- `test_policy_heuristic.py` passed 277 tests.
- `test_hydra.py` passed 24 tests.
- `test_bridge_mod.py` passed 142 tests.
- `test_env_combat.py` passed 125 tests.
- `test_asphodel_crossings.py` passed 24 tests with 11 skipped.
- `test_combat_approach.py` passed 56 tests with 2 skipped.

`nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
and `git diff --check` passed. No live checks or installs were performed.

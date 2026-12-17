# 134: Continue after the Bone Hydra
Status: DONE
Owner: Codex

## Goal

After the Bone Hydra dies, finish the room and travel through the Asphodel stairs into Elysium under the existing batch budgets.

## Context

Base is `origin/main` at `71b105f`. Handoff 101 established the encounter-end wait after the Furies. Handoff 060 and the existing A_PostBoss01 tests established the guarded far press for stairs. This pass used synthetic observations, read-only installed Lua script inspection and the existing static geometry.

## Scope

Combat outcome and presentation handling, macro exits, one Exalted target preference and their offline tests. The game, the installed mod, saves and the live checkout were outside the edit scope.

## Acceptance criteria

- Confirm the Hydra clear after required enemies finish cleanup. Keep a bounded wait if a required enemy stays alive.
- Model the blocking reward, boat, post-boss service handling, stairs and automatic biome map. Confirm C_Intro arrival counts as a departure.
- Exercise Elysium exits, basic hazard classes, Exalted targeting and boss limits. Check generic room and reward fallbacks.
- Run related tests and pyflakes at nice priority 19. Commit on `fix/134-after-hydra` without pushing.

## Report

### Findings and changes

1. **A refused press could strand the agent at B_PostBoss01.** The static stair route exists at 395 units. Probes at 110 and 240 units found no route. The old code only used the mapped wide approach on the first attempt. The macro now uses it for the second eligible far press, with the existing per-visit cap and service, prompt and lava guards. A simulated mirrored B_PostBoss01 walk reached the stairs and sent both presses. The near-press retry still takes its closer approach.
2. **The biome map intercepted the door wait.** Like A_PostBoss01, B_PostBoss01 uses `UseBiomeMap`. The installed `RoomPresentation.lua` function `DoBiomePresentation` opens `BiomePresentation`, shows the map and closes it automatically. The old runner treated that overlay like an ordinary interaction result, lost the door transition count and could press interact during the map. The runner now waits for the arrival under the existing load timeout and sends no input to the map if the main loop sees it. The batch test counts one departure into C_Intro after one press.
3. **Asterius's solo outro can outlast the combat step while a required unit is alive.** `RoomEvents.lua` runs the outro before killing Asterius. `EventPresentation.lua` hides the HUD, blocks the timer, allows up to nine seconds for the walk and can open dialogue. The combat flag can be false through this sequence. CombatEnv now uses the existing bounded presentation grace on the visible HUD fade and combat-off observation in C_MiniBoss01. The runner supplies the standard dialogue click through the macro. The test holds the required unit alive through dialogue and confirms the episode only when the ending arrives.
4. **Hydra cleanup already has an authoritative ending.** `PickHydraVariant` in `EnemyAI.lua` sets the main head as the wipe trigger and `Combat.lua` destroys remaining required enemies when that variant dies. The read-only bridge in `AgentBridge.lua` waits for encounter completion and for live required units to be gone. No evidence shows a stuck side head after a real clear. The bounded presentation wait now also covers a visible Hydra outro with a required unit still present. The synthetic cleanup case crosses a normal step timeout before the latch arrives. The companion case never receives cleanup and times out without a clear. `RoomDataAsphodel.lua` sets a fixed reward spawn anchor and links the room to B_PostBoss01. The blocking-consumable regression retries the reward before advancing. Static geometry and the simulated boat walk reach the mapped interaction shore on dry ground.
5. **Unarmed Exalted were treated like ordinary targets.** `EnemyData.lua` defines the drawn `ShadeNaked` family with health and weapon pickup, and the bridge exports it as an enemy row. A nearby unarmed shade now wins ordinary target selection before a fresh pursuit, including the armoured variant in the test. Existing immediate defensive actions still take precedence. Theseus and Asterius are exported as enemies even with NPC groups. Scripted boss invulnerability ends in `BossStageTransition`. The policy can swing at a temporary shield or a frontal block, but a permanent invulnerable row was not established.
6. **No biome allowlist blocked Elysium.** The bridge publishes the room's biome directly. The runner uses observed doors, rewards and screens, while the planner falls back when geometry is missing or unaligned. The B_ and A_ checks gate region-specific movement, and lava checks also accept live lava observations. All 25 available C_* maps loaded. Static routes connected the first entrance to every exported exit at the normal 120-unit goal, or 395 units for C_PostBoss01, except one C_PreBoss01 anchor. C_PreBoss01 declares one exit and links C_Boss01. Both mapped entrances can reach exit 523843. Whether the inaccessible alternate anchor 515962 can be offered is unverified.

### Special rooms and hazards

- **B_PostBoss01 and C_Reprieve01** use the bridge's generic fountain rows. Existing pickup, fountain and door handling applies, and the Well and Pool of Purging overlays use the bounded Esc handler. Region exit routing accounts for fountain and service competition.
- **C_Intro** has an empty encounter, two mapped exits and a timed location presentation. Both exit routes exist in the static map.
- **C_Story01** is gated on seeing C_Boss01, so it cannot appear on the first traversal before the Champions. The bridge exports Patroclus and Achilles through generic character prompts. Story attempts and dialogue have the existing room guards. The first choice follows the runner's existing top-option heuristic.
- **C_Shop01 and C_PreBoss01** use the generic shop and pre-boss rules for priced wares. Shop passes, reopened screens and exit attempts have separate caps.
- **C_MiniBoss01–03 and C_Boss01** use the existing extended boss step cap. Early retirement in C_MiniBoss01 is handled above. The Champions encounter uses the ordinary confirmed-clear path after the pair is gone.
- **Elysium hazards** use the existing lane, fuse and pot classes. Static geometry includes statue footprints. The Archer Trap is represented by an emitter footprint when its row lacks an angle. Regenerating blast cubes use the existing fuse handling. No new combat timing or trap model was introduced.

### Verification

- `HADES_TEST_RUNTIME=<runtime> nice -n 19 conda run -n hades python -m pytest -q tests/test_postboss_exit.py tests/test_env_combat.py tests/test_hydra.py tests/test_elysium.py tests/test_macro_stall_guards.py tests/test_combat_step_limit.py tests/test_macro_walk_detours.py tests/test_navigation.py tests/test_macro_rules.py tests/test_preboss_shop.py tests/test_boat_rotation.py tests/test_interruption_pause.py tests/test_bridge_mod.py` passed 724 tests.
- `nice -n 19 conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. The commands used the configured conda executable.
- Static route probes read the live checkout's geometry only. The full suite and all live validation were excluded by the handoff.

### Open work in priority order

1. On the next authorised Hydra clear, verify the real reward spawn, pick-up and exit from the fight's final pose, the stair interaction range and C_Intro arrival. The static boat probe starts at the mapped entrance. The reward check uses synthetic positions.
2. On the first C_MiniBoss01 visit, verify the solo outro's dialogue click and latch at normal speed. Verify the one actual C_PreBoss01 door ID when that room is reached. The guess that 515962 is unused rests on the one-exit room definition.
3. Measure reversals from frontal shields, temporary boss immunity and Exalted rearm loops before changing combat. If shields cause repeated losses, capture their drawn cues before using them as target filters.
4. Measure damage from Archer Trap lanes and regenerating hazards before broadening avoidance, and verify which Patroclus option the generic dialogue coordinates select.

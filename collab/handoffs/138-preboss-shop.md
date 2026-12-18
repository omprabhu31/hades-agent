# 138: Wait for the Asphodel pre-boss shop entrance
Status: DONE (offline)
Owner: Codex

## Goal

Give the agent a chance to buy health and other wanted stock when B_PreBoss01 contains Charon's shop.

## Context

B_PreBoss01 is a map name. It can contain either a shop or a free room reward. The logs below are under the live checkout's ignored `runtime/logs/`. Frame observations came from `d.obs`. The bridge's stock and camera gate in `d.info.wares` corroborated the trace for diagnosis only.

| Run | B_PreBoss01 frames | Visible reward and outcome |
|---|---|---|
| live082, first | 83596 to 83877 | Free blocking Centaur Heart at (10878.1, 6545.7). At frame 83743, 53/200 became 78/225 and the balance stayed at 113 Obols. |
| live082, second | 107521 to 108031 | Free blocking Hermes boon at the same spot. Dialogue at 107819, boon menu at 107846, exits unlocked at 107889. Balance stayed at 334 Obols and health at 116/225. |
| live083, first | 66841 to 67123 | Stocked. Exit unlocked at 66889, 2.482 s after the first observation, at (9280.8, 7694), 21/225 HP and 321 Obols. No prices appeared. |
| live083, second | 90596 to 90906 | Stocked. Exit unlocked at 90644, after 2.466 s, at (9285.6, 7690.4), 20/225 HP and 226 Obols. One price appeared. |
| live084 | 50107 to 51011 | Free blocking Poseidon boon at (10878.1, 6545.7). Dialogue at 50763, boon menu at 50791, exits unlocked at 50834. Balance stayed at 445 Obols and health at 83/225 while visible. |
| live085b | 30577 to 31055 | Free blocking Hermes boon at (10878.1, 6545.7). No stock or prices on any of the 479 observations. |

In live085b the hero started at (9009.9, 7966), reached (10839.6, 6610.9) at frame 30752, then approached to (10907.1, 6547.3). The dialogue opened at 30865 and the free boon menu at 30892. The exit unlocked at 30936 and the hero walked to (11885.1, 6112.7) before leaving. While visible, the HUD stayed at 71/225 HP and 644 Obols. The runner recorded the Hermes boon choice. There was no health item to purchase on this visit.

### Stocked visits and the approach

Both live083 visits showed a coarse consumable at (10211.5, 6457.6), a boon at (10418.5, 6352.3) and a Pom at (10589.3, 6265). All were tagged as wares. The consumable was 1,928.6 units from the first observation in each visit. The bridge showed `wareLabels: true` throughout, with the first ready camera frames at 66925 and 90680. The consumable's identity remained unread.

- First visit. The hero moved left to (8820.7, 7872.1), then right towards shop floor. At frame 66909 it was at (9308.5, 7696.4). It passed no closer than 308.9 units to the consumable at 66988, 152.0 to the boon at 66994 and 108.6 to the Pom at 66998. The detail radius is 100 units. The hero continued east from (10593.2, 6373.5) towards the exit. The final visible balance was 321.
- Second visit. The same entrance path preceded a similar approach. The consumable came within 307.0 units at 90742 and the boon within 171.2 at 90748. The Pom showed its 100-Obol price and prompt starting at 90755, 88.7 units away, and showed a price for 15 frames. The hero continued east towards the exit after the prompt disappeared at 90770. There was no boon menu or change from 226 Obols.

The trajectories show the hero leaving without reaching the target consumable. The logs do not record which macro branch or individual timeout ended the walk. On the parent code, a stock-only frame with locked exits immediately starts a shopping pass. A geometry query using the recorded first live083 pose returns `UNSNAPPED_START` for the consumable. The macro can therefore fall straight into a timed direct walk during the entry movement. By the recorded unlock frame, the planner produces a route ending in detail range. This is a separate failure mode from 133's original travel allowance. Both stocked B_PreBoss01 samples predate 133, so they cannot measure its effect by itself.

The live084 runner's two `door Shop` entries went to ordinary shops. In B_Shop01, frame 17252 showed a 125-Obol Centaur Heart, with 326 Obols visible. By 17256 the heart disappeared and the balance was 201. In A_Shop01, frames 25328 to 25332 showed another heart purchase, at 125 Obols from a balance of 233. That visit also showed the drawn 50-Obol food label at frame 25308. These runs show the priced purchase path can work with 133.

## Report

- `agent/macro/driver.py` defers B_PreBoss01 wares while the visible exit is explicitly locked. The runner waits on the existing neutral path until the exit unlocks. Free blocking pickups are still collected. The walk caps and the bounded refund from 133 are unchanged.
- `tests/test_preboss_shop.py` replays live083's locked and unlocked observations, with the live084 food label used to model the later purchase. The test also checks the real geometry route from the two live083 poses. The live085b replay checks that the free Hermes reward still opens its menu without spending Obols or starting a shop timer. The pre-fix candidate filter fails the stocked replay.
- A health purchase cannot be replayed from live085b itself. Neither stocked B_PreBoss01 recording reveals the consumable's actual icon, price or purchase prompt. The new gate and simulated purchase are verified offline. A stocked B_PreBoss01 visit on the integrated code is still needed to verify the actual walk and purchase.

### Verification

- With `HADES_TEST_RUNTIME` set to the read-only runtime, `python -m pytest -q tests/test_preboss_shop.py tests/test_macro_rules.py tests/test_macro_walk_detours.py tests/test_macro_stall_guards.py` in the `hades` environment passed 298 tests.
- Running the stocked replay with `collectable_pickups` loaded from the parent revision failed at the expected purchase after the entrance.
- `python -m pyflakes scripts agent` and `git diff --check` passed. Commands ran at nice level 19 for offline analysis and checks. The full suite and live game were outside this brief.

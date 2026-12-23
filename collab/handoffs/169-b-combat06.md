# 169: Why live096 B_Combat06 (depth 17) lost 343 HP and ended in death

> **Lead's correction (2026-12-23).** This report says live096 had no
> `obs.view`. It did: 498 of the 536 sampled rows of B_Combat06 carry it, with
> half sizes 1,090.5 by 613.5. The hits it counts as "clipped" were outside the
> 910 by 450 box, which was then centred on the picture, not on the hero, so
> those counts are approximate. Piece A's box is handoff 171, piece B 172.

Status: DONE (analysis only)
Owner: Antigravity (research)
Branch: `docs/169-b-combat06`

## Short answers

1. **What took the 343 HP (measured, exact sum from `info.heroDamage`).**
   72 hits, 343 `hpLost` (349 raw `amount`, with 6 overkill on the two Death
   Defiance triggers at 4 HP):
   - `BloodlessWaveFist` (`BloodlessWaveFistWeapon`): **288 `hpLost`** (294 raw,
     42 hits, **84.0%** of total HP lost).
   - `LavaSplash` (`LavaSplash`): **42 `hpLost`** (26 hits, 12.2%).
   - `BloodlessPitcher` (`BloodlessPitch`): **10 `hpLost`** (1 hit, 2.9%).
   - `LavaTileTriangle02` (`LavaTileTriangle02Weapon`): **2 `hpLost`** (2 hits, 0.6%).
   - `LavaTile` (`LavaTileWeapon`): **1 `hpLost`** (1 hit, 0.3%).
   Two `BloodlessWaveFist` units (ids `1000003` and `1000005`) spawned at
   `t = 33.53 s` and `33.99 s` and survived for the remaining 165 s, finishing
   at `hpFrac = 0.61` and `0.43`.

2. **Why the policy was blind to 30 to 32 of the 42 wave hits (measured).**
   `live096` was the first live session after handoff 162 (`CueView`).
   `CueView` filters enemy attack cues using `cue_box` in
   `agent/env/lightning.py`, which hardcodes the Fury arena inset
   (`CAMERA_HALF_WIDTH = 910.0`, `CAMERA_HALF_HEIGHT = 450.0`). In
   `B_Combat06` (`ZoomFraction = 0.88`), the modelled rendered viewport is
   `2180 x 1228` (half extents `1090 x 614`). Matching each hit against
   `info.probe163` launches:
   - **19 hits (130 `hpLost`, 37.9%)** launched inside the full rendered
     viewport but were **clipped by `cue_box`** (`top`: 12, `left`: 6,
     `bottom`: 1).
   - **13 hits (91 `hpLost`, 26.5%)** launched **outside the full rendered
     viewport**, all off the top edge (`dy = -644` to `-905`). Their waves
     entered the viewport an estimated `0.57` to `1.32 s` (median `1.00 s`)
     before impact.
   - **10 hits (67 `hpLost`, 19.5%)** launched **inside `cue_box`**.
   In offline replay of the 605 actions during the WaveFist phase:
   - With `CueView` on (hero-centred or using `rendered_view`),
     `_wave_lanes` was non-empty on only **156 / 605** actions (25.8%), and
     **30 / 42** hits had no lane in the preceding 20 frames (31 / 42 on the
     last action before the hit).
   - With `CueView` disabled (counterfactual only, forbidden under hard rule 5
     for unseen off-screen launches), `_wave_lanes` was non-empty on
     **419 / 605** actions (69.3%), and **42 / 42** hits had a lane on the
     last action before the hit.

3. **Why the fight lasted 177.9 game seconds instead of ending on the far bank (measured).**
   Across all 605 WaveFist-phase actions in `inputs.jsonl`, the agent sent no
   button on **590 / 605 (97.5%)**, only **6 casts**, **6 dashes**, and
   **3 attacks**. Zagreus never went west of `x = 3824` (vs `2253` and `2699`
   in the two earlier `B_Combat06` visits that had WaveFists and cleared).
   `planner.combat_search` finds the crossing `(4487.5, 6237.5) -> (4219.2, 6103.3)`
   in 3 to 5 slices from eastern poses, yet in replay `no_route` was True on
   **191 / 605** WaveFist-phase actions (168 with both `_island_failures` and
   `_failed_escalations` set) and `CombatApproach.interrupt` ran **316 times**
   across the 801 episode actions (`heuristic.py:2491`: 175,
   `navigation.py:670`: 62, `navigation.py:717`: 51, `navigation.py:712`: 17,
   `heuristic.py:2783`: 11).

4. **One-off or pattern? Pattern across `live096` (measured).**
   In `live084` to `live095` (13 logs, before `CueView`), `BloodlessWaveFist`
   plus `BloodlessWaveFistElite` dealt **479 `hpLost` (70 hits)**, which was
   **6.1%** of **7,792** total Asphodel HP lost. In **`live096` alone** (1 log,
   first session with `CueView`), they dealt **499 `hpLost` (73 hits)**, which
   was **33.9%** of **1,471** total Asphodel HP lost. That hit 5 visits in
   `live096`, not just `B_Combat06`: 43 / 73 hits (298 / 499 `hpLost`) had
   their launch outside `cue_box` (25 inside viewport, 18 outside viewport).

5. **Recommended smallest general fix.**
   No single tiny change fixes everything while keeping hard rule 5 intact.
   Two small, general pieces address the bulk of the loss:
   - **Piece A (largest ceiling, rule-5 compliant via handoff 163's six gates):**
     add `BloodlessWaveFistWeapon` to the visible-shot pipeline once its
     estimated wave arc passes the live check, feeding `_observe_waves` in
     `agent/policy/heuristic.py`. As a smaller immediate step without changing
     rule-5 assumptions, widen `cue_box` on the sides and bottom only in
     `agent/env/lightning.py` (removing the Fury `910 x 450` cap there while
     keeping the top edge conservative, per handoff 162). Side/bottom widening
     alone recovers **7 / 42** hits (**49 `hpLost`**) in `B_Combat06` d17.
   - **Piece B (stops the 165 s stranding loop):** in
     `agent/policy/heuristic.py` and `agent/env/navigation.py`
     (`CombatApproach.move`), avoid treating a transient wave-sidestep
     interruption as a permanent route failure and preserve a certified
     crossing when a wave clears. Upper bound is avoiding most of the fight
     after `t = 59.1 s`, when Zagreus still had `137 / 175` HP and 2 Death
     Defiances (measured); crossing still carries normal combat risk (7 and 28
     `hpLost` from WaveFists in the two cleared `B_Combat06` visits).

## Episode context (measured)

From `runs/*live096/episodes.jsonl` line 49 and `runtime/logs/live096.jsonl`
(frames `63711..67474`, 3,764 `obs` rows, 121 `event` rows):

- Room: `B_Combat06`, depth 17, outcome `dead` at `2026-12-22T23:30:41.058236+00:00`.
- Entry HP: `167 / 175`, 2 Death Defiances (`reviveTotal: 7 -> 9`).
- `damage_dealt`: `1466.0`, `damage_taken`: `343.0` (`heroDamageTotal: 1775 -> 2118`,
  `neutralDamageTotal: 97 -> 142`).
- Kills (non-breakable, non-lava): 3 `BloodlessPitcher` (`id` `1000002` at
  `t = 20.28 s`, `1000001` at `30.61 s`, `1000004` at `41.86 s`), plus 5
  `AsphodelLavaJelly01` spawns. Remaining: `1000003` (`BloodlessWaveFist`,
  `hpFrac 0.61`) and `1000005` (`BloodlessWaveFist`, `hpFrac 0.43`).
- Length: `801` actions, `navigation.paused_steps = 639` (79.8%),
  `navigation.rerouted_steps = 0`, `177.9` game seconds (`3558` combat frames),
  `207.43` wall seconds. `live096` ran at speed `1.0`.
- `obs` did not contain `obs.view` in `live096` (that was added in handoff
  166), so `CueView` used the hero-centred `910 x 450` box at runtime.
- Action frame gaps across the 801 actions: min `2`, median `4`, p90 `8`,
  p99 `21`, max `28` frames (`~0.05 s` per frame). Only 18 gaps were `>= 15`
  frames (`~0.75 s`), and 0 were `>= 30` frames. This death was not caused by
  long decision pauses like handoff 109.

Note on codebase delta: `live096` ran from commit `f134a918` (dirty), before
handoff 167 (`fix/167-house-hud`). Only `167-house-hud` and records changed
between `f134a918` and HEAD (`07486d2`).

## Complete HP-loss timeline (72 hits, 343 `hpLost`)

Times `t_s` are wall seconds since the first `obs` row (`f = 63711`).
`hp_b->a` is `hpAfter + hpLost -> hpAfter`. `mv/bt` and `gap_f` are the last
sent action in `inputs.jsonl` at or before `f` and how many frames earlier it
was sent. For `BloodlessWaveFist` hits, `att_pos` is the matched
`info.probe163` launch owner suffix (`3` = `1000003`, `5` = `1000005`) and
launch coordinate, `dist` is hero-to-launch distance in world units at launch,
and `vis` classifies the launch against `rendered_view(info.camera, hero)` and
`cue_box`: `cue` (inside `cue_box`), `vp_clip` (inside full viewport, clipped
by `cue_box`), `off_vp` (outside full viewport).

| `t_s` | `f` | `hp_b->a` | `lost/amt` | Source | Hero | Attacker @ launch | Dist | `mv/bt` | `gap_f` | `vis` |
| ---: | ---: | --- | ---: | --- | --- | --- | ---: | --- | ---: | --- |
| 15.80 | 64012 | 167->157 | 10/10 | BloodlessPitcher | (4531,6750) | P1@(4142,6873) | 407 | up/[] | 0 | - |
| 42.89 | 64521 | 157->150 | 7/7 | BloodlessWaveFist | (4074,7012) | 3@(3440,6304) | 794 | up_left/[] | 1 | vp_clip |
| 46.24 | 64584 | 150->143 | 7/7 | BloodlessWaveFist | (4041,7128) | 3@(3536,6307) | 794 | up_left/[] | 3 | off_vp |
| 47.03 | 64598 | 143->142 | 1/1 | LavaTileTriangle02 | (4185,7370) | - | - | up_left/[] | 17 | - |
| 47.20 | 64601 | 142->141 | 1/1 | LavaTileTriangle02 | (4185,7385) | - | - | down/[] | 0 | - |
| 52.38 | 64703 | 141->140 | 1/1 | LavaSplash | (4041,6936) | - | - | up_left/[] | 3 | - |
| 54.04 | 64735 | 140->139 | 1/1 | LavaSplash | (4315,6816) | - | - | up_right/[] | 3 | - |
| 58.04 | 64811 | 139->137 | 2/2 | LavaSplash | (4556,6543) | - | - | up/[] | 1 | - |
| 63.27 | 64910 | 137->130 | 7/7 | BloodlessWaveFist | (4515,6248) | 3@(3703,5939) | 900 | up_left/[] | 4 | cue |
| 64.82 | 64936 | 130->123 | 7/7 | BloodlessWaveFist | (4634,6296) | 5@(3974,6869) | 922 | down/[] | 3 | vp_clip |
| 74.53 | 65120 | 123->116 | 7/7 | BloodlessWaveFist | (4193,6690) | 3@(3807,5911) | 931 | down_left/[] | 0 | off_vp |
| 77.26 | 65170 | 116->109 | 7/7 | BloodlessWaveFist | (3950,6751) | 3@(3769,5966) | 908 | left/[] | 5 | off_vp |
| 80.84 | 65238 | 109->102 | 7/7 | BloodlessWaveFist | (3983,6820) | 3@(3868,6067) | 830 | up/[] | 2 | off_vp |
| 81.19 | 65243 | 102->95 | 7/7 | BloodlessWaveFist | (3991,6830) | 5@(3401,6249) | 825 | up/[] | 7 | vp_clip |
| 83.75 | 65290 | 95->88 | 7/7 | BloodlessWaveFist | (3954,6798) | 3@(3893,5975) | 907 | up_left/[] | 1 | off_vp |
| 88.85 | 65387 | 88->81 | 7/7 | BloodlessWaveFist | (4345,6670) | 3@(3830,5918) | 926 | up_left/[] | 2 | off_vp |
| 89.73 | 65402 | 81->79 | 2/2 | LavaSplash | (4491,6942) | - | - | up_left/[] | 17 | - |
| 94.48 | 65491 | 79->72 | 7/7 | BloodlessWaveFist | (3983,6805) | 5@(3485,6351) | 827 | None/[] | 0 | cue |
| 94.90 | 65497 | 72->65 | 7/7 | BloodlessWaveFist | (4083,6903) | 3@(3936,5956) | 848 | up_left/[] | 4 | off_vp |
| 99.86 | 65591 | 65->63 | 2/2 | LavaSplash | (4245,6721) | - | - | down_right/[] | 7 | - |
| 100.08 | 65595 | 63->61 | 2/2 | LavaSplash | (4245,6704) | - | - | up/[] | 2 | - |
| 100.18 | 65596 | 61->54 | 7/7 | BloodlessWaveFist | (4256,6728) | 3@(3903,5954) | 876 | up/[] | 3 | off_vp |
| 107.21 | 65729 | 54->47 | 7/7 | BloodlessWaveFist | (4399,6404) | 5@(3596,6340) | 791 | up_right/[] | 3 | cue |
| 110.75 | 65794 | 47->45 | 2/2 | LavaSplash | (4400,6450) | - | - | up_left/[] | 10 | - |
| 111.76 | 65813 | 45->44 | 1/1 | LavaSplash | (4472,6437) | - | - | down/[] | 0 | - |
| 112.15 | 65820 | 44->43 | 1/1 | LavaSplash | (4378,6460) | - | - | down_right/[] | 1 | - |
| 112.57 | 65828 | 43->41 | 2/2 | LavaSplash | (4410,6442) | - | - | down_right/[] | 1 | - |
| 113.01 | 65836 | 41->34 | 7/7 | BloodlessWaveFist | (4510,6490) | 5@(3476,6308) | 991 | down_left/[] | 1 | vp_clip |
| 113.42 | 65842 | 34->27 | 7/7 | BloodlessWaveFist | (4554,6516) | 3@(3738,5932) | 830 | down_right/[] | 3 | vp_clip |
| 121.58 | 65995 | 27->25 | 2/2 | LavaSplash | (4570,6502) | - | - | up/[] | 0 | - |
| 124.35 | 66047 | 25->18 | 7/7 | BloodlessWaveFist | (4400,6337) | 3@(3782,5898) | 783 | left/[] | 5 | vp_clip |
| 124.59 | 66050 | 18->11 | 7/7 | BloodlessWaveFist | (4499,6397) | 3@(3782,5898) | 783 | left/[] | 8 | vp_clip |
| 127.66 | 66106 | 11->4 | 7/7 | BloodlessWaveFist | (4511,6356) | 3@(3946,5986) | 739 | up_right/[] | 1 | cue |
| 128.50 | 66121 | 4->0 | 4/7 | BloodlessWaveFist | (4691,6423) | 5@(3727,6229) | 777 | left/[] | 3 | cue |
| 131.05 | 66122 | 0->88 | - | Death Defiance 1 | (4691,6423) | - | - | left/[] | 4 | - |
| 132.96 | 66157 | 88->81 | 7/7 | BloodlessWaveFist | (4535,6418) | 3@(3874,5939) | 899 | left/[] | 3 | vp_clip |
| 134.21 | 66179 | 81->74 | 7/7 | BloodlessWaveFist | (4733,6523) | 5@(3702,6261) | 893 | up_left/[] | 3 | cue |
| 134.79 | 66188 | 74->72 | 2/2 | LavaSplash | (4688,6499) | - | - | up_left/[] | 3 | - |
| 136.40 | 66218 | 72->65 | 7/7 | BloodlessWaveFist | (4406,6420) | 3@(3955,5984) | 790 | up_right/[] | 1 | vp_clip |
| 138.81 | 66262 | 65->58 | 7/7 | BloodlessWaveFist | (4438,6298) | 3@(3870,5936) | 677 | None/[] | 0 | cue |
| 139.38 | 66271 | 58->57 | 1/1 | LavaSplash | (4658,6434) | - | - | up_left/[] | 1 | - |
| 139.53 | 66274 | 57->56 | 1/1 | LavaSplash | (4614,6412) | - | - | up_left/[] | 4 | - |
| 139.74 | 66278 | 56->54 | 2/2 | LavaSplash | (4614,6363) | - | - | up/[] | 1 | - |
| 139.90 | 66281 | 54->47 | 7/7 | BloodlessWaveFist | (4593,6300) | 5@(3576,6261) | 856 | up_left/[] | 2 | cue |
| 141.70 | 66313 | 47->40 | 7/7 | BloodlessWaveFist | (4596,6249) | 3@(3797,5905) | 979 | left/[] | 0 | vp_clip |
| 143.57 | 66346 | 40->33 | 7/7 | BloodlessWaveFist | (4548,6296) | 5@(3669,6267) | 982 | down/[] | 0 | vp_clip |
| 152.04 | 66503 | 33->26 | 7/7 | BloodlessWaveFist | (4101,6194) | 5@(3536,6241) | 835 | up_left/['cast'] | 1 | cue |
| 152.74 | 66514 | 26->25 | 1/1 | LavaTile | (4353,6282) | - | - | down/[] | 0 | - |
| 154.86 | 66554 | 25->18 | 7/7 | BloodlessWaveFist | (4357,6368) | 5@(3409,6235) | 1028 | up_left/[] | 1 | vp_clip |
| 155.00 | 66555 | 18->11 | 7/7 | BloodlessWaveFist | (4357,6368) | 5@(3409,6235) | 1028 | up_left/[] | 2 | vp_clip |
| 158.09 | 66611 | 11->4 | 7/7 | BloodlessWaveFist | (4384,6442) | 3@(3847,5932) | 743 | up_left/[] | 13 | vp_clip |
| 161.51 | 66674 | 4->0 | 4/7 | BloodlessWaveFist | (4520,6556) | 3@(3842,5991) | 917 | left/[] | 7 | vp_clip |
| 164.06 | 66675 | 0->88 | - | Death Defiance 2 | (4565,6595) | - | - | left/[] | 8 | - |
| 167.59 | 66740 | 88->81 | 7/7 | BloodlessWaveFist | (4525,6743) | 3@(3927,5994) | 961 | down_left/[] | 2 | off_vp |
| 169.02 | 66767 | 81->79 | 2/2 | LavaSplash | (4433,6809) | - | - | up/[] | 4 | - |
| 169.49 | 66776 | 79->77 | 2/2 | LavaSplash | (4433,6792) | - | - | up/[] | 6 | - |
| 169.54 | 66777 | 77->75 | 2/2 | LavaSplash | (4433,6792) | - | - | up/[] | 7 | - |
| 169.84 | 66783 | 75->74 | 1/1 | LavaSplash | (4433,6792) | - | - | up/[] | 13 | - |
| 170.06 | 66787 | 74->73 | 1/1 | LavaSplash | (4433,6849) | - | - | down/[] | 1 | - |
| 170.93 | 66803 | 73->66 | 7/7 | BloodlessWaveFist | (4414,6905) | 3@(3947,6014) | 918 | up_left/[] | 2 | off_vp |
| 174.94 | 66879 | 66->59 | 7/7 | BloodlessWaveFist | (4445,6889) | 5@(3956,6169) | 894 | up/[] | 8 | off_vp |
| 180.55 | 66984 | 59->52 | 7/7 | BloodlessWaveFist | (4059,6728) | 3@(3700,6152) | 685 | left/[] | 1 | vp_clip |
| 180.84 | 66988 | 52->45 | 7/7 | BloodlessWaveFist | (4137,6853) | 3@(3700,6152) | 685 | left/[] | 5 | vp_clip |
| 181.19 | 66994 | 45->44 | 1/1 | LavaSplash | (4252,7001) | - | - | left/[] | 11 | - |
| 186.93 | 67103 | 44->37 | 7/7 | BloodlessWaveFist | (3883,6783) | 3@(3655,6164) | 648 | down_left/[] | 4 | vp_clip |
| 190.16 | 67162 | 37->30 | 7/7 | BloodlessWaveFist | (4011,6752) | 3@(3595,6198) | 763 | up_right/[] | 4 | off_vp |
| 190.54 | 67166 | 30->23 | 7/7 | BloodlessWaveFist | (4087,6886) | 3@(3595,6198) | 763 | up_right/[] | 8 | off_vp |
| 191.13 | 67177 | 23->22 | 1/1 | LavaSplash | (4240,7107) | - | - | up_right/[] | 19 | - |
| 191.33 | 67181 | 22->21 | 1/1 | LavaSplash | (4248,7118) | - | - | up_right/[] | 23 | - |
| 191.50 | 67184 | 21->19 | 2/2 | LavaSplash | (4248,7118) | - | - | up_left/[] | 1 | - |
| 191.71 | 67188 | 19->17 | 2/2 | LavaSplash | (4231,7110) | - | - | up/[] | 0 | - |
| 191.88 | 67191 | 17->14 | 3/3 | LavaSplash | (4231,7057) | - | - | up/[] | 1 | - |
| 196.98 | 67287 | 14->7 | 7/7 | BloodlessWaveFist | (4405,6401) | 3@(3682,6218) | 892 | left/[] | 1 | cue |
| 198.51 | 67314 | 7->0 | 7/7 | BloodlessWaveFist | (4604,6473) | 5@(3588,6307) | 1000 | left/[] | 4 | vp_clip |

Notes on the table:
- The 4 paired hits with identical `att_pos` (`66047/66050`, `66554/66555`,
  `66984/66988`, `67162/67166`) are 0.14 to 0.38 s apart. They may be either
  a second tick from the same wide wave pushing Zagreus back or a second wave
  matching the same launch in the nearest-trajectory matcher.
- The 14 lava episodes (29 hits, 45 `hpLost`) split at a 1.5 s window after a
  WaveFist hit into:
  - **8 episodes, 19 hits, 29 `hpLost`** starting `0.35` to `1.43 s` after a
    WaveFist hit (inference: likely WaveFist knockback into magma, including
    `t = 152.74 s` right after crossing west at `f = 66494`, `t = 169.02 s`
    for 8 `hpLost`, and `t = 191.13 s` for 9 `hpLost`).
  - **6 episodes, 10 hits, 16 `hpLost`** starting `3.54` to `11.80 s` after
    the last WaveFist hit (movement/escaping near magma).
- The 1 `BloodlessPitcher` hit at `t = 15.80 s` occurred while `P1` was 407 u
  away, before the WaveFists spawned.

## Avoidability from on-screen information (`d.obs` only)

Measured facts:
- In `live096`, `obs.enemies` contained both WaveFists on `2,966` (`1000003`)
  and `2,957` (`1000005`) frames, with `los = True` on all of them and
  `windup = Enemy_BloodlessWaveAttacks_Start` on `1,435` frames.
- Using `rendered_view(info.camera, hero)` (half extents `1090 x 614`), of the
  94 unique `BloodlessWaveFistWeapon` launches in `info.probe163`:
  - `62` launched inside the full viewport (`32` outside).
  - `33` launched inside `cue_box` (`61` outside).
- Of the 42 hits (288 `hpLost`):
  - **19 hits (130 `hpLost`)** launched inside the full viewport, clipped by
    `cue_box`'s Fury inset (`top`: 12, `left`: 6, `bottom`: 1). Side/bottom
    launches were `dx = -915` to `-1014` (`left`) and `dy = +553` (`bottom`).
    Top launches were `dy = -475` to `-593`.
  - **13 hits (91 `hpLost`)** launched outside the full viewport (`dy = -644`
    to `-905`, all off the top). Approximate time from when the moving wave
    entered the viewport until impact: min `0.57 s`, p10 `0.72 s`, median
    `1.00 s`, max `1.32 s`.
  - **10 hits (67 `hpLost`)** launched inside `cue_box`.
- Visual check on `clips/room_0067.mp4` (4 sampled frames, aligned only
  approximately by the visible HUD HP bar because clip wall time lagged the
  log by roughly 1 to 4 s): the WaveFist body is cropped at the top edge when
  near `dy = -485`, whereas the bright magenta wave arc is plainly visible in
  the frame well before reaching Zagreus even on a frame corresponding to an
  `off_vp` top launch (`123/175` HP).
- For the 10 `in_cue_box` hits (67 `hpLost`), replay showed `_wave_sidestep`
  did see lanes before 4 of the inspected hits (`f = 64906`, `65726`, `66118`,
  `66262`), had `_protective_dash_ready = True` and `_previous_button = 0`,
  yet returned `None` (no dry walk or dash cleared the lane inside the
  available time on the eastern island).

Inference (labelled):
- All 19 `vp_clip` hits (130 `hpLost`) and all 13 `off_vp` hits (91 `hpLost`)
  gave a human player enough visible warning via either the caster (`vp_clip`)
  or the magenta wave arc in flight (`0.57` to `1.32 s` lead for `off_vp`).
  The policy could not react because `_observe_waves` (`agent/policy/heuristic.py:4855`)
  only builds lanes from `enemy.firedAgo`, which `CueView` strips outside
  `cue_box`.
- The 10 `in_cue_box` hits (67 `hpLost`) were not caused by `CueView`; they
  reflect a tight island with limited dry escape vectors, decision cadence up
  to `0.63 s` (`f = 64906`), and Zagreus never crossing off the eastern
  island.

## Why Zagreus stayed on the eastern island (measured)

- `B_Combat06` has a diagonal magma channel separating the eastern island
  (where Zagreus spawned via `(6175, 7931)` and fought at `x = 3824..4733`)
  from the north-west island (where both WaveFists stood around
  `x = 3210..3956, y = 5862..6450`).
- Direct `grid.combat_search` tests with empty dynamic zones find the same
  crossing leg `(4487.5, 6237.5) -> (4219.2, 6103.3)` in 3 to 5 slices from
  all tested eastern poses (`(4438, 6298)`, `(4525, 6743)`, `(4074, 7012)`).
- Zagreus entered within `150` units of `(4487.5, 6237.5)` on **52** action
  frames, but only dashed across once: at `f = 66494` (`t = 151.54 s`, from
  `(4345.6, 6316.8)`, `d_tk = 162.6`, `up_left` dash to `(4077.3, 6182.6)`).
  One cast later (`f = 66503`, `t = 152.04 s`), WaveFist `1000005` knocked him
  back into magma at `(4353, 6282)`.
- Two checked nearby frames (`f = 65762` at `d_tk = 42.6` and `f = 65768` at
  `d_tk = 63.0`) had `launch_ok = []` for `LavaView.dash_clear` and landing
  span, so proximity alone did not guarantee a launch pose.
- Replay counts across the 801 episode actions:
  - `reflex_movement = True`: `664 / 801` (live `paused_steps = 639 / 801`).
  - `ca.interrupt` callers: `heuristic.py:2491` (`175`), `navigation.py:670`
    (`62`), `navigation.py:717` (`51`), `navigation.py:712` (`17`),
    `heuristic.py:2783` (`11`).
  - WaveFist phase (605 actions): `no_route = True` on `191` (`168` had both
    `_island_failures` and `_failed_escalations` set; `15` only
    `_failed_escalations`; `8` only `_island_failures`).
  - `_island_search_slices` ended at `226` (below the visit cap `1024`),
    `_island_hold_counts` hit `64` on both WaveFists, and
    `_escalation_spent` was `7` (`1000003`) and `6` (`1000005`).
  - Live dashes during the 165 s WaveFist phase: `6` total (`f = 64678`,
    `64704`, `64736`, `66125`, `66494`, `67008`).

## Comparison with earlier `B_Combat06` visits and other rooms (measured)

### All 8 `B_Combat06` visits in `live084` to `live096`

| Session | Ep | Depth | Outcome | `hpLost` | `wf_hp` (hits) | `combat_f` | `paused/steps` | Hero `x` range |
| --- | ---: | ---: | --- | ---: | ---: | ---: | --- | --- |
| live087 | 15 | 21 | dead | 15 | 0 (0) | 217 | 31/63 | 2253..4126 |
| live087 | 30 | 18 | cleared | 23 | 7 (1) | 883 | 135/374 | 2253..5865 |
| live089 | 31 | 19 | cleared | 50 | 0 (0) | 862 | 165/377 | 2708..6318 |
| live089 | 51 | 21 | cleared | 134 | 0 (0) | 807 | 176/276 | 2253..5865 |
| live089 | 66 | 18 | cleared | 73 | 0 (0) | 1183 | 211/492 | 2253..5864 |
| live093 | 29 | 18 | cleared | 77 | 0 (0) | 634 | 62/267 | 2253..6596 |
| live096 | 31 | 19 | cleared | 82 | 28 (4) | 1336 | 193/349 | 2699..6318 |
| **live096** | **49** | **17** | **dead** | **343** | **288 (42)** | **3558** | **639/801** | **3824..6318** |

`live096` ep 49 is the only `B_Combat06` visit where Zagreus stayed east of
`x = 3824` and the only one with `combat_f > 1400`. The two other visits with
WaveFists (`live087` ep 30 with 2 `BloodlessWaveFist`, `live096` ep 31 with 1
`BloodlessWaveFistElite`) both crossed onto the western island and finished
with `wf_last_hpfrac` of `0 / 0.05` and `0.23`.

### `BloodlessWaveFist` + `BloodlessWaveFistElite` across `live084` to `live096`

| Period | `CueView` (162) | Asphodel `hpLost` | WaveFist+Elite `hpLost` | Share | Hits |
| --- | --- | ---: | ---: | ---: | ---: |
| `live084` to `live095` (13 logs) | Off | 7,792 | 479 | 6.1% | 70 |
| `live096` (1 log) | On | 1,471 | 499 | 33.9% | 73 |

By launch visibility across all 5 WaveFist visits in `live096` (using
`info.probe163` and `rendered_view`):

| Room | Depth | `in_cue_box` hits (`hpLost`) | `in_vp_clipped` hits (`hpLost`) | `outside_vp` hits (`hpLost`) |
| --- | ---: | ---: | ---: | ---: |
| `B_Combat06` | 17 | 10 (67) | 19 (130) | 13 (91) |
| `B_Combat06` | 19 | 1 (7) | 1 (7) | 2 (14) |
| `B_Combat10` | 18 | 8 (56) | 1 (7) | 1 (7) |
| `B_Combat21` | 22 | 9 (57) | 2 (14) | 2 (14) |
| `B_Wrapping01` | 21 | 2 (14) | 2 (14) | 0 (0) |
| **Total** | | **30 (201)** | **25 (172)** | **18 (126)** |

Note that `live096` is one session (small sample). The jump from `6.1%` to
`33.9%` coincides with turning on `CueView` (handoff 162), and the per-launch
measurement confirms `43 / 73` hits (`298 / 499` `hpLost`) were hidden by
`CueView`, so the mechanism is directly measured rather than mere correlation.

## Recommended fix (smallest general changes)

1. **Primary (addresses the 25 `vp_clip` + 18 `off_vp` = 43 hits / 298 `hpLost`
   in `live096`, and 32 hits / 221 `hpLost` in `B_Combat06` d17):**
   - **Rule-5-clean visible-shot path:** handoff 163 measured
     `BloodlessWaveFistWeapon` at median error `87 u` (`p90 = 200 u`, `44%`
     within 80 u, control `0%`) because of its wide wave hitbox, so it does
     not yet pass the point-distance check used for Witch, Spreader, Dracon,
     Gorgon and Hydra darts. Add oriented wave-arc hitbox scoring to the
     shot-check; once `BloodlessWaveFistWeapon` passes all six gates of
     handoff 163, feed those visible-shot estimates into `_observe_waves`
     (`agent/policy/heuristic.py:4855`).
   - **Smallest immediate sub-fix (no rule-5 change):** in
     `agent/env/lightning.py:89` (`cue_box`), stop capping the side and bottom
     edges at the Fury arena constants (`CAMERA_HALF_WIDTH = 910.0`,
     `CAMERA_HALF_HEIGHT = 450.0`) when `obs.view` is present, keeping only
     the conservative top edge that handoff 162 measured for cropped sprites.
     Upper bound in `B_Combat06` d17: **7 hits (49 `hpLost`)** directly
     (`left`: 6, `bottom`: 1), not counting downstream benefits from earlier
     dodging. (Side/bottom split was not separately measured for the other 4
     `live096` rooms.)

2. **Secondary (addresses the 165 s island stranding and 10 `in_cue_box` hits):**
   - In `agent/policy/heuristic.py` (`act` / `_wave_sidestep`) and
     `agent/env/navigation.py` (`CombatApproach.move`), do not treat a
     transient wave-sidestep interruption as invalidating the whole island
     crossing plan, and re-verify why `_failed_escalations` locked in
     `no_route` on `168` actions after both WaveFists moved within range of
     the certified `(4487.5, 6237.5) -> (4219.2, 6103.3)` crossing.
   - Upper bound: avoids up to the remainder of the fight after the first
     crossing window (`t = 59.1 s`, when HP was `137 / 175` with 2 Death
     Defiances left). Actual saving would be smaller because melee fighting on
     the western island still incurs combat damage (7 and 28 `hpLost` in the
     two cleared `B_Combat06` WaveFist visits).

## Uncertainties

- **Sample size:** `live096` is the only session run with `CueView` (handoff
  162) enabled, and `B_Combat06` has only 8 visits across `live084` to
  `live096` (3 with WaveFists).
- **Clip alignment:** the 4 extracted frames from `clips/room_0067.mp4` were
  aligned from wall timestamps; visible HUD HP showed roughly 1 to 4 s drift.
  The frames confirm the bright magenta wave arc and top-edge cropping
  qualitatively, not frame-exact launch timing.
- **Launch matching:** `BloodlessWaveFistWeapon` hits were matched to the
  closest `info.probe163` trajectory (median error `107 u`, max `178 u`,
  consistent with the wide wave hitbox and handoff 163's `87 u / 200 u`
  measurements). Four close pairs (`0.14` to `0.38 s` apart) matched the same
  launch.
- **Replay vs live:** `live096` had no `obs.view`; the replay used the worktree
  HEAD (`07486d2`, only `167-house-hud` ahead of `f134a918`). Replay gave
  `664 / 801` `reflex_movement` vs live `639 / 801` `paused_steps`.
- **Lava attribution:** classifying lava episodes as knockback (`<= 1.5 s`
  after a WaveFist hit) vs non-knockback is an inference from timing, not a
  direct engine flag.
- **Effect of `CueView` fix on crossing:** in the `no_cueview` counterfactual
  replay, `no_route` rose from `191` to `261` actions because more wave
  sidesteps interrupted `CombatApproach`. Fixing wave visibility without fixing
  Piece B may reduce per-wave hits while still leaving the hero stranded on
  `B_Combat06`'s eastern island.

## Commands run

Scripts live in ignored `runtime/analysis/169/`:
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/extract_live096.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/timeline_v2.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/deep_v2.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/wave_visibility_and_approach.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/replay_v2.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/trace_approach_v2.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/inspect_map_and_legs.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/ablate_v2.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/compare_bc06.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/check_why_stuck_and_cue_inset.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/why_no_crossing_v2.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/pattern_across_sessions.py`
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python runtime/analysis/169/live096_all_wf.py`
- OpenCV frame check via `nice -n 19 /opt/miniconda3/envs/sdv/bin/python` (4 frames from `clips/room_0067.mp4`, saved under ignored `runtime/analysis/169/`).

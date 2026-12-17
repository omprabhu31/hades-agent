# 117: Asphodel bomb throwers
Status: OPEN
Owner: Antigravity
## Goal
Cut the health lost to Grenadiers and Pitchers in Asphodel.
## Context
- live078 and live078b (bridge logs `runtime/logs/live078*.jsonl`, 13 Asphodel room visits): 706 health lost, Grenadiers 223, Pitchers 104. Counting script: `runtime/analysis/112/live.py` in the main checkout. live076 and live075 have more visits.
- Earlier analysis and telegraph work: handoffs 109 and 110, `runtime/analysis/asphodel2/report.md`, `docs/knowledge/`. Lava limits where the hero can go: handoffs 103, 108, 112. The policy is `agent/policy/heuristic.py`.
## Work
1. For every Grenadier and Pitcher hit in those logs: what was drawn before it (throw pose, landing marker, fuse), how long it was visible, whether `obs` carries it, what the hero did.
2. Implement the one or two changes with the best evidence: stepping out of the drawn landing area, or killing the throwers sooner. Never trade a bomb hit for lava.
3. Replay over the recorded Asphodel rooms, and confirm Tartarus decisions do not change unless you intend it.
## Scope
`agent/policy/heuristic.py`, related `agent/policy/` and `agent/env/` files, tests, this handoff. Task 116 edits the Fury code in the same file: keep changes to your own code paths. No mod changes; if a visible cue is missing from obs, describe it.
## Acceptance criteria
Report per-hit counts, the fixes with replay evidence, and what only a live run can show. New tests fail on the old code.

## Hard rules
- A live game batch is running on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and no full pytest suite: run only the test files your change touches, plus pyflakes. The lead runs the full suite between batches. Stream the large logs (`runtime/logs/*.jsonl`, up to 2.4 GB) line by line.
- Never launch, focus, stop or send input to the game, never touch saves, never install or uninstall the mod, never write to `runtime/STOP`.
- Visible information only (AGENTS.md rule 5): the policy and macros read obs, never `info`. The mod is read-only and exports only what is drawn on screen; anything else is for measurement only. No change to gameplay, RNG or difficulty.
- Work in your own worktree and branch. Git-ignored data (`runs/`, `runtime/`, `backups/`) is only in the main checkout (first entry of `git worktree list`); read it there, and write analysis output only under its `runtime/analysis/NNN/`. Planner maps are in the main checkout's `runtime/` too: symlink what a replay needs, and never commit the symlink.
- Public repo: never commit clips, logs, frames, saves or game files; quote game scripts only as short cited excerpts. No absolute home paths or personal details in committed files.
- Do not touch `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents. Commit on your branch only; do not push or merge.
- British English, no em-dashes. Every number traces to a command you ran; label inference; report negative results. Commit trailer: your own tool's attribution is fine.

## Report
Status: READY FOR REVIEW on `fix/117-bombs`. No mod or game files changed.

### 1. Per-hit analysis (visible cues, `obs` coverage, hero behaviour)
Streamed `live078` and `live078b` (13 Asphodel visits, 32 hits, 327 HP: Grenadiers 223 HP / 21 hits, Pitchers 104 HP / 11 hits), plus `live076` (7 hits, 76 HP) and `live075` (19 hits, 184 HP) via `runtime/analysis/117/analyze_bombs.py`, `deep_dive.py`, `room_context.py`, and `pitch_and_lob_stats.py` in the main checkout:

| Source (`live078` + `live078b`) | Hits | HP | Drawn before hit & visibility | Carried in `obs`? | What the hero did |
| --- | ---: | ---: | --- | --- | --- |
| `BloodlessGrenadierCluster` | 10 | 99 | `Enemy_BloodlessGrenadierIdle` (0.5 s) then 3 bombs 120 deg apart (`Speed=1200, Gravity=10000`, `GrenadierShadow` + `Projectile_BloodlessGrenadierActivate`, 0.3 s fuse); detonated 0.74-0.89 s after fire | Idle windup filtered out (`AgentBridge.lua`); `firedAgo` + `angle` + pos carried; no projectile/shadow rows | 10/14 volleys hit. Hero dashed outside the modelled 280-unit circle (`clearance >= 1`) then walked back to 257-462 ellipse distance before detonation |
| `BloodlessGrenadierDeathDrop` | 5 | 60 | `OnDeathWeapon` (`Enemies.sjson:884`); no throw pose; shadow + touchdown graphic for 0.62-0.63 s (`DamageRadius=280`, `y_scale=0.58`) | Unit drops from `obs["enemies"]` on death; dropped bomb/shadow not in `obs` | 5/14 drops hit. Policy tracked death lobs only for `_DIVE_UNITS`; hero stood on corpse (`disp <= 29` in last 0.25 s) |
| `BloodlessGrenadierRangedElite` | 6 | 64 | `Enemy_BloodlessGrenadierAttack_Charge` drawn 0.22-0.28 s, then `GrenadierShadow` + 0.3 s fuse; hit at 1.08-1.16 s after fire | Charge pose (`_LOB_CHARGE`) + `firedAgo` carried; shadow/touchdown graphic omitted | 6/52 lobs hit. 3 missed `_lob_zones` because decision gaps put `firedAgo` at 0.27-0.40 s (`> 0.15`); others walked slowly (`57-80` units in 1.0 s) when `distance > attack_range` prevented dashing |
| `BloodlessPitch` / `BloodlessPitchCurve` | 7 | 64 | `Enemy_BloodlessPitcherAttack_Charge` drawn 0.43-0.47 s (2.48 s on one staggered unit); rolling green projectile + `SlingShotShadow` + 1.4 s fuse flash; hit 0.01-0.73 s after fire (`0.09-1.02` s in `live075`) | Charge pose + `firedAgo` + release `angle` carried (`AITrackTargetDuringCharge=false`, snaps 0-9 deg at fire); projectile/flash omitted | 7/15 shots hit (`6/9` straight `BloodlessPitch`). Zero Pitcher logic in policy; hero walked into or stood along the firing line (`lat <= 21` on all 10 `BloodlessPitch` hits, `<= 48` on all 7 `BloodlessPitchCurve` hits across `live075`-`078b`) |
| `BloodlessPitcherDeathLob` | 4 | 40 | `OnDeathWeapon` (`Enemies.sjson:957`); no throw pose; vertical lob (`DamageRadius=200`, `y_scale=0.58`); hit 0.87-0.91 s after death | Unit drops from `obs["enemies"]` on death; lob/shadow not in `obs` | 4/10 lobs hit. Untracked in `_asphodel_threats`; hero stood still on corpse after kill |

Target priority negative result: across the 6 rooms with Grenadier/Pitcher damage in `live078`+`live078b`, Grenadiers/Pitchers coexisted with other enemy types on only 455 of 8,234 combat frames (5.5%), and 199 of the 327 HP occurred in rooms containing only Grenadiers and Pitchers. Changing kill priority has negligible leverage compared to dodging the drawn landings and Pitcher shots.

### 2. Changes (`agent/policy/heuristic.py`, scoped to Asphodel `B_*`)
All changes sit in `_asphodel_threats`, `_ranged_threats`, and `_evade_ranged`, scoped to `B_*` rooms so Tartarus (including `A_MiniBoss01` `BloodlessGrenadierElite`) and Fury code paths are untouched:
1. **Death drops and death lobs (`_asphodel_threats`)**: extend death-bomb source tracking to `_BOMBERS` (`_DEATH_DROP_RADIUS = 310.0`, `_DEATH_DROP_WINDOW = 0.85`) and `_PITCHER_UNITS` (`_DEATH_LOB_RADIUS = 240.0`, `_DEATH_LOB_WINDOW = 0.95`) when unarmoured (`armorFrac is None` and `hpFrac <= 0.70`, covering `live078b` `0.26` and `live076` `0.44` last-frame HP; 0 non-death disappearances across 26 deaths in `live076`-`078b`). Enable certified dash priority during the first 0.25 s if still deep inside the blast.
2. **Cluster & Ranged Lob fixes (`_ranged_threats`, `_evade_ranged`)**: in `B_*`, widen `_ASPHODEL_CLUSTER_CLEARANCE` from `280.0` to `425.0` (covering the ~144-unit outward lob flight plus `280` `DamageRadius`) with `_ASPHODEL_CLUSTER_WINDOW = 0.95` s; accept Bomber `firedAgo` resets across decision gaps (`<= max(0.45, dt + _FRAME_SECONDS)`) using `_hero_trail` to interpolate hero position at launch; allow certified dashes out of `_lob_zones` when decision cadence is slow (`_decision_seconds > 0.15`) or still deep inside after 0.30 s; enforce `guarded_escape` (`LavaView.walk_clear`, `landing_clear`, `escape_zones`) for all `B_*` ranged threats; in `dash_score` under `guarded_escape`, exempt already-occupied circular/elliptical zones (`gap < 1 and not zone.normals`) from the 0.75-dash-fraction gate so dashes out of 310-425 radius blasts are not rejected when `225 < radius`.
3. **Burn-Flinger dodge (`_asphodel_threats`)**: treat late `Enemy_BloodlessPitcherAttack_Charge` (`ago >= 0.20`, or `<= 400` and `ago >= 0.12`) as a `_PITCHER_CHARGE_CLEARANCE = 95.0` corridor along the current bearing so the hero keeps sidestepping through release; on `firedAgo` reset, track a `_PITCHER_LANE_WIDTH = 65.0` corridor along `enemy["angle"]` for `_PITCHER_FLIGHT = 0.90` s, with certified dash priority inside `600` units during the first `0.25` s.

### 3. Verification (commands and results)
- **Baseline vs candidate full replay** (`replay_eval.py` against `35f939e`, then `compare_replay.py` and `closed_loop_hits.py` under `nice -n 19` with symlinked main-checkout `runtime/` maps):
  - **Tartarus**: `0 / 10,740` (`live078`), `0 / 21,270` (`live078b`), `0 / 21,631` (`live076`) changed.
  - **Fury / Asphodel_MB / Other**: `0` changed across all three sessions (`19,205` Fury, `962` Asphodel_MB, `2,653` Other decisions).
  - **Asphodel decisions changed**: `257 / 5,489` (`live078`), `288 / 2,681` (`live078b`), `53 / 3,947` (`live076`).
  - **Single-step `LavaView` safety** (`lava_hit` / `pit_hit` `main -> fix`): `live078` `22->23` / `29->29` (the single diff at `f=30315` had `in_lava_now=True` and walked dry instead of dashing across the new Pitcher lane), `live078b` `23->22` / `32->31`, `live076` `40->40` / `27->28` (at `f=36674`, `ranged_n=0`, `main` had `lava_hit=True`). Zero unforced lava/pit steps added.
  - **Asphodel CPU p99 (`main -> fix`)**: `8.10 -> 7.72 ms` (`live078`), `15.68 -> 17.24 ms` (`live078b`), `53.92 -> 56.84 ms` (`live076`).
  - **Asphodel 180-deg reversals (`main -> fix`)**: `6 -> 12` (`live078`), `11 -> 12` (`live078b`), `10 -> 10` (`live076`).
  - **Closed-loop hit-window counterfactual (`closed_loop_hits.py`, inferred projection with fixed 540 u/s walk / 300 u dash)**: `live078` avoids `71 / 98` HP (`lava=0, pit=0`); `live078b` avoids `166 / 229` HP (note `f=22288`/`22289` showed `lava=True` under the 120-frame pre-warm harness, and `0` lava hits with `AVOIDED` when warmed from room entry); `live076` avoids `72 / 76` HP (`lava=0, pit=0`). Total: `309 / 403` HP (`76.7%`) projected avoided.
- **New & touched tests**:
  - `HADES_TEST_RUNTIME=<main>/runtime nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_asphodel_bombs.py` -> **10 passed in 0.25 s** on `fix/117-bombs`; **9 failed, 1 passed** on `35f939e` (the 1 pass is the negative Tartarus/armour guard).
  - `HADES_TEST_RUNTIME=<main>/runtime nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_asphodel_bombs.py tests/test_bc05_hazards.py tests/test_asphodel_telegraphs.py tests/test_policy_heuristic.py tests/test_spawn_circles.py` -> **338 passed in 10.20 s**.
  - `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` -> both clean.

### 4. Open issues & what only a live run can show
- Full `pytest` suite was not run here per hard rule (pending between-batch run by lead).
- `BloodlessPitchCurve` homing bend and `BloodlessGrenadierCluster` exact 3-lobe impact offsets are approximated (`65`-unit lane and `425`-unit clearance); only a live batch measures actual HP reduction, whether `425` clearance delays re-entry slightly on tight lava islands, and whether `BloodlessPitchCurve` needs a wider cone at long range (`> 600` units).
- Slow Asphodel decision gaps (`0.25-0.88` s) still limit walking escapes when dashes are on cooldown or blocked by lava (`live078 f=30101`, `live078b f=18352`).

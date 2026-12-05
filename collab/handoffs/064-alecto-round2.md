# 064: Alecto, round 2: find what still kills the agent and avoid it
Status: DONE (merged; Grok and Antigravity signed off fe9c2d6; live check pending)
Owner: Codex

## Goal
Win the Alecto fight (A_Boss02, `Harpy2`) at Heat 0 more often. After task 058 the heuristic survives longer but is 0 of 5. Find from the post-058 fights what deals the damage now, and change the heuristic so those hits are avoided, using visible information only.

## Evidence (all heuristic, speed 1.0, after 058 merged)
`runs/*/episodes.jsonl` (main checkout, git-ignored):
- heuristic-live058b (`runs/20261205T065224Z-heuristic-live058b/`): episodes 35, 58, 82, all `dead`; damage taken 193, 172, 209; damage dealt 3188, 4805, 4329 (Alecto has 4600 HP, so at least two fights came close); reflex (`navigation.paused_steps`) 278/593, 247/586, 357/670.
- heuristic-live059 (`runs/20261205T095423Z-heuristic-live059/`): episodes 75, 87, both `dead`; taken 119, 139; dealt 2270, 1285; reflex 185/434, 156/326.
- Bridge observation logs: `runtime/logs/session058.jsonl` (live058b) and `runtime/logs/session059.jsonl` (each line is a prefix then JSON with `t`, `k`, `f`, `d.obs`; `d.info` is the hidden ledger, e.g. `heroDamage` rows with the weapon that hit). Run logs `runtime/logs/heuristic-live058b.txt`, `heuristic-live059.txt`. Clips per room under each run's `clips/` (`clips.jsonl` maps episode to clip).
- 058's cause table (`collab/handoffs/058-fury-fights.md`, Report) is the pre-058 baseline: rage blast 473, chase lightning 324, homing saw 205, lunge 126, whip arc 118 raw damage.
The lead gives the absolute path of the main checkout in the task message.

## Context
- 058 (merged) added point-blank spacing, wider spacing after the rage-start pose, whip-arc, saw-lane and lunge guards using Harpy2's 0.65 wait multiplier. Its lightning step-off is dormant: the warning export (task 050) is log-only `info.groundWarnings` until a live check passes, so the policy may not read it (rule 5). Chase lightning that is drawn on screen as a decal is visible in principle, but the policy must not use the 050 rows until the lead moves them into `obs`; say how much damage this costs instead.
- 059, 061 and 062 (Doomstone, island search, timed bank pulses) merged into the same files since; keep their behaviour and tests.
- `HADES` game scripts (`WeaponData.lua`, `EnemyData.lua`, `EnemyAI.lua`, `EnemyWeapons.sjson`, `EnemyProjectiles.sjson`) may be read to learn what a visible cue means and its timing; quote only short cited excerpts.

## Hard rules (repeat)
- Policy input is visible information only (AGENTS.md rule 5). `d.info` (hit ledger, shot ledger, groundWarnings) is for analysis and offline scoring only, never policy input.
- Do not touch `mod/`, saves or the game. Do not launch Hades or send input.
- No absolute home paths in committed files. Keep every earlier reviewed Meg, Tisiphone, Doomstone, lava, pit, trap, fuse and 059-062 behaviour and test.

## Scope
May edit: `agent/policy/heuristic.py`, `agent/policy/unstick.py`, tests under `tests/`, `docs/knowledge/enemies_bosses.md` (Alecto notes). Must not touch: `mod/`, `agent/learn/`, `agent/macro/`, `agent/env/combat.py`, `agent/input/`, `scripts/`, saves, the game, `runtime/` and `runs/` (read only).

## Task
1. For the five fights, attribute every hero damage row to its source (weapon/projectile), with what the hero was doing and which visible cue preceded it. Table of causes with counts and raw damage, compared with 058's baseline. Also: how often the hero was attacking versus dodging, and Alecto's HP fraction at death (the two close fights: what finally killed the hero).
2. Fix the top avoidable causes in the general Fury mechanism. If the top cause is chase lightning, quantify it and propose (do not implement) what a visible-decal response would need.
3. Offline tests from recorded frames for each new response, plus a replay of the five fights that reports damage-exposed decisions and attack presses before and after (state that a fixed-position replay does not model hits or kills).

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes, also with `HADES_TEST_RUNTIME` set to the main checkout's runtime; `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` are clean.
- Commit on branch `fix/064-alecto-round2` only. Fill in the Report below.

## Report
Audited the five `A_Boss02` visits by joining bridge frames to the live
`inputs.jsonl` records by frame and wall time. Counted each new
`heroDamage` row, retaining multiplicity for identical rows, through the
first dead frame. Raw damage includes overkill and can differ from the
episode's sampled HP losses.

| Cause (logged weapon) | Post-058 hit rows | Post-058 raw damage (5 fights) | Pre-058 raw damage (8 fights) |
| --- | ---: | ---: | ---: |
| Rage blast (`HarpyBuildRageBlast`) | 93 | 372 | 473 |
| Chase lightning (`HarpyLightningChase`, `HarpyLightningChaseRage`) | 18 + 17 | 162 + 153 = 315 | 324 |
| Homing saw (`HarpyWhipShot`, `HarpyWhipShotRage`) | 7 + 10 | 49 + 70 = 119 | 205 |
| Lunge (`HarpyLungeAlecto`) | 2 | 26 | 126 |
| Whip arc (`HarpyWhipArc`) | 0 | 0 | 118 |
| Spike plate (`SpikeTrapWeapon`) | 3 | 15 | 150 |
| Lout (`PunchingBagUnitWeapon`) | 3 | 24 | See combined 41 below |
| Rage whip follow-up (`HarpyWhipRageBeam`) | 1 | 4 | See combined 41 below |

The 058 table groups louts and rage follow-up beams (41 raw) and counts
damage frames. The post-058 counts above are individual hit rows. Average
raw rage damage was 59.1 per fight before and 74.4 after 058. Chase
lightning rose from 40.5 to 63 per fight. These fights differ in duration,
boons and policy mix, so the averages describe each sample.

| Session / episode | Live decisions | Sword / cast / dash presses | Reflex decisions | Alecto HP fraction at death | Final hit and prior input |
| --- | ---: | ---: | ---: | ---: | --- |
| 058 / 35 | 593 | 52 / 17 / 23 | 278 | 0.35 | 47585 enraged chase, after a stationary sword press at 47583 and two saw hits from 23 HP |
| 058 / 58 | 586 | 55 / 15 / 23 | 247 | 0.01 | 83073 enraged chase while moving left. A spike at 83057 left 3 HP, after seven enraged saw hits since the last stand |
| 058 / 82 | 670 | 56 / 22 / 31 | 357 | 0.15 | 110569 enraged chase while moving left, after the enraged saw at 110559 and 110568 brought HP from 23 to 9 |
| 059 / 75 | 434 | 38 / 24 / 17 | 185 | 0.55 | 80858 ordinary chase, following an upward cast at 80856 with 1 HP |
| 059 / 87 | 326 | 18 / 9 / 11 | 156 | 0.74 | 97129 enraged chase while moving up-left, third consecutive strike from 26 HP |

The boss bar shows the close finishes more directly than total damage
dealt, which includes adds. Reflex counts denote navigation pauses and can
overlap with a sword press. Dash presses count the input itself.

The per-row audit in `tests/offline_alecto_replay.py` prints the hit,
preceding recorded movement and buttons, displacement, and the nearest
matching cue in a bounded preceding window. A preceding cue gives context
and can refer to an earlier attack of the same type. Examples:

- Rage blast. The pose was sampled seven times in the full bridge traces
  and three times by the live policy. In session058, the pose at 109299
  preceded the two hits at 109329. The prior decision turned towards
  Alecto at 109327. In session059, seven spokes hit at 80310 after a
  sword press and up-left movement at 80308, with no matching pose in the
  preceding 70 bridge frames. At 96577, five hit while the hero already
  tried to move away at point-blank range.
- Chase lightning. A matching 050 decal ledger row overlapped the hero
  in the preceding 20 bridge frames for 18 ordinary hits and zero
  enraged hits. The 35 hits cost 315 raw damage (36% of the 875 total).
  The fatal enraged strikes in the closest two fights had no matched
  decal row. The proposed response needs verified on-screen centres
  and ages for both variants, coverage of simultaneous circles and
  short-axis exits vetted for traps and terrain.
- Homing saw. At 82869 and 82919–82964, the last sampled charge was
  82829. The hero walked, coasted after stationary inputs and pressed
  the sword during the sequence. Even the shortest hit delay in these
  traces exceeds the 0.65 s fast charge in terms of time since the
  latest sampled pose began. At 110425 the diagnostic shot was already
  0.66 s old. At 110559 and 110568 the shot was 1.42 and 1.90 s old.
  The launch pose cannot locate a returning saw. The existing departure
  guard remains useful during the charge.
- Other hits. 96632 followed a stationary sword press and the lunge
  charge at 96619. At 110159 no matching lunge pose was sampled within
  the preceding 20 bridge frames. The whip follow-up at 82891 came
  after a brief standstill and the arc pose at 82882. Nearby spike
  plates and louts are reported on each of their six hit rows.

The policy holds the existing 235-unit escape zone for 3.4 s from
`AlectoRageBuild_Start`, covering five bursts 0.75 s apart plus time for
the final spokes to leave the zone. Within that zone on a known rage
build, or within 95 units during ordinary point-blank escape, it releases
a sword attack or special if it has an escape heading. The 95-unit cutoff
targets the overlap cluster seen in the logs while preserving the
existing 120-unit movement guard. The guard naturally applies to the
wrapped heuristic because it already marks its checked escape as reflex
movement. The two new recorded-frame tests cover a later volley, expiry,
and switching from a sword press to walking when the pose was missed.

### Fixed-position replay

Replay the exact recorded decision frames with the wrapped heuristic and
the room map. Both policies receive the same `obs` and elapsed frames.
The hit ledger labels the decision interval for scoring only. “Hit
interval stationary/swing” counts intervals with a logged hit whose
action is stationary or presses sword/special. “Close rage without
escape” restricts to rage-hit intervals within 235 units where the
action swings or does not increase distance from Alecto at a common
nominal walk/dash endpoint.

| Episode | Hit interval stationary/swing before → after | Close rage without escape before → after | Sword presses before → after | Dash presses before → after |
| --- | ---: | ---: | ---: | ---: |
| 35 | 6 → 6 | 5 → 4 | 52 → 46 | 23 → 24 |
| 58 | 17 → 16 | 7 → 6 | 55 → 55 | 23 → 23 |
| 82 | 11 → 10 | 8 → 4 | 56 → 44 | 31 → 32 |
| 75 | 6 → 4 | 7 → 6 | 38 → 35 | 17 → 17 |
| 87 | 2 → 2 | 2 → 2 | 18 → 16 | 11 → 11 |
| Total | 42 → 38 | 29 → 22 | 219 → 196 | 105 → 107 |

For the per-hit audit and replay:

```sh
baseline=$(mktemp)
git show 0d79522:agent/policy/heuristic.py > "$baseline"
/opt/miniconda3/bin/conda run -n hades python tests/offline_alecto_replay.py "$baseline" "$HADES_MAIN_CHECKOUT"
```

Set `HADES_MAIN_CHECKOUT` to the main checkout holding the two sessions.
The fixed-position replay does not model movement, hits, kills,
projectile trajectories, or changes in time to kill. Live validation
needs to measure whether rage damage falls enough to offset the lost
attack opportunities. Lightning and in-flight saw avoidance still need
verified visible inputs. Independent review is the lead's next step.

- Both new regression tests reproduced the failure against the pre-change heuristic and passed with the fix.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1,101 passes and 42 skips.
- With `HADES_TEST_RUNTIME` pointing to the main checkout's runtime, the same suite passed with 1,127 passes and 16 skips.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, lint of both changed test files, and `git diff --check` passed.

## Lead notes
Both reviewers confirmed the enraged chase lightning never reaches info.groundWarnings (mod matching bug) and that the rage pose is visible for one bridge sample only (AlectoRageBuild_Loop is not a wind-up name), so the 3.4 s hold armed in 2 of 5 fights. Both go to 066. Grok P3: the expiry test does not pin 3.4 s (a 2.0 s hold would pass); fold into the next Alecto change.

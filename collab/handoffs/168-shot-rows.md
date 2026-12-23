# 168: Enemy shots drawn on screen, for the policy
Status: DONE, awaiting review and a live session
Owner: Claude (implementation sub-agent)
Branch: `feat/168-shot-rows`

## Goal

The heuristic dodges the shots of the normal Witch (`LightRangedWeapon`, not
Frenzy) and the Spreader (`SpreadShotWeapon`) from a position calculated from
the launch, and only while the shot should be visible.

## Context

- Hard rule 5 exception (user, 2026-12-22), behind all six gates of
  `163-visible-shots.md` section 3.
- Both weapons passed the live check in live096 (164, 165).

## Scope

`agent/`, `scripts/`, `tests/`, this file. The mod was not changed.

## Acceptance criteria

A test per gate that fails without the gate, a replay over recorded logs, the
full suite and pyflakes clean.

## Report

### How it works

- `agent/env/shot_view.py`, `ShotView`: takes every bridge snapshot (launch and
  death rows from `info.probe163`) and returns the gated rows.
- `agent/env/combat.py` puts them in `raw_obs["shots"]`. The encoder's vector
  never has them. Anything the bridge itself sent as `shots` is removed.
- `agent/bridge/game.py`, `tail.py`: keep the last 64 observations, because a
  death can fall between two decisions.
- `agent/policy/heuristic.py`, `_shot_threats`: each row becomes a short lane
  (0.5 s of flight) for the existing ranged evasion. He walks out, and may dash
  when the shot arrives before the walk would clear it.
- `scripts/shot_rows_replay.py`: the replay.

### Gates and tests (`tests/test_shot_view.py`, 64 tests)

| Gate | How | Mutants, all caught |
| --- | --- | --- |
| 1 | box 810 by 350 round the picture's centre (`cue_box`) | box off; 910 by 450; centred on the hero; no new wait after leaving |
| 2 | first row 0.1 s after entering the box | no wait; wait counted from the launch |
| 3 | `kind`, `x`, `y`, `direction`, `age` only, sorted by position | exact position; exact direction; volley added; age from launch; kind by weapon; launch order |
| 4 | wall, death, deflection, range, fuse, room change; each launch is taken once | each one off; mirror ignored; unmapped room allowed; death before launch forgotten |
| 5 | exact weapon and projectile names, `frenzy` must be false | wider list; Frenzy; projectile unchecked; slowing boons ignored |
| 6 | only `rows()` leaves the filter | probe passed on; bridge `shots` kept |

Five more were caught: only decision snapshots read, a frame gap ignored, a
lost-event counter ignored, the dodge removed, and its dash rule removed.

### Decisions to check

- **One kind, `bolt`.** Both weapons draw the same sprite, so the kind does not
  say which it is. The dodge uses the faster speed (570) for both.
- **Frenzy is refused for both weapons.** The brief says so only for the Witch,
  but live096 had no Frenzy Spreader either.
- **Elite Spreaders are included.** They fire `SpreadShotWeapon` itself, three
  volleys in a row. All 13 checked volleys came from normal Spreaders.
- **No rows with `FreezeTimeDashTrait` or `SlowProjectileTrait`,** or before the
  boon tray has been seen. Both slow enemy shots by an amount the model lacks.
- **No rows in a room without an aligned map,** since the wall gate cannot be
  checked there.
- **More than two snapshots missed in a row, or a rise in the bridge's lost
  death or deflection counters, drops every shot.** The bridge sends each event
  three times.
- **A shot that leaves the box and comes back** has no row meanwhile and waits
  0.1 s again. `age` still counts from its first row. Gate 4's "never bring it
  back" is read as covering that gate's own endings.

### Replay

`python -m scripts.shot_rows_replay --geometry DIR LOG...`. A hit counts as
warned if its own shot had its first row at least 0.3 s before.

| | live096 and live097, measured | live084 to live095, estimated |
| --- | ---: | ---: |
| Launches of the two weapons | 103 | 4,101 |
| Pellets | 155 | 11,857 |
| Rows | 2,986 | 249,226 |
| Snapshots with a row | 1,705 | 40,937 |
| Withheld, outside the box (pellet snapshots) | 2,010 | 197,042 |
| Withheld, under 0.1 s in the box | 318 | 22,230 |
| Ended by death / wall / range | 127 / 20 / 8 | 176 / 8,549 / 3,103 |
| Rows after the shot's recorded death | 0 | no deaths logged |
| Hits | 17 | 266 |
| Warned, Witch | 12 of 14 | 58 of 95 |
| Warned, Spreader | 3 of 3 | 166 of 171 |
| Row, but later | 2 | 34 |
| No row | 0 | 8 |

- The older logs have no volleys, deaths or Frenzy flags. Launches are rebuilt
  from `info.shots`, and a hit goes to the nearest predicted shot within 80
  units. Treat that column as an estimate.
- No deflection, Frenzy launch, slowing boon or unmapped room came up in the
  measured logs. Those gates are covered by unit tests only.
- **This is warning time, not hits avoided.** Only a live session can show
  whether he is hit less. 17 measured hits is a small sample.

Open loop on the ten live096 visits with such launches (a one-off script, 4,203
decisions, recorded states, so his own dodges do not feed back): 830 decisions
had rows and 204 of them changed (dashes 14 to 33, swings 71 to 68). Before a visit's first row, 0 of
1,387 decisions differed.

### Verification

- Full suite in four parts with `HADES_TEST_RUNTIME` set: 2,600 passed, 23
  skipped (21 of them in part 2, for missing local extracts), 0 failed.
- `python -m pyflakes scripts agent tests/test_shot_view.py`: clean.
- No game, save, mod or process was touched. Logs were only read.

### Open

- **The probe is now needed.** Its comment in `mod/AgentBridge.lua` still calls
  it logging only and removable. Without it there are no rows and no error. I
  left the block as it is, as told. The comment should change.
- The launcher must keep `--obs-every` at 3 or less (live runs use 1).
- `OnProjectileReflect` never fired in live096, so its fields are unconfirmed. A
  deflection without a volley drops every shot of that name.
- A shot hidden by effects is still reported (163's open point).
- In the next session, compare hits per launch of the two weapons with live096
  and earlier, and watch for lost swings: the dodge can interrupt an approach.

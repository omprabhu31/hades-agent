# 168: Enemy shots drawn on screen, for the policy
Status: DONE, review changes made (second round below), awaiting a live session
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

`agent/`, `scripts/`, `tests/`, this file. In the mod, one comment and no code.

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

### Gates and tests (`tests/test_shot_view.py`, 122 tests)

| Gate | How | Mutants, all caught |
| --- | --- | --- |
| 1 | box 810 by 350 round the picture's centre (`cue_box`) | box off; 910 by 450; centred on the hero; no new wait after leaving |
| 2 | first row 0.1 s after entering the box | no wait; wait counted from the launch |
| 3 | `kind`, `x`, `y`, `direction`, `age` only, sorted by position | exact position; exact direction; volley added; age from launch; kind by weapon; launch order |
| 4 | wall, death, deflection, range, fuse, room change; each launch is taken once | each one off; mirror ignored; unmapped room allowed; death before launch forgotten; ending without a time dropped; unknown deflection ignored |
| 5 | exact weapon and projectile names, `frenzy` must be false, no `eliteAttrs` or `eliteSpeed`, no slowing boon held | wider list; Frenzy; projectile unchecked; elite fields ignored; slowing boons ignored |
| 6 | only `rows()` leaves the filter | probe passed on; bridge `shots` kept |

64 mutants in all, each caught, including every fault the reviews listed: margin
40, spread 0, look-ahead 1.0 s, the walk term gone from the late-dash rule, shots
gone from the stuck check, either bridge storing nothing, history of 1,
`_has_index` always true, and age not in the sort key.

### Second round (review changes)

1. **A shot that does not matter changes nothing.** The shots are kept out of the
   ranged list. The decision is first made without them, and made again with them
   only if he is in a lane, or the action or its replacement enters one.
2. **Lane margin by direction:** 24 + his half width across the shot + 4 + 12.5.
   `PlayerUnits.sjson` gives `_PlayerUnit` the points (16, 24) and (48, 8),
   mirrored, so the half width is 24 to 48. A bolt whose centre is 30 past his is
   gone. A dash straight away along the lane no longer counts as an escape.
3. **No rows with a Demeter boon,** by the trait's god or name. Some boons that
   use the same clock change have no god in the data, or are Hermes',
   so they are listed by name. `eliteAttrs` or `eliteSpeed` refuses
   the launch; all 103 live096 launches have neither.
4. **Every ending is matched before it is forgotten,** counted from its arrival.
5. **An unknown deflection** drops its volley if that is flying, else every shot
   launched before it. It is ignored only if it names a weapon already seen as
   another one (in `launches` or `heroFires`).
6. **Malformed input** gives no exception in `observe()` or `_shot_threats`.
7. **Closed loop:** a bolt from 24 directions, at 3 offsets and 2 speeds, does not
   hit him in a simple model. That model is not evidence about live play.
8. **Mod comment** on the probe 163 block now says `ShotView` needs it.

### Decisions to check

- **One kind, `bolt`.** Both weapons draw the same sprite, so the kind does not
  say which it is. The dodge uses the faster speed (570) for both.
- **Frenzy is refused for both weapons.** The brief says so only for the Witch,
  but live096 had no Frenzy Spreader either.
- **Elite Spreaders are included.** They fire `SpreadShotWeapon` itself, three
  volleys in a row. All 13 checked volleys came from normal Spreaders.
- **No rows with a slowing boon** (second round, 3), or before the boon tray has
  been seen. The model does not have the amount.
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

| | live096, measured | live084 to live095, estimated, first round |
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

The live096 column was rerun after the second round and is unchanged. live097,
measured, has grown since: 11 launches, 3 hits, 2 of them warned. The older logs
were not rerun.

Open loop on the ten live096 visits with such launches (a one-off script, 4,203
decisions, recorded states, so his own dodges do not feed back):

| | First round | Second round |
| --- | ---: | ---: |
| Decisions with rows | 830 | 830 |
| Changed | 204 | 166 |
| Dashes, without and with rows | 14, 33 | 14, 37 |
| Swings, without and with rows | 71, 68 | 71, 72 |
| Changed before a visit's first row (of 1,387) | 0 | 0 |

- All 23 added dashes are made in a lane, and no dash is lost.
- Compared from the very same policy state (a forked process), 157 decisions
  change: 119 with him in a lane, 38 where the plain action enters one, 0
  otherwise. The other 9 of the 166 come from earlier decisions that differed.
- The two frames from the review: 9512 is `[3, DASH]` and 59790 is `[7, DASH]`,
  both the same with and without the rows.

### Verification

- Full suite in four parts with `HADES_TEST_RUNTIME` set: 2,658 passed, 23
  skipped, 0 failed.
- `python -m pyflakes scripts agent tests/test_shot_view.py`: clean.
- No game, save, mod or process was touched. Logs were only read.

### Open

- **The probe is needed.** Without it there are no rows and no error.
- The Pact's enemy speed condition also changes the shooters' clock. It is not
  checked, since the target is Heat 0.
- A shot beside him does not steer the navigator. It can turn him towards that
  lane, and the next decision then answers it.
- The launcher must keep `--obs-every` at 3 or less (live runs use 1).
- `OnProjectileReflect` never fired in live096, so its fields are unconfirmed. An
  unclear one drops more shots than it should, not fewer.
- A shot hidden by effects is still reported (163's open point).
- In the next session, compare hits per launch of the two weapons with live096
  and earlier, and watch for lost swings: the dodge can interrupt an approach.

## Recheck and merge (2026-12-23)

Antigravity rechecked the second round on the merge with main (399547f): safe to
run live. All 27,443 decisions of live096 are identical to main without shot
rows. The lead fixed three of its findings, each with a test that fails without
the fix:

- In an emergency, a second plan that finds nothing keeps the caller's own
  escape, not the first plan's move into a lane.
- The second plan also knows Alecto's rage spokes.
- Standing in a lava pool and in a shot's lane with no exit clear of the drawn
  shots, he leaves by an exit clear of everything else instead of waiting.

Left open: in a tight fan of three lanes during a guarded spawn wait he can
stand still, and `hero.traits` sent as an empty table hides every shot (strict
side). Suite on the merge: 2,742 passed, 10 skipped, 1 xfailed; pyflakes clean.

# 332: C_MiniBoss02: among four Shades without a swing
Status: DONE, no change (analysis merged, prototypes not)
Owner: Codex
## Goal
In the mini-boss Soul Catcher's room (`C_MiniBoss02`) he does not run to and fro for seconds beside Shades he could hit; the room costs less health.
## Context
- live129, game time 1583 to 1592: 976 to 1,490 units from the mini-boss, elite Shades (sword, bow, spear, shield) as near as 32, 78, 88 and 139 units, one swing in about nine seconds, the heading turning several times a second; HP 21 (one life spent) to 115. In the whole visit he was out of the mini-boss's reach for 51 of 65 s and lost 302 HP. `runtime/analysis/322/live129_C_MiniBoss02.jsonl` is the visit's cut; `runtime/analysis/330/room.py CUT live129 1583 1605 1` prints it second by second; `runtime/analysis/322/{visit,away,dashes}.py live129`.
- 322 (`collab/handoffs/322-*.md`): the mini-boss first, over the pits; new Shades come without end until it is dead (255), so killing Shades is not an aim in itself. 307: steps out of the way of butterflies. 288: hits by butterflies.
- `away.py` counts his decisions in the 18.5 s stretch: route 71, butterfly 54, dodge/other 40, plain 3.
## Questions
1. Replay the decisions of that stretch: which rule moved him each time, and what turns the heading (route changes, butterfly steps, dodges)? The same for the other visits cut in `runtime/analysis/322/` (tune on at most half, check on the rest).
2. What would pay: a swing at a Shade in reach on the way, keeping the chosen way for a time, or something else? Measure with the model of 322 (`322/model.py`) or a better one: HP and time a visit, paired, on held-out seeds.
## Scope
`agent/policy/`, `tests/`, this file. Not the mod, other handoffs, STATUS, LOG or README.
## Acceptance criteria
- A cause with counts before any change; no change if none pays: say so with the figures.
- Hard rule 5: only what is on screen or was seen; nothing from `info`.
- Recorded decisions replay without an error; tests that fail without the change; pyflakes clean; p99 of a decision at most 1 ms up.
- A live check with base, pass and revert bars.
## Report

**Decision: keep the policy as it is.** The swing showed little benefit on fresh
seeds. Favouring the previous butterfly step looked better for HP in the
standard held-out model, but the result was uncertain and reversed with
harder-hitting Shades. Both prototypes stayed under `runtime/analysis/332/`.

### Recorded decisions and causes

- The live129 episode summary records 302 HP lost over the 103.35 s room
  visit. The 65 s figure is the time the Catcher lived. The damage entries
  recovered for that interval total 234 HP, of which 117 were from butterflies
  and 50 from bow Shades.
- From game time 1577.73 to 1596.11 the Catcher stayed beyond the sword's
  240-unit range. The 168 logged decisions include one attack and 99 changes
  between consecutive nonzero movement headings. In the narrower 1583 to 1592
  window there are 83 decisions, one attack and 51 such turns.
- The current policy, replayed on the whole 168-decision stretch, chose 67
  route steps, 54 butterfly steps, 32 ranged evasions, 12 responses to shield
  wind-ups or spins, two close retreats after damage and one plain combat
  action. Of its 98 turns, 22 crossed between route and butterfly steps, 22
  were between two butterfly steps, 20 were between two defensive choices
  outside ordinary combat, and 19 were between two route choices. For those
  19 route-to-route turns, four kept the same waypoint and 15 involved a
  later adjustment to the chosen action. The replay gives no evidence that replacing the
  waypoint caused those turns.
- The ordinary combat rule gives priority to the Catcher as the endless
  spawner and drops an adjacent Shade as the attack target. In 57 looks of
  the stretch it chose the distant Catcher with a drawn Shade within swing
  range, with line of sight and a clear attack segment. In 29 of those looks
  the pre-guard replay had a walking decision with the attack ready and a
  fuse-safe aim. These are candidate openings, before allowing for other
  motion and danger checks. The nine-second window contains 27 such close
  looks and 16 openings.
- The other seven visits were checked after selecting the two prototypes
  from live129. Among 2,415 decisions beyond 240 units, the same replay chose
  693 butterfly steps, 626 route decisions, 318 choices outside ordinary
  combat, 194 pit-route decisions and 584 other combat choices. There were
  568 looks with a reachable Shade beside the chosen distant Catcher and
  217 candidate openings, against 22 attacks in the actual inputs. Among
  863 replay turns, 188 were butterfly-to-butterfly and 97 were switches
  between butterflies and routes. Of the 150 route-to-route turns, 25
  changed waypoint, 65 kept it, and 60 involved a later action adjustment.

`runtime/analysis/332/trace.py` and the per-visit JSON and text files record
the source rule and the replay and logged action at each joined decision.
All eight current-policy replays completed. In live129 movement and buttons
agree with the live inputs at 128 of 168 decisions in the longer stretch
and 57 of 83 in the narrower window. Replaying the live129 archived source
gave the same decisions as the branch. In the other seven, 1,525 of the
2,415 out-of-range decisions match. The sources above describe the replay.
Differences from the live run can include the historical policy version and
the controller or navigation state. Only `obs` and elapsed frames enter
the policy. The diagnostic game clock and damage accounting are for reporting.

### Paired 322 room model

The base includes the pit approach. The swing prototype offers a stationary
sword strike at a drawn adjacent Shade on an otherwise ordinary approach
to the distant Catcher. The heading prototype gives the preceding walking
heading a bonus worth 0.35 expected butterfly touches among walking options
that already pass the forecast and clearance gates. Dash scoring is unchanged.
The same candidates were kept for both held-out sets. Each row gives the mean
paired difference from the base, with the standard error in parentheses.
Positive values cost HP or time. Time is from model start until the Catcher
falls.

| Seeds | Shade hit | Base HP / s | Swing HP / s change | Heading HP / s change |
| --- | ---: | ---: | ---: | ---: |
| 33200–33203, development | 13 HP | 86.00 / 57.15 | +28.75 (35.14) / −11.18 (5.50) | +51.75 (51.25) / +5.05 (6.49) |
| 33300–33323, held out | 13 HP | 119.12 / 48.20 | −6.12 (12.99) / +0.30 (2.94) | −24.46 (13.53) / +2.22 (2.15) |
| 33400–33407, held out | 26 HP | 124.38 / 43.14 | +68.75 (42.08) / +13.94 (5.58) | +26.50 (42.71) / +9.10 (4.79) |

On standard held-out seeds, the swing saved HP in 11 of 24 pairs and the
heading preference in 15 of 24. With double Shade damage they saved HP in
two and three of eight pairs respectively. The model uses the room geometry
but has three replenishing sword Shades, no bow, spear or shield attacks,
no boons or Call, and no actual deaths. This limits how much the result
can say about the recorded stretch, particularly its bow damage. Logs and
the paired calculation are in `runtime/analysis/332/`. No model runs remain
queued for a break.

### Verification and live check

- `pytest -p no:cacheprovider -q tests/test_over_pits.py tests/test_butterflies.py tests/test_cue_view.py`
  passed 98 tests. `pyflakes scripts agent` passed. Both used the prescribed
  locked Python. The whole suite reached 41% before the time cap. A
  file-batched retry stopped when Hades started. The whole suite remains
  for a break. There is no production diff to benchmark for p99 or to add
  regression tests against.
- No live candidate to check. For a future patch, record a comparable base
  with 322 enabled and log both damage and time up to the Catcher's death
  as well as whole-visit damage, turn count while out of reach, and Death
  Defiances. Use live129 as the reference visit and collect more baseline
  visits before comparison. After four comparable candidate visits, pass
  if mean HP loss and the out-of-reach turn rate are both lower, with mean
  time to kill and Death Defiance use at or below base. Revert if mean HP
  loss or Death Defiance use increases. Keep the candidate pending if the
  remaining measures are mixed.

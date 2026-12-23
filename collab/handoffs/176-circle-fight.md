# 176: Fewer HP lost to the Witches' Circle without shot rows
Status: DONE, negative result. No policy change.
Owner: Claude (sub-agent)
Branch: `feat/176-circle-fight`

## Goal

Lose fewer HP per fight in `B_MiniBoss02` by stepping off the line after the first
volley, and by closing in to swing, using only what is in `obs`.

## Answer

**Neither change helped in the closed-loop model, so neither is in the policy.**
As the brief says for that case, I stopped there: no replay of decisions, no new
policy tests and no live check, because there is nothing to switch on.

- Stepping off the line cost HP at every setting tried on the final model, even when
  told which attack was coming. He gets hit about as often, and the detours make
  the fight longer.
- Closing in made no difference on fights not used for tuning.
- **The model is weak evidence about closing in.** With the old policy he is already
  in sword reach for 42% of the time there, against 23% live, so it has less left
  to gain.

## Is swinging really safer?

Ten Circle visits, live084 to live098, 556 s and 412 hits. Rates are matched on
the number of casters alive and the distance band.

| Comparison | Hit-rate ratio (95%) |
| --- | --- |
| Up to 0.55 s after a swing, against no swing | 0.35 (0.21 to 0.60) |
| Up to 0.30 s after a swing, against the rest | 0.44 (0.26 to 0.76) |
| The same, in sword reach only | 0.44 (0.23 to 0.82) |
| Before the first swing, against the rest of the fight | 1.02 (0.80 to 1.30) |

- The gap survives matching, but it is an association: he also swings in calm
  moments.
- The start is not a special danger. It costs 5.5 HP a second against 3.2 later
  because all four casters are alive and he is at mid range. So "reach the first
  caster sooner" has no support of its own.

## New facts about the casters (live098)

- **A sword hit ends the burst once the armour is gone:** 12 of 13 hits. With
  armour left, 8 of 33.
- After the last sword hit on a caster, its next volley mostly came 1.2 to 5.3 s
  later (13 of 14 cases; the other was a burst that went on).
- He was within 240 of the caster for only 20 of the 294 volleys, and 4 pellets of
  those hit him. Casters in reach were charging in 1% of rows, against 10% at 400
  to 650 (eight visits).
- After a burst a caster moves to about 540 from him. None of 187 next charges was
  within 240. So he has to close the distance again for each burst.

## What was tried

Prototypes behind a switch, in this room only, with the target choice unchanged.

- **Step off the line.** From the visible charge, facing and rhythm of `firedAgo`,
  estimate the hits a second at each reachable spot and step to a better one. A
  weight sets how much progress a step may cost. It obeyed the lava, terrain, zone
  and hazard checks that `_circle_step` uses, and also steered the timed island
  walks.
- **Close in, route.** Today each possible cast drops the approach route, and
  routes may end at cast range. The prototype casts without dropping the route and
  always routes to sword reach.
- **Close in, dash.** A dash towards the nearest caster when it is dry, clear and
  gains at least 150 units.

What differs from before: 148 froze him with a ranged guard, and this never adds a
hold. 148c steers only idle steps and treats every volley as a Cone. 151 changed
the target and its simulator failed calibration; here the target stays the same.

## The model

**A model, not evidence of play.** The real policy and navigator play against
casters that fire by the 175 models, on six recorded layouts. It was calibrated on
the old policy only, but not blind: I had already seen variant results on an
earlier version, and added the two sword effects above when that version turned out
wrong in sword reach.

| Old policy | Live, ten visits | Model |
| --- | ---: | ---: |
| HP a second | 3.7 | 3.9 |
| Volleys a second (live098) | 2.15 | 2.2 |
| Share of time in sword reach | 0.23 | 0.42 |
| HP a second within 240 | 1.8 | 4.7 |
| 240 to 400 | 5.0 | 4.2 |
| 400 to 650 | 4.1 | 2.6 |

It is too harsh in sword reach and too mild further out. So every main result was
repeated with 85% of the hits from casters within 240 at launch removed, which
brings those near the live rate. That lowers the 4.7 only to 3.9.

Positive control: 50% more sword damage saves 62 HP (standard error 12), so the
model can show a gain of that size.

## Results

HP lost per fight against the old policy, same layouts and seeds, standard error in
brackets. The old policy loses 226 in 61 s on the tuning fights.

| Tuning fights (30) | HP | Time |
| --- | ---: | ---: |
| Step off the line, weight 1 | +37 (19) | +9 s |
| weight 2 | +40 (20) | +4 s |
| weight 5 | +4 (15) | 0 s |
| weight 2, told the attack | +17 (18) | +6 s |
| weight 5, told the attack | +8 (12) | 0 s |
| only in sword reach, weight 1 | +20 (15) | +4 s |
| only in sword reach, weight 0.3 | +31 (16) | +3 s |
| Close in, route | -18 (13) | -3 s |
| Close in, route and dash | -9 (15) | -3 s |
| Both, weight 2 | +38 (18) | +6 s |
| Both with the dash, weight 2 | +18 (17) | +3 s |

| Close in, route, on 66 unused fights | HP | Time |
| --- | ---: | ---: |
| Model as calibrated | +12 (8) | +1 s |
| Hits from near casters thinned | -1 (7) | 0 s |

- With near hits thinned, the tuning fights gave +41 (20) for stepping at weight 2,
  -12 (9) for the route and +16 (14) for both.
- On the earlier version, the best of eleven variants gained 56 HP (24) on 18 tuning
  fights and lost 11 (15) on 36 unused ones. **Differences of that size on a few
  fights are noise**, live ones included.
- Longest hold out of reach: up to 1.4 s with the old policy. The route variant had
  one of 2.4 s in the tuning fights.

## What I would do instead

1. **Kill faster.** It is the only thing that moved the model. In the live fights
   too he lost HP at the same rate, and the longer one cost more (175). Boon and
   weapon choice before this room, or the 0.54 s between swings, are places to look.
2. **Use the interruption.** Once a caster's armour is gone, one hit ends its burst.
   Preferring a bare caster that is firing and already in reach is a small change of
   target. Not tested.
3. Shot rows for Cone and Radial stay an option, after the wall gate is fixed.

## Verification

- Full suite in 4 parallel parts with the real room maps: 2,819 passed, 23 skipped.
- `pyflakes scripts agent`: clean. `agent/` is unchanged since `e5b4d2b`.
- With every switch off, the prototype gave the same HP and time as the untouched
  code in all 30 fights.
- Handoff 175 is corrected after its review on this branch (`69f05cd`), with a test
  for the fault in `predicted_entry` that had survived.
- Scratch, ignored: `runtime/analysis/176/` (`fight.py`, `cmp.py`, `opening.py`,
  `near.py`, `prototype.patch`).

# 193: A dodge for B_MiniBoss02 that keeps him in sword reach
Status: DONE as an analysis. The dodge is not merged; the finding is that he walks too slowly
Owner: Claude (lead)
Base: `8e2513b`. No code changed. Not reviewed.

## Goal
Fewer HP lost to the Witches' Circle, with a dodge judged on whole fights (191: with its shot rows he kept away and lost more).

## Answer
1. **The dodge works a little, not reliably.** On fresh seeds it saves 29 HP of 247 (standard error 11) if what he sees is 0.05 s old, and 12 of 246 (15) if it is 0.1 s old. The fights get 7 to 10 s longer.
2. **The larger fault is the walk.** Out of sword reach he closes in at 134 units a second (live, ten visits of live084 to live098; walking speed is 540). He is out of reach 77% of the time and stands still for 66% of that. The model's speed is close (142), but that validates nothing: the live figure includes dashes (walking 105, dashes 30), the model's is walking only (corrected in 194's review).
3. **Why:** on an Asphodel route each step is a timed 0.1 s press, then two frames of waiting with no key down. A held key saves more than the dodge, needs no shot rows, and shortens the fight. On top of a held key the dodge adds 8 to 12 HP at best, which is within the noise.

## Results
176's whole-fight model with the real `ShotView`, six layouts, 191's comparison with no rows as the base. New here: he and the shots are seen 0.05 or 0.1 s late. HP lost and time a fight, change against the base, paired by layout and seed (standard error).

| Fresh seeds (100 up), not used for tuning | HP, seen 0.05 s late (48 fights) | Time | HP, 0.1 s late (36) | Time |
| --- | ---: | ---: | ---: | ---: |
| Base | 247 | 62 s | 246 | 61 s |
| Dodge | -29 (11) | +7 | -12 (15) | +10 |
| Key held as long as the floor is clear | -44 (14) | -9 | -27 (15) | -8 |
| Both | -52 (13) | -4 | -19 (15) | +2 |
| **Key held only until the next decision** | **-26 (13)** | **-6** | **-20 (13), 48 fights** | **-5** |
| The last one and the dodge | -38 (21), 47 of 48 cleared | -1 | not run | |

All other fights were cleared.

## The dodge
`_circle_dodge` in `runtime/analysis/193/prototype.patch`. The policy plans as if no shot were drawn. Then every other walk, stop or dash, each followed by a second leg, is scored: expected hits plus a price for the seconds it loses on the plan. The plan stands unless something is better by 0.25 hits.
- With the old dodge a fight took 116 s and cost 59 HP more than the base (24 fights). The price removes that.
- It must allow for its own delay (0.08 s here). Without that it cost 23 HP more than the base at 0.1 s.
- Prices of 1 to 4 hits a second, with or without dashes: 43 to 63 HP saved with the held key, on the tuning seeds (24 fights each, error 14 to 20). No setting stands out.
- Guessing a burst's next volley from the caster's pose did not help. Dashing at every chance made the fights longer and left him standing for 10 to 15 s in some; the cause was not looked for.
- About a third of the hits left are the Cross, which has no rows (191).

## Next: the held walk
A timer that lets go of the key is not safe: with a key down, a sleep in our process wakes up to 100 ms late (`agent/input/timing.py`), and a slow decision would carry him on. So:
- During a timed island step, keep the key down while waiting for the two frames, and always let go before the policy thinks.
- Hold no longer than the clear floor ahead allows: 760 units a second, less 0.1 s of stale position and 10 units; at most 0.3 s. Otherwise today's 0.1 s step.
- 153 tried one longer press from a proven standstill, which applied to 22 walks of 3,901. This needs no standstill, because the margin covers the movement he starts with. That margin has to be checked against recorded walks first.
- B_MiniBoss02 first. The same step is used in every Asphodel room.

## How far to trust it
- A model, not play. In it he is in reach 40% of the time, live 23%, so there may be more to gain live, or the approach may fail for reasons it lacks.
- It has no knockback. Contact with lava rises with the delay, not clearly with the held key: 0.09 to 0.08 s a fight at 0.05 s, 0.26 to 0.30 at 0.1 s.
- The real delay is not measured. Seen to pressed is about 0.03 s (151), plus the age of the frame.
- 26 HP with an error of 13 is two standard errors. The shorter time is clear (three).

Scripts and data: `runtime/analysis/193` (git-ignored): `fight.py`, `jobs.sh SEEDS < arms`, `cmp.py`, `comp.py`, `where.py`, `live_speed.py`, `diag.py`.

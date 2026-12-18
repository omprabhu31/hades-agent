# 140: Theseus and Asterius

Status: DONE (offline implementation)
Owner: Codex
Base: `2372c43`

## Live086 measurements

The first combat decision in C_Boss01 (depth 36) showed 214 of 275 HP.
The episode recorded 39.6 game seconds, 7,605 damage dealt and zero kills.
At the last combat decision, the visible bars showed Asterius at 56% and
Theseus at 84%. The damage ledger contains 22 hits, 261 damage before
overkill and 253 HP lost. Theseus's spear cost 82 HP outbound and 18 on
return. The fatal return dealt 12 with 4 HP remaining. Asterius's overhead
touchdowns cost 40 HP, the first two swings of his leap combo cost 49 HP
and the four listed five-hit axe combo swings cost 44 HP.

The hit ledger labels the weapon and actual HP loss for this analysis.
Only `d.obs` supplies policy state. The timing below uses the bridge's wall
clock and shows the first and last **decision** rows with the associated
pose before each hit. These intervals include pauses from hit-stop.
The final column shows the three preceding applied controls from
`inputs.jsonl`. A chain's opening pose may be shared with other moves
and is not evidence of a fresh cue for each follow-up.

- `TheseusSpearThrow`: charge pose and reticle. The logs have no observed
  moving or lodged spear coordinates.
- `TheseusSpearThrowReturn`: catch pose. The reticle has cleared.
- `MinotaurOverheadTouchdown`: raised axe leap pose followed by visible
  forward motion. The recorded pose drops before the landing.
- `MinotaurLeapCombo1/2` and `Minotaur5AxeCombo1/2/4/5`: swing pose.
  Each recorded hit from the second or fifth swing links to the earlier
  opening or fourth-swing pose. Our analysis found no fresh matching pose
  in the preceding decisions for those follow-ups.
- `TheseusSpearSpin`: spin preview. The partner throw had Asterius's crouch.

| Hit frame | Weapon | HP lost | Pose frame / wall seconds before hit, first–last | Applied controls before hit |
| --- | --- | ---: | --- | --- |
| 35430 | `TheseusSpearSpin` | 10 | 35412 / 1.074–0.608 | 35424 down_right, 35426 down, 35428 hold |
| 35494 | `MinotaurTheseusThrow_Theseus` | 10 | 35470 / 1.301–0.359 | 35489 hold, 35491 hold, 35493 hold |
| 35553 | `TheseusSpearThrow` | 14 | 35525 / 1.682–0.425 | 35547 up_right, 35549 up_right, 35551 up_right |
| 35608 | `MinotaurLeapCombo1` | 16 | 35592 / 0.835–0.102 | 35602 down, 35604 down, 35606 down |
| 35620 | `MinotaurLeapCombo2` | 11 | 35592 / 1.677–0.944 | 35614 right, 35616 down_right, 35618 right |
| 35689 | `MinotaurOverheadTouchdown` | 8 | 35676 / 0.708–0.392 | 35684 hold + attack, 35686 hold, 35688 down |
| 35726 | `TheseusSpearThrow` | 17 | 35694 / 1.909–0.292 | 35720 hold + attack, 35722 hold, 35724 hold |
| 35759 | `Minotaur5AxeCombo1` | 11 | 35744 / 0.876–0.177 | 35754 hold, 35756 hold + attack, 35758 down_right |
| 35768 | `Minotaur5AxeCombo2` | 11 | 35744 / 1.549–0.850 | 35762 hold, 35764 hold, 35766 hold + attack |
| 35786 | `MinotaurOverheadTouchdown` | 8 | 35774 / 0.683–0.339 | 35780 hold, 35782 hold, 35784 hold |
| 35817 | `TheseusSpearThrow` | 14 | 35786 / 1.932–0.342 | 35812 hold, 35814 hold, 35816 hold |
| 35824 | `TheseusSpearThrowReturn` | 14 | 35818 / 0.339–0.115 | 35818 hold, 35820 hold + attack, 35822 hold |
| 35834 | `Minotaur5AxeCombo4` | 11 | 35828 / 0.334–0.102 | 35828 hold, 35830 hold + attack, 35832 hold |
| 35842 | `Minotaur5AxeCombo5` | 11 | 35828 / 0.925–0.693 | 35836 up_right, 35838 up_right, 35840 hold + attack |
| 35912 | `MinotaurLeapCombo1` | 11 | 35896 / 0.892–0.101 | 35906 hold, 35908 hold, 35910 hold + attack |
| 35924 | `MinotaurLeapCombo2` | 11 | 35896 / 1.716–0.925 | 35919 left, 35921 hold + attack, 35923 right |
| 35946 | `MinotaurOverheadTouchdown` | 8 | 35934 / 0.683–0.368 | 35940 right, 35942 hold + attack, 35944 hold |
| 35967 | `MinotaurOverheadTouchdown` | 8 | 35954 / 0.768–0.442 | 35962 hold + attack, 35964 hold, 35966 down |
| 36046 | `TheseusSpearThrow` | 20 | 36012 / 1.930–0.374 | 36040 hold, 36042 hold, 36044 hold |
| 36088 | `MinotaurOverheadTouchdown` | 8 | 36076 / 0.660–0.335 | 36082 hold, 36084 hold + attack, 36086 hold |
| 36143 | `TheseusSpearThrow` | 17 | 36110 / 1.784–0.058 | 36138 hold + attack, 36140 hold, 36142 hold |
| 36155 | `TheseusSpearThrowReturn` | 4 | 36148 / 0.383–0.266 | 36150 hold, 36152 hold, 36154 hold |

## Implementation

Focus Asterius until he falls, then switch to Theseus. Keep both bosses in
the hazard set. Removing Asterius first ends partner attacks and avoids
bringing Theseus's god phase into the two-boss fight.

The existing terrain-aware ranged guard checks movement and dash landings
against the stadium lanes. The spear logic strafes across the tracking line
late in the charge, holds a bounded outbound lane after release, then uses
the catch pose and the visible lodged spear to check the return segment.
When the point is unavailable, the last observed release heading supplies an
estimated return line. The estimate extends to the spear's nominal range
and can overestimate the segment when a pillar stops the spear.

The bridge reads the lodged spear only while its rendered obstacle graphic is
present, in a conservative inset around the hero when the camera is following
or has settled on the hero. Live086 records a hero lock with native tracking
false, so the gate recognises that lock. The bridge also reads the rendered
airborne loop on Asterius. His lane follows the drawn pose into the leap,
with a brief continuation from the last visible pose and recent release for
older observations. An axe-swing lane covers the opening attacks. A new
cue for a chained second or fifth swing has yet to be established.

The projectile range and hit shape are from `EnemyProjectiles.sjson`
(`TheseusSpearThrow`, `TheseusSpearThrowReturn`,
`MinotaurOverheadTouchdown`). Animation names and chain timing come from
`WeaponData.lua` and the Theseus and Minotaur animation definitions. Lane
widths, inset and trigger times are policy settings. They need a live check.

## Offline verification

With the untracked runtime link pointing at the existing geometry:

```sh
nice -n 19 conda run -n hades python -m pytest -q tests/test_stadium.py tests/test_hydra.py tests/test_chariot.py tests/test_elysium.py tests/test_policy_heuristic.py tests/test_bridge_mod.py tests/test_navigation.py tests/test_unstick.py
nice -n 19 conda run -n hades python -m pyflakes scripts agent
git diff --check
```

Commands used the `hades` environment's interpreter directly. The related
suite passed 513 tests. Pyflakes and the whitespace check passed.

Open-loop replay joined recorded `action` frames to observations, reset
`UnstickPolicy` and `Navigator` per visit, and supplied frame deltas and
the normal-speed bank pulse guard. Both policies received identical
observations and ran through their own navigator. Stall inference was off
because the recorded hero cannot respond to a new movement command. The
damage ledger and applied controls contributed no policy inputs.

| Run | Combat visits outside C_Boss01 | Decisions outside | Changes before / after navigation | Stadium decisions | Stadium changes before / after navigation |
| --- | ---: | ---: | ---: | ---: | ---: |
| live084 | 50 | 21,484 | 0 / 0 | 0 | 0 / 0 |
| live085b | 33 | 13,326 | 0 / 0 | 0 | 0 / 0 |
| live086 | 33 | 11,922 | 0 / 0 | 392 | 263 / 263 |

In the stadium, post-navigation stationary decisions fell from 200 to 77.
Dash requests rose from 17 to 29 and attack requests fell from 55 to 27.
For example, at 35724 the replay replaced a hold before a spear hit with
downward movement. At 35944 it replaced a hold before a touchdown with a
downward dash. At 35822 and 36154 it replaced holds before spear returns
with diagonal movement. The replay still held at 35966 just before a
touchdown while the previous policy moved down. Several chained axe hits
had unchanged immediate actions.

One recorded fight supports the cue timing and decision comparison. The
new bridge fields were exercised in Lua tests and are absent from the older
logs. The replay cannot measure avoided damage, recovery damage, live attack
uptime, terrain interactions under alternative inputs or whether the camera
inset admits the visible spear often enough. It did not reach the god phase.
No live session was run.

## Review 1 follow-up

Asterius remains the approach goal. If he is outside melee reach or the
attack line to him is blocked, the agent now takes a stationary aimed swing
at Theseus when he is in reach, the attack is ready and the existing hazard,
terrain and fuse guards allow it. The dodge runs first. The next approach
decision still targets Asterius. Tests cover the adjacent swing, resuming the
Asterius approach, declining the swing in a spear lane, and expiry of the
outbound flight lane.

The same live086 replay compared the integration baseline, first patch, and
this revision. A swing opportunity here means a boss was within the
configured 240-unit melee range and that policy's attack cooldown was ready.
The denominator includes decisions where a hazard, facing or terrain might
still prevent the swing. Taking a swing also changes later cooldowns.
The maximum gap is bridge wall time between successive attack requests
after navigation.

| Policy | Swings / in-range ready decisions | Swings when only Theseus was in reach | Longest gap |
| --- | ---: | ---: | ---: |
| Integration baseline | 55 / 62 | 14 / 64 | 4.04 s |
| First patch | 27 / 172 | 0 / 64 | 10.30 s |
| Review 1 revision | 36 / 142 | 9 / 64 | 4.04 s |

The same related checks passed 516 tests, pyflakes and `git diff --check`.
The replay measures requests against recorded positions. It cannot measure
which swings would connect or the total damage dealt in a live fight.

Across live084, live085b and live086, the revision changed zero of 46,732
decisions outside C_Boss01 before or after navigation. Within C_Boss01 it
changed 256 of 392 decisions relative to the integration baseline, before
and after navigation.

## Review 2 follow-up

Theseus tracks throughout the visible charge, so the guard now walks during
that pose without requesting a spear dash. At release it compares the time
to the hero's projection on the observed launch ray with the time needed to
walk out of the corridor. It requests a dash for an imminent crossing.
When the spear has already crossed the hero's projected position, or there
is time to walk, the guard keeps strafing and saves the dash for recall.
Other exposed hazards can still request a dash. The catch pose continues to
guard the return segment and request a dash late in the pose.

Tests cover the transition from tracking to release, a release during an
earlier dash's cooldown, and preserving the dash after a hit for the catch.
The existing flight-expiry test still passes.

### Outbound timing in live086

Actions are post-navigation. Parentheses show the dash cooldown in decisions
at the start of that sample. The decision interval is wall time since the
preceding observation used for a decision. Launch age is the reported game
time since fire. Nominal flight is release-sample boss distance divided by
4,000 units/s. The signed time to cross uses the projection onto the release
ray, minus launch age. These are estimates based on recorded positions.
The logs supply no measurement of input-to-motion latency.

| First release sample | Decision interval (wall s) | Launch age (game s) | Nominal flight (game s) | Estimated time to cross (game s) | Review 1 action | Review 2 action |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| 35551 | 0.133 | 0.06 | 0.141 | +0.081 | Down-right (6) | Dash down (0) |
| 35636 | 0.108 | 0.05 | 0.134 | +0.084 | Down (6) | Down (7) |
| 35726 | 0.292 | 0.05 | 0.024 | −0.026 | Down (4) | Down (0) |
| 35816 | 0.101 | 0.09 | 0.125 | +0.035 | Down-left (4) | Dash left (0) |
| 35954 | 0.116 | 0.08 | 0.196 | +0.116 | Down (3) | Down (3) |
| 36042 | 0.133 | 0.04 | 0.255 | +0.215 | Down (5) | Down (0) |
| 36144 | 0.301 | 0.09 | 0.034 | −0.056 | Up-right (3) | Up-right (0) |

At 36042 the revised policy initially walks. The next sample at 36044 still
places the recorded hero in the lane, with less travel time left, so it
requests a dash. At 35636 and 35954 earlier dashes still constrain the escape.
The two negative estimates show why a release-only dash would be too late on
some recorded approaches. Walking during the charge precedes those releases
but the replay holds the hero at the original positions.

### Return timing in live086

Catch actions are shown in decision order, followed by the first recall
sample. A direction without `dash` is a walk. Both columns use the same
recorded hero poses and estimated return lines.

| Catch frames / sampled ages (game s) | First recall sample / prior decision interval (wall s) / recall age (game s) | Review 1 catch actions → recall action | Review 2 catch actions → recall action |
| --- | --- | --- | --- |
| 35557–35561 / 0.08, 0.18, 0.28 | 35563 / 0.110 / 0.09 | Down-right, down-right, right → dash down (0) | Down-right, down-right, right → up-right (2) |
| 35638–35642 / 0.10, 0.21, 0.32 | 35644 / 0.116 / 0.12 | Down, down, down → down (2) | Down, down, down → down (3) |
| 35730–35732 / 0.11, 0.23 | 35734 / 0.103 / 0.03 | Down, down → dash left (0) | Down, dash left → down (7) |
| 35818–35822 / 0.03, 0.14, 0.25 | 35824 / 0.115 / 0.06 | Down-left, down-left, down-left → dash left (0) | Down-left, down-left, down-left → down-left (4) |
| 35958–35962 / 0.02, 0.13, 0.24 | 35964 / 0.141 / 0.04 | Down, dash down, down → down (6) | Down, dash down, down → down (6) |
| 36048–36052 / 0.08, 0.19, 0.30 | 36054 / 0.108 / 0.11 | Down, down, dash down-left → down (7) | Down, down, down → down (3) |
| 36148–36150 / 0.10, 0.20 | 36152 / 0.108 / 0.01 | Up-right, dash down → up-right (7) | Up-right, dash down → up-right (7) |

The first and fourth revised outbound dashes are still cooling down at
the catch. In particular, the 35824 return hit remains a risk if the
outbound escape leaves the hero in the same lane. Only two returns hit in
the recorded fight, and the archived observations lack the new lodged-spear
coordinates. The replay cannot establish whether either dash reaches safety
before impact.

| Policy | Swings / in-range ready decisions | Swings when only Theseus was in reach | Longest gap (wall s) |
| --- | ---: | ---: | ---: |
| Integration baseline | 55 / 62 | 14 / 64 | 4.04 |
| Review 1 revision | 36 / 142 | 9 / 64 | 4.04 |
| Review 2 revision | 36 / 142 | 9 / 64 | 4.04 |

The same related checks passed 518 tests, pyflakes and `git diff --check`.
Replay across live084, live085b and live086 changed zero of 46,732 decisions
outside C_Boss01 before or after navigation. Review 2 changed 254 of 392
stadium decisions relative to the integration baseline, before and after
navigation.

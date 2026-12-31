# 400: away from a stone's ring while no dash can meet it
Status: DROPPED (31 December 2026; not merged, branch `fix/400-ring-run`)
Owner: Claude (lead)
## Goal
Fewer hits by the rings of Hades' burnt-out stones (`HadesAmmoWeapon`, 20 HP), without more by anything else.
## Context
The last eight fights with Hades (live142 to live146, `runtime/analysis/400/hades.py`) lost 463 HP in 24 ring hits, more than to any other of his weapons. In about a dozen of the 24 the dash had gone 0.4 to 0.85 s before and was still recharging as the ring came (`rings.py`). About six came from stones never drawn in the picture, two from stones slowed by Chill (lived 5.4 s); neither is touched here.
`_ring_ways` gave no advice when no dash could meet the ring ("he does what he would have done"). But the ring grows at 875 units/s to the sides and half that up and down, and he walks 540: sideways it gains only 335 a second on him, up and down nothing. Each step outwards is time for the dash to come back.
## Change
`agent/policy/styx.py` `_ring_ways`: when no dash can meet the ring in the next decisions and its front has not reached him, a zone round the stone's place, 200 units larger than his distance, makes the walk lead outwards. `due` stays as it was, so swings remain free. Inputs are the same as before: a stone seen to appear, its known fuse, the place where it was drawn.
## Checks
- **One ring alone** (`single.py`, whole policy, dash just spent, Hades beside him, 150 random places): 92 hits before, 62 now; landed swings 2,399 and 2,182 in the 8.5 s runs. Holding back swings during the walk, a zone of 400, or walking only when the walk can win enough time: 62 or 63 hits, so the simplest form stays.
- **Whole fight** (`model.py`, `pairs.py`: `tests/offline_hades_fight.py`, paired seeds, HP a minute):

| Bar | Seeds | All, before | All, change | Rings, before | Rings, change | Swings a minute, change |
|---|---:|---:|---|---:|---|---|
| first | 146 | 207.5 | -8.5 (SE 6.7) | 47.7 | -10.1 (SE 2.6) | -0.3 (SE 0.6) |
| second | 132 | 512.4 | -9.5 (SE 16.4) | 45.9 | -5.0 (SE 2.0) | -0.1 (SE 0.4) |

Spin, arc, thrust, skull and beam each change by less than twice their error. So the rings' share falls by a fifth and a tenth; the total is not shown to fall, only not to rise much. The first 12 seeds alone had looked worse (+7.4 and +57.1): noise.
- Two new tests fail without the change. `test_without_a_dash_a_ring_does_not_freeze_him` asked for no zone at all; it now asks that nothing is due.
## Reviews
Codex and a Claude session, both "merge after fixes". Both found that the walk outranks what matters more: it turned him towards a live spin (Codex, a made-up case), and in live146 it switched off the escape from an urn's hands in all three decisions where they were near, once walking him into them (Claude, replay; hands cost 30 HP, a ring 20). It also gave up 17 swings and casts in live145 and live146, and ran with a dash in hand in 21 of 101 decisions. The offline fight has no urns, so its table could not show the hands. The first version of the second test ran on two clocks.
## With those faults mended
The walk only while nothing else is to be dodged, no hands are near and no dash is in hand; the same paired seeds, change in HP a minute:

| Version | First bar (146), rings | all | Second bar (132), rings | all |
|---|---|---|---|---|
| first, faulty | -10.1 (SE 2.6) | -8.5 (SE 6.7) | -5.0 (SE 2.0) | -9.5 (SE 16.4) |
| guarded (`v4`) | -1.7 (SE 2.0) | -0.1 (SE 4.6) | -2.9 (SE 1.5) | +1.9 (SE 12.9) |
| guarded, and only where the walk can win enough time (`v3`) | +0.6 (SE 1.7) | +4.2 (SE 4.3) | -1.4 (SE 1.3) | +2.2 (SE 12.7) |

So what it saved came from the moments in which something else was about, and there it is not safe. One ring alone still goes from 92 hits to 66 in 150, but that is rarely the case in a fight. Dropped. Whoever takes it up again needs a planner that weighs a ring's 20 HP against the other blows, and a model with urns.
## 401, dropped as well
Skull hits by the time of the dash (`runtime/analysis/401/casts.py`, live141 to live146: 214 launches, 22 hits): near Hades (under 200 units) a dash ordered 0.12 to 0.25 s before the launch was hit in 10 of 20, from 0.12 s before it on in 2 of 64. The cause is his slower wind-up under Chill, which 396 already reckons with; a later dash on top of that saved nothing in the model (skull +5.0, SE 4.3, and +9.6, SE 5.9; 80 seeds a bar). The table is a good live check for 396.

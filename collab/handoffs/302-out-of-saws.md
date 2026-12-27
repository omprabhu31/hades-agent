# 302: a dash off a saw that rides along with him
Status: DONE (reviewed twice, not yet live)
Owner: Claude (lead)
## Goal
Fewer HP lost to Alecto's thrown saws (`HarpyWhipShot`, `HarpyWhipShotRage`), her costliest attack: 378 HP in her two fights of live123.
## What the logs show
- 14 fights (live112 to live115, live117 to live121, live123), 101 throws, 1,260 HP: 187's rule has halved the cost of a throw (12.5 HP, 24.0 before it). 552 of the 1,260 HP are chains of four hits and more, 0.2 s apart: a saw flies at 400 units/s against his 540 and reaches 230 units to the side, so one that comes from behind stays on him for up to 1.2 s while he walks ahead of it (`runtime/analysis/302/chains.py`).
- After a hit that is at least the third of a chain, 0.3 more hits followed within a second when he happened to dash within 0.15 s (10 cases), 1.4 when he did not although the dash was ready (25), 2.3 when it was not (10). After the second hit: 0.8 (10), 1.4 (16), 1.4 (10). Chance cases, not a trial (`dash2.py` on live113, live114, live117 to live121 and live123).
- 187's steering weighs walks only.
## Change
- `agent/policy/alecto_saws.py`: `SawCloud.riding(now)`: two losses of a saw's size within 0.35 s, the last within 0.15 s. HP as the HUD draws it, each reading once; forgotten when the bar or the cloud is lost.
- `agent/policy/heuristic.py`, `_alecto_saw_dash`, called first in `_alecto_saw_walk` once the cloud is ready: then he dashes, if the dash is ready, the way that costs least. The cost is what the cloud expects of the dash and of walking on as far as the floor lets him (`SawCloud.landing`; hits before 0.24 s pass), 1.5 hits more if one of the landings (0.75, 1.0, 1.3 of the dash) lies in something drawn (lightning, her lunge and bolts, Louts), and 187's cost for straying from her. It must save 0.15 hits against his own action, and `_safe_dash` has to allow it.
- It also replaces a walk out of something else's way; not a dash, the hold in her rage or the close escape.
## Simulation (187's closed loop: the real policy, recorded boss, simulated hero and saws; `runtime/analysis/302/{loop187,saws}.py`)
The simulated dash has the game's recharge (0.74 s) and immunity (0.24 s) here, not 187's 0.5 and 0.2. 26 fights, seeds 5000 to 5011, change in HP a fight, 95% over fights:

| | realistic saws: by saws (86.0) | all (113.3) | noisiest saws: by saws (103.5) | all (131.1) |
|---|---|---|---|---|
| landings in drawn things barred | -8.3 [-15.1, -1.9] | -7.1 [-13.7, -0.4] | -6.8 [-11.4, -2.2] | -6.7 [-11.3, -1.8] |
| drawn things ignored | -11.8 [-18.3, -5.4] | -11.0 [-18.4, -4.3] | -10.5 [-16.6, -5.0] | -11.2 [-17.6, -5.1] |
| **a price of 1.5 hits (merged)** | -10.5 [-17.2, -4.5] | -9.0 [-15.8, -2.4] | -9.2 [-13.8, -4.6] | -9.6 [-14.4, -4.8] |

Landed swings, lunge and lightning hits do not change clearly. The variant was chosen on these seeds; earlier runs of the barred one gave -1.3 and -9.7 on six other seeds each; the merged one, on three fresh seeds, -8.2 [-18.3, +2.6] of all HP. Holding back while a throw has no cloud (Antigravity's second finding) saved less in both (+1.9 and -8.5) and was left out. Her other attacks are simplified and a saw's push is not modelled, so no live saving is claimed.
## Live check
`runtime/analysis/302/chains.py LIVE..`: HP a throw (base 12.5) and the share in chains of four and more (base 0.44). Eight fights: pass at 0.25 or less and no more HP a throw; revert if lunges or lightning cost clearly more than before.
## Reviews
Both of `57e4626b`: merge after fixes.

Codex and Antigravity: the dash looked at nothing drawn and could land in a lightning circle or her lunge (30% of the simulated ones did); one loss read twice while time stood still counted as two; the walk after the dash was scored through walls; it was spent without a comparison with his own action; the simulated dash recharged too fast; tests that did not test it. All fixed. Kept: it may fire while a throw has no cloud (above).

Second round, of `7d3ca428`. Antigravity: merge; its own three fresh seeds gave -6.1 [-14.2, +2.0] of all HP with realistic saws and -12.7 [-23.3, -3.5] with the noisiest. Eight deliberate faults had passed the tests; each is caught now. The lead also stopped a second reading of one moment from hiding a loss (not reviewed again).

Grok, same commit: merge; the first round's faults are fixed. Four small points, left as they are because the simulation was run with them: the walk after the dash is not priced against drawn things (only the landings are; the other reflexes act at the next decision); one 13 HP loss (her lunge) counts as two saw hits read at once; a landing at 1.3 of the dash may lie outside the lightning's inset, as with the other reflex dashes; the walk-on is tried at two lengths only.

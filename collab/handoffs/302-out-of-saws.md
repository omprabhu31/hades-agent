# 302: a dash off a saw that rides along with him
Status: IN PROGRESS (in review)
Owner: Claude (lead)
## Goal
Fewer HP lost to Alecto's thrown saws (`HarpyWhipShot`, `HarpyWhipShotRage`), which cost 378 of the 467 HP her two fights in live123 took.
## What the logs show
- 14 fights (live112 to live123), 101 throws, 1,260 HP: 187's rule has halved the cost of a throw (12.5 HP, 24.0 before it). 552 of the 1,260 HP are chains of four hits and more, 0.2 s apart: a saw flies at 400 units/s against his 540 and reaches 230 units to the side, so one that comes from behind stays on him for up to 1.2 s while he walks ahead of it (`runtime/analysis/302/chains.py`).
- After a hit that is at least the third of a chain, 0.3 more hits followed within a second when he happened to dash within 0.15 s (10 cases), 1.4 when he did not although the dash was ready (25), 2.3 when it was not (10). After the second hit: 0.8 (10), 1.4 (16), 1.4 (10). Chance cases, not a trial (`dash2.py`, 11 fights).
- 187's steering weighs walks only.
## Change
- `agent/policy/alecto_saws.py`: `SawCloud.riding(now)`: two losses of a saw's size within 0.35 s, the last within 0.15 s. HP as the HUD draws it.
- `agent/policy/heuristic.py`, `_alecto_saw_dash`, called first in `_alecto_saw_walk` once the cloud is ready: then he dashes, if the dash is ready, the way the cloud expects the fewest hits (`SawCloud.landing`, 0.2 s of dash, then walking on; hits before 0.24 s pass), with 187's cost for straying from her, among the dashes `_safe_dash` allows. It also replaces a walk out of something else's way, not a dash, the hold in her rage or the close escape.
## Simulation (187's closed loop: the real policy, recorded boss, simulated hero and saws; `runtime/analysis/302/saws.py`)
26 fights, HP a fight, 95% over fights:

| Simulated saws, seeds | saws before | change | all HP | landed swings |
|---|---|---|---|---|
| realistic, 8; only in place of standing, swinging and approaches | 90.6 | -7.4 [-14.7, -1.0] | -8.3 [-16.6, -1.4] | +0.1 |
| realistic, 8; also in place of dodging walks (chosen) | 90.6 | -11.4 [-20.4, -3.4] | -12.0 [-22.8, -2.3] | +0.5 |
| noisiest, 4; as committed | 103.9 | -14.2 [-21.8, -7.5] | -14.5 [-22.1, -7.4] | +0.9 |

The variant was chosen on the first eight seeds. Single batches of one to four seeds on the 8 later fights gave between +10.5 and -24.5. The simulated dash recharges in 0.5 s (the policy itself waits 0.85 s) and her other attacks are simplified, so no live saving is claimed.
## Live check
`runtime/analysis/302/chains.py LIVE..`: HP a throw (base 12.5) and the share in chains of four and more (base 0.44). Eight fights: pass at 0.25 or less and no more HP a throw; revert if lunges or lightning cost clearly more than before.
## Reviews

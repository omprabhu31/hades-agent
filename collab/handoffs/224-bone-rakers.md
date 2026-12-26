# 224: keep out of a Bone-Raker's chain of strikes
Status: IN PROGRESS (built; to review)
Owner: Claude (lead)
## Goal
Fewer hits by the Bone-Rakers in Asphodel (`BloodlessNakedBerserker`, plain and elite): 527 HP in 83 hits in live107 to live111, the third most there.
## Context
- **The game** (`WeaponData.lua:2478`): one attack only, a pose of 0.5 s and six strikes, each turned to him.
- **Measured** (`runtime/analysis/222/chain.py`, `bers.py`, `bers2.py`, `bers3.py`; 125 chains in five sessions, 84 seen from their first pose): strikes at 0.50, 0.90, 1.25, 1.65, 2.00 and 2.40 s after the first pose starts. With each it comes 155 (median) to 220 units nearer in 0.3 s, so on average slower than he walks (540 a second). With him within 250 a strike hit 71 times of 121, from 300 on 2 of 171. 52 of the 125 chains hit him, 25 of them more than once.
- He stood in it: his median speed away from it was about 0 through the whole chain. The policy only knew the first pose, and spent the dash on it.
## The change (`agent/policy/heuristic.py`, `_raker_zones`)
- From the first drawn pose until the last strike, a circle of 350 round the Bone-Raker is a threat like a Lout's lane (201): he walks out, starts nothing in it and does not walk in. The circle moves with it while it is in the picture, and stays where he last saw it otherwise (hard rule 5).
- He dashes for it only if a strike comes in 0.07 to 0.24 s and a walk is too late. The old reflex on the first pose is skipped for it.
- Over when the chain is, when no pose or strike has shown for 0.55 s (stunned), or when it is dead.
## Checks
- **Model** (`runtime/analysis/224/sim.py`: the real policy, chains as measured, open floor, no lava, nothing else in the room; 20 to 40 fights). A plain model, not evidence about play: before, it is hit far more often than in the game.

| Bone-Rakers, decisions | Chains that hit, before | after | Hits a fight, before | after | Seconds, before | after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1, 0.1 s | 0.86 | 0.02 | 4.67 | 0.05 | 7.2 | 12.6 |
| 2, 0.1 s | 0.96 | 0.04 | 12.03 | 0.38 | 8.8 | 18.6 |
| 2, 0.15 s | 0.93 | 0.08 | 16.17 | 1.00 | 12.4 | 24.8 |
| 2, inputs 0.06 s later | 0.96 | 0.06 | 12.60 | 0.60 | 9.0 | 19.0 |

  Strikes 0.08 s earlier or later than he thinks: 0.04 and 0.05.
- With a circle of 300, 0.15 of the chains hit (two of them, 30 fights), with 400 0.03 and 10% longer fights.
- **Replay** (`replay.py`, live107, 108, 110 and 111, his moves as recorded): in the 0.6 s before 75 recorded hits he now mostly walks away in 50. In live107 and live111: 32 of 43, before 5. Swings there 401 instead of 433.
- Fights get longer in the model: he does not swing during a chain. In the game other enemies hit him meanwhile; only the live check can weigh that.
## Live check
Share of chains that hit (`bers.py`): 0.42 before. Over 40 chains: pass at 0.20 or less, revert at 0.42, or if Asphodel fights with Bone-Rakers get longer by a quarter without fewer HP lost in them.

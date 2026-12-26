# 224: keep out of a Bone-Raker's chain of strikes
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Goal
Fewer hits by the Bone-Rakers in Asphodel (`BloodlessNakedBerserker`, plain and elite): 527 HP in 83 hits in live107 to live111, the third most there.
## Context
- **The game** (`WeaponData.lua:2478`): one attack only, a pose of 0.5 s and six strikes, each turned to him.
- **Measured** (`runtime/analysis/222/chain.py`, `bers.py`, `bers2.py`, `bers3.py`; 125 chains in five sessions, 84 seen from their first pose): strikes at 0.50, 0.90, 1.25, 1.65, 2.00 and 2.40 s after the first pose starts. With each it comes 155 (median) to 220 units nearer in 0.3 s, so between two strikes about as fast as he walks (540 a second) and then it stands. With him within 250 a strike hit 71 times of 121, from 300 on 2 of 171. 52 of the 125 chains hit him, 25 of them more than once.
- He stood in it: his median speed away from it was about 0 through the whole chain. The policy only knew the first pose, and spent the dash on it.
## The change (`agent/policy/heuristic.py`, `_raker_zones`)
- From the first drawn pose until the last strike, a circle of 350 round the Bone-Raker is a threat like a Lout's lane (201): he walks out, starts nothing in it and does not walk in. The circle moves with it while it is in the picture, and stays where he last saw it otherwise (hard rule 5).
- He dashes for it only if a strike comes before a walk (or the next decision) can help, counting how far it follows him after each strike. The old reflex on the first pose is skipped for it.
- Over when the chain is, when no pose or strike has shown for 0.65 s in view (stunned), or when it fell before his eyes.
- **Other dangers first:** in lava the circles count for nothing; while he stands in a shot's lane or any other threat, only a strike about to come counts, and only as far as it reaches (250). He never steps into magma for a circle alone.
## Reviews (Codex and Antigravity, of `c31774f2`; both: merge after fixes)
- Fixed: whether an out-of-view Bone-Raker still had a row ended its circle (hard rule 5); the circles kept him in lava or in a bolt's way, or sent him into magma; a chain was dropped on coming back into view; a chain begun out of view was timed from when it was seen (now from its first strike, with a dash allowed at any moment until then); a strike could fall between two slow decisions; its pursuit was not counted; a restart within 0.5 s kept the old times; two without an id shared one chain. Each has a test but the last (the bridge always sends ids; without one the old reflex applies).
- Not changed: a chain first seen at its third or fourth pose is taken for the second. The next strike is right either way (0.1 s after each pose) and the 0.65 s rule ends it. Circles as far as 740 away count as near, as with the Louts: one dash can enter them.
- Recheck by Codex (of `3bd4b71e`: merge after fixes). Fixed, tested, not reviewed again: one begun out of view whose first strike he missed is timed from its next pose; the burning that lingers on dry ground no longer hides the circles. Left as they are: between a bolt and a Bone-Raker about to strike he may go along the bolt's lane instead of nearer to the strike; at 0.3 s decisions (three times his usual) between two of them 50 away a dash can end 0.09 s too early, 246 from each.
## Checks
- **Model** (`runtime/analysis/224/sim.py`: the real policy, chains as measured, open floor, no lava, nothing else in the room; 20 to 40 fights). A plain model, not evidence about play: before, it is hit far more often than in the game.

| Bone-Rakers, decisions | Chains that hit, before | after | Hits a fight, before | after | Seconds, before | after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1, 0.1 s | 0.86 | 0.00 | 4.67 | 0.00 | 7.2 | 12.6 |
| 2, 0.1 s | 0.96 | 0.01 | 12.03 | 0.10 | 8.8 | 20.3 |
| 2, 0.15 s | 0.93 | 0.03 | 16.17 | 0.30 | 12.4 | 25.6 |
| 2, inputs 0.06 s later | 0.96 | 0.03 | 12.60 | 0.20 | 9.0 | 19.5 |

- Before the review fixes, 0.15 of the chains hit with a circle of 300 (two of them, 30 fights), and with 400 0.03, with 10% longer fights.
- **Replay** (`replay.py`, live107 and live111, his moves as recorded): in the 0.6 s before 43 recorded hits he now mostly walks away in 32; before the change in 5. Swings there 396 instead of 433.
- Suite in two halves: 1,967 passed, 10 skipped, 1 xfailed and 1,972 passed; pyflakes clean.
- Fights get longer in the model: he does not swing during a chain. In the game other enemies hit him meanwhile; only the live check can weigh that.
## Live check
Share of chains that hit (`bers.py`): 0.42 before. Over 40 chains: pass at 0.20 or less, revert at 0.42, or if Asphodel fights with Bone-Rakers get longer by a quarter without fewer HP lost in them.

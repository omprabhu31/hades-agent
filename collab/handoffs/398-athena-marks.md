# 398: out of the marks of Athena as Theseus' god
Status: built by the lead, in review
Owner: Claude (lead)
## Goal
In C_Boss01 the hero leaves the ground marks of Athena as Theseus' god (`TheseusAthenaUpgradePassive`) before they strike, as he does Poseidon's since 354.
## Context
In live145's first attempt they took 228 HP in 24 hits (`runtime/analysis/398/`), one 10 HP blow at a time, while Theseus stood at 3% for some 40 s; the attempt went on into the Styx with 130 of 325 HP. Earlier: live124 202 HP in 23 hits, live130 104 in 11, live144 55 in 6. 342 has logged all gods' marks since then and kept every kind closed until its centre and the age at which it is drawn are measured; 354 did so for Poseidon.
## The gate of 342, for Athena
- **Launches, strikes and centres** (`gate.py`): live145 646 marks and 646 strikes, live144 136 and 136, all paired, 0.0 units apart. 17 fixed places in the arena, one salvo about every 6.2 s, its last mark about 1 s after its first.
- **Delay:** live145 0.739 s or more and 0.749 at most, 11 marks apart that were cleared together before their fuse; live144, with Theseus chilled, 0.739 to 0.846 s. 354's window (0.02 s before the fuse, 0.02 after it, 0.17 with a boon of Demeter) holds them all.
- **When the ring is drawn** (`crops.py`): live145's clip room_0036, aligned on the HUD's health number at two hits (79 to 69 and 69 to 62; the clip runs 2.70 s behind the wall clock of the log, both within a frame of 0.07 s). In 14 marks of three salvos the ring lies at the published centre; nothing shows up to 0.23 s, it is faint from 0.24 to 0.30 s, clear in all by 0.37 s. With one frame for the alignment: 0.45 s. Poseidon's rings come sooner (0.30).
## Change
`agent/env/lightning.py`: the kind enters `VISIBLE_AGE` with 0.45 s. Everything else is 354's rule. The rows pass the age and picture gates as Poseidon's do; that the 17 places are always the same is not used.
## Checks
Closed loop of 354 with the marks at their recorded places and times (`sim.py`, 38 salvos of live145 and 8 of live144; both bosses on their recorded paths), marks closed against open:

| Window after the salvo's start | Delay order to effect | Mark hits closed | open | Spin hits | Dashes | Swings and casts |
|---|---|---:|---:|---|---|---|
| 5 s | 0.04 s | 24 | 4 | 1, 1 | 37, 52 | 273, 259 |
| 5 s, drawn at 0.50 s | 0.04 s | 24 | 5 | 1, 2 | 37, 53 | 273, 257 |
| 2.2 s | 0.02 s | 27 | 4 | 0, 0 | 21, 33 | 118, 107 |
| 2.2 s | 0.08 s | 24 | 5 | 3, 3 | 21, 36 | 109, 98 |

Really hit in these salvos: 30. So the closed model is near the truth, and about five of six hits would go. Not shown: whether Theseus lives longer for the lost swings, and what a dash spent here costs against a spear thrown (the model counts only his spin).
## Live check
Hits by `TheseusAthenaUpgradePassive` a salvo (`cut.py`, `gate.py`, `$TMPDIR/hits.py`): base 30 in 46. After 30 salvos: pass at 8 hits or fewer, revert at 18 or more. Also his spin and spear hits in those fights: revert if they are more than twice live145's (6 hits by `TheseusSpearSpinAthena` in 38 salvos).

# 398: out of the marks of Athena as Theseus' god
Status: built by the lead, reviewed by a Claude session (merge after fixes, taken); second review by another Claude session (merge after fixes, taken)
Owner: Claude (lead)
## Goal
In C_Boss01 the hero leaves the ground marks of Athena as Theseus' god (`TheseusAthenaUpgradePassive`) before they strike, as he does Poseidon's since 354.
## Context
In live145's first attempt they took 220 HP of his drawn health in 24 hits (`runtime/analysis/398/`), one 10 HP blow at a time, while Theseus stood at 3% for some 40 s; the attempt went on into the Styx with 130 of 325 HP. Earlier: live124 202 HP in 23 hits, live130 104 in 11, live144 55 in 6. 342 has logged all gods' marks since then and kept every kind closed until its centre and the age at which it is drawn are measured; 354 did so for Poseidon.
## The gate of 342, for Athena
- **Launches, strikes and centres** (`gate.py`): live145 646 marks and 646 strikes, live144 136 and 136, all paired, 0.0 units apart. 17 fixed places in the arena, one salvo about every 6.2 s, its last mark about 1 s after its first.
- **Delay:** live145 0.730 to 0.749 s, 11 marks apart that were cleared together before their fuse, when a Death Defiance took hold; live144, with Theseus chilled, 0.739 to 0.846 s. 354's window (0.02 s before the fuse, 0.02 after it, 0.17 with a boon of Demeter) holds them, but for one strike that came 0.0203 s before the fuse.
- **When the ring is drawn** (`crops.py`): live145's clip room_0036, aligned on the HUD's health number at two hits (79 to 69 and 69 to 62; the clip runs 2.70 s behind the wall clock of the log, both within a frame of 0.07 s). In 14 marks of three salvos the ring lies at the published centre; nothing shows up to 0.23 s, it is faint from 0.24 to 0.30 s and clear in all by 0.42 s (0.398, 0.406 and 0.415 in the three rows on the mosaic and beside the wreath, whose frames before, at 0.33 to 0.35, show it faint; the first version read 0.37 and took 0.45). With one frame of 0.07 s for the alignment: 0.485, so 0.50 s. 342b had read 14 of Athena's marks in live117, live120 and live124: clear by 0.405 s, candidate age 0.55 s with 0.12 s of alignment. The ages agree; here the alignment is tighter: two HUD changes agree within a frame, and the strikes' flashes of all 14 marks fall within a frame of their logged times (`review-claude/strike.png`). Poseidon's rings come sooner (0.30).
## Change
`agent/env/lightning.py`: the kind enters `VISIBLE_AGE` with 0.50 s. Everything else is 354's rule. The rows pass the age and picture gates as Poseidon's do; that the 17 places are always the same is not used.
## Checks
Closed loop of 354 with the marks at their recorded places and times (`sim.py`, 38 salvos of live145 and 8 of live144; Theseus on his recorded path; Asterius was dead in all 46 salvos), marks closed against open:

| Window after the salvo's start | Order to effect | Mark hits closed | open | Spin hits | Dashes | Swings and casts |
|---|---|---:|---:|---|---|---|
| 5 s | 0.02 s | 27 | 6 | 2, 2 | 37, 49 | 279, 265 |
| 5 s | 0.04 s | 24 | 5 | 1, 2 | 37, 53 | 273, 257 |
| 5 s | 0.08 s | 24 | 7 | 8, 6 | 39, 51 | 253, 237 |

Really hit in these salvos: 30. So the closed model is near the truth, and about three of four hits would go. The model's spin hits are 1 to 8 where the record has 4, so it says little about the spin. He can run into a mark that is not drawn yet: that is the price of going by what shows. Not shown: whether Theseus lives longer for the lost swings, and what a dash spent here costs against a spear thrown (the model counts only his spin).
## Live check
Hits by `TheseusAthenaUpgradePassive` a salvo (`cut.py`, `gate.py`, `hits.py` in `runtime/analysis/398/`): base 30 in 46. After 30 salvos: pass at 10 hits or fewer, revert at 18 or more; from 11 to 17: 30 more salvos, then the same marks a salvo decide. Count the salvos with Asterius alive on their own and look at each of his hits there: no record has one. As in 354: no spear, spin or Asterius' hit within 0.5 s of a dash or walk out of a mark that began clear of that attack; look at each, revert at three. Base from her first salvo to 6.3 s after the last: 8 hits by `TheseusSpearSpinAthena` and none by the thrown spear in 46 salvos; revert at 11 in 30. Between a salvo's first launch and 1.9 s after it the base is none, by spin or spear: any hit there is new.

## Second review
The age holds also for Theseus slowed by Chill (live144, eight marks: seven readable by 0.41 to 0.49 s, one under a wreath faint at 0.43 and clear at 0.50 s, `review-claude2/slowzoom.png`). Taken: Asterius' absence from the record, the spin's base, 771 strikes (782 marks, eleven cleared early), the HP, the rule between the marks.

# 297: A dash out of the bite of the Hydra's side heads
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Goal
Fewer hits by the bite (`HydraSnap`, 5 HP each) of the side heads in B_Boss01: 50 hits, 232 HP in live116 to live120, in fights that cost about 107 HP each.
## Finding (live116 to live120, `runtime/analysis/297/`)
- `HydraBite` (WeaponData.lua) is the pull-back, 0.8 s long, and chains into `HydraSnap`. The fire cue the policy sees is its start; the jaws close 0.78 to 0.81 s later in 56 of 62 cases (at most 0.90).
- `cue.py`: of 62 bites with the hero before the head 0.45 s after the cue, 45 hit. He stood there and swung on.
- The same cue opens darts, spits and summons. What tells a bite is drawn: the head pulls back from him. `pull.py`: 85 of 87 bites within 350 units by more than 30 units after 0.1 s, 5 of 64 other attacks. (184 found the same for the side Slammer and used it only there.)
- From then to the snap the head neither moves nor turns, in all of them.
- live121, not used for any of this: 10 of 10 such bites hit, all 0.79 or 0.80 s after the cue.
## Changes (`agent/policy/heuristic.py`)
- `_HydraHead.cue` and `.snap`: every side head's cue that does not follow a drawn pose or another cue within 1 s is measured 0.08 s later; pulled back by 30 or more, the jaws close at the cue + 0.8 s.
- `_hydra_threats`: from 0.23 s before that the ground before the head (50 behind it to 380 ahead, 150 to each side) is a threat, and he may dash. Until then he swings on.
- Only what is drawn is used: the cue, the head's place and its facing.
## Replay (`replay.py`, open loop on the recorded path; protected means 0.05 to 0.29 s after the dash's decision)
- live118 and live120: 14 of 19 bites that hit are met by a protected dash (none before). Dashes 156 before, 174 now; 30 are new, 1 of them answers no bite.
- live121, not used for the constants: 8 of 12 (1 before), dashes 74 to 80, 12 new, 1 of them for no bite.
- The dashes that go (12 and 6) are mostly those that came just after a bite had hit him.
## Live check
Hits a bite with him before the head 0.45 s after the cue (`cue.py`): base 48 of 77 up to 380 before it, live116 to live120. After 20 such bites pass at a quarter or less; revert at two thirds or more, or if the Hydra costs more HP a fight than the 107 before.
## Reviews
Both of `6be5d5a1`.

Antigravity: merge after fixes. Done by the lead, tested, not re-reviewed: the head lunges, so the ground in question reaches 380 before it (it was 300, and 4 of 53 hits came from further off);
no dash after the snap, when it protects too late (8 of the 32 new dashes of live118 and live120 did, now 1 of 30); the head's place before the cue may be 0.25 s old, not 0.5; the replay counts only dashes that protect him.

Grok: merge after fixes. Done by the lead, tested, not re-reviewed: a Wavemaker's bite asks for the pull past which 184's roar test no longer takes it for a roar (20 of 40 other cues in live121 lay between the two); the reach as above.
Left: in two hits of live116 the dash was still recharging or had no landing clear of lava, and he cannot walk out in 0.23 s; a bite that follows another cue of the same head within 1 s is not told apart.

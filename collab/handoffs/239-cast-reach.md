# 239: cast from farther away across lava
Status: DONE (not merged: no gain; the code stays on the local branch fix/239-cast-reach)
Owner: Claude (lead)
## Finding
He casts from 550 at most, one number for every cast. In Asphodel he then walks for a minute or stands on a bank with a stone in hand while an enemy hovers over the lava 550 to 850 away: 31 to 108 s a session (live108 to live112), and in live113's B_Combat05 three elite Spreaders took 307 s and 312 HP, mostly from 500 to 800 away.
The plain stone and those of Artemis, Poseidon and Zeus home in and reach 1,000 to 1,100. Hits by distance, live104 to live113 (`runtime/analysis/235/casts.py`):

| Cast | 600 to 700 | 700 to 800 | 800 to 900 |
|---|---|---|---|
| plain | 25 of 31 | 8 of 8 | 4 of 4 |
| Artemis | 16 of 18 | 10 of 11 | 2 of 4 |
| Poseidon | 13 of 16 | 4 of 4 | 4 of 4 |
| Zeus | 13 of 17 | 3 of 3 | 2 of 4 |

These counts include every cast from there, also over dry ground and above the later cap of 850. Together 104 of 124 (0.84); from 900 up 0.36 to 0.73 in the sessions counted before (Poseidon 3 of 3). Few of these were shot across lava on purpose, so the rate there may differ.
## The change
In `_choose_combat`, after every dodge: with a stone, a target across lava and out of the usual reach, he casts at it, or at the nearest other enemy across lava, from up to 850 (`cast_far`; 0 turns it off). The enemy must be in the picture itself, in line and hittable; not a Witch, Bomber, Numbskull or Brimstone. Only with a visible boon tray that holds no other cast boon and none of the duos that change the stone.
The walk to a bank still aims for the usual 550 (440 with Crush Shot), so no route changes; the cast costs him a stand of 0.62 s.
## Reviews of the first version (Codex, Grok: both merge after fixes)
It judged "in the picture" by the last picture, also while the camera moved; it rooted him with a bolt or a wave on its way; it dropped a crossing under way; without a stone thrown it pressed for ever; it also cast at the Hydra's side heads and in the mini-bosses' rooms, and with unknown lines of sight. All fixed by moving it to the end of the decision, beside the opening cast of 178, which checks all of that already.
## Result
- The first version changed 156 of 34,581 decisions of live113, but mostly at enemies whose centre was not in the picture at that moment. The fixed one changes 14.
- Of 236 decisions of live113 with a stone and an enemy 550 to 850 off across lava, 13 were free for a cast; in the others the enemy was out of the picture (92 at least), without a clear line, or he was dodging.
- Room model (`runtime/analysis/239/room.py`, not evidence of play), seven recorded visits, 112 paired fights: 3.1 far casts a fight; time 106.9 to 105.3 s (change -1.7, 95% -6.4 to +3.0), hits taken 4.8 to 5.2 (+0.4, -0.4 to +1.1), stones thrown the same (19.9 and 19.8): a far cast only replaces a nearer one.
- So it is left out. Suite on the branch: 900, 1,126 (10 skipped, 1 xfailed), 1,248 and 1,091 passed; pyflakes clean.

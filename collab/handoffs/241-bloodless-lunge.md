# 241: the plain Bloodless's lunge, and wind-ups begun anew in the pose
Status: MERGED (2026-12-26), waiting for a live check
Owner: Claude (lead)
## Finding
`BloodlessMelee` (units `BloodlessNaked`, `BloodlessNakedElite`, Asphodel) hit him 42 times in live107 to live113; it cost 231 HP in live111 to live113 and 132 in live113 alone, there more than any attack in Asphodel but the Spreaders' and Ares' trial. 38 of 356 wind-ups were joined to a hit.
In most of the 27 hits looked at one by one he had left its reach in time, by a dash or a walk to 350 to 580 units, and had come back, or begun a swing, when the drawn pose ended: the pose ends about when it fires, 0.52 s after its start, and the blow comes after that. It is the fault of 201, 224, 225 and 229 once more.
## Measured (`runtime/analysis/241/lane.py`, `geo.py`, `naked.py`)
- 230 of 330 fired poses kept their facing and fired 0.52 to 0.55 s after the start (one at 0.05 s). In the other 100 it turned while the same pose stayed drawn, mostly after 0.5 to 0.8 s, and fired 0.56 s after the last turn (median; 0.49 to 0.68 s from p5 to p95): it begins its wind-up anew, and `ago` runs on. The first version of this handoff said that it never turns; both reviewers (Grok, Antigravity) showed that it does, and that the first version was worse than nothing in the second half of those poses. All 330 fired within 0.06 s of the last row with the pose.
- The same holds for the other lunges (live109 to live113): 58 of 396 fired Lout wind-ups turned and fired 0.65 s after it (0.66 without a turn), 21 of 805 of the Numbskulls'. Also HeavyMelee: 66 of 228 (0.67 s after the turn, 0.54 without); it has no lane yet (next handoff). Two of 14 slams of the shield Shades (242).
- After the shot it goes 57, 122, 174 and 214 units in 0.05, 0.10, 0.15 and 0.20 s (medians), 216 at 0.15 s in the 90th percentile. The blow lasts 0.15 s (`Fuse`, EnemyProjectiles.sjson); its box rides on the unit, from 20 behind to 200 ahead, 60 to 90 to each side.
- 18 of 56 lunges with him within 90 of the line hit, 1 of 9 at 90 to 120, none of 102 farther off.
## The change (`agent/policy/heuristic.py`)
Both units join the Louts' and Numbskulls' lanes (`_LUNGES`): line of the drawn facing, 90 to each side and his own half width, from 20 behind to 450 ahead, fires after 0.52 s, stays 0.20 s longer. While the lane stands, the general wind-up reflex leaves them to it, as with the Louts.

For all lunges with a lane (Louts, Numbskulls, plain Bloodless): a turn of over 3 degrees in the pose starts the lane anew from where the unit stands and faces, and no lane ends before the drawn pose has.
## Checks
- Model on eight recorded Asphodel rooms with the real maps, bank pulses and decision times (`241/room.py`, not evidence of play), 30% of the wind-ups begun anew and the real health (310, elites 250 armour), three Bloodless, 96 paired fights: 4.72 hits a fight on main, 2.33 with the first version, **0.64** now (-4.08 against main, 95% -4.85 to -3.32); 27.9, 20.1 and 21.0 s; 15.3, 5.6 and 5.7 dashes; 0.01 s in lava each time. All fights cleared.
- Louts on open floor (`201/sim.py` with `LONG=.2`: a fifth of the wind-ups begun anew), three of them, 60 fights: 3.83 to 0.65 hits with decisions every 0.105 s, 3.95 to 0.45 with 0.15 s; 25.2 to 29.3 s and 31.0 to 36.4 s. Without such wind-ups nothing changes (0.48 to 0.47, 0.35 to 0.38).
- Replay against the parent commit: 535 of 34,162 decisions of live112 differ (410 in Asphodel, 125 in Tartarus) and 794 of 34,581 of live113 (483, 305, 6 outside fights).
- `tests/test_bloodless_lunge.py`, `tests/test_lout_lane.py`; suite 903, 1,139 (10 skipped, 1 xfailed), 1,247 and 1,055 passed; pyflakes clean.
## Live check
120 wind-ups of plain Bloodless with him within 500 at the start (`naked.py`; base 42 hits in 325): pass at 0.05 of them hit or less, revert at 0.12 or more, or if lava entries a minute rise by half. Report those begun anew apart (base 16 hits in 106). Louts: 201's check again, 100 wind-ups at 0.10 hit or less.
## Left as it is
A pose that vanishes within 0.3 s counts as broken off; 4 of 263 fired all the same (Antigravity). `BloodlessNakedSuperElite` (the Extreme Measures of the Pact) has no lane.
Four of the 100 turned by less than 3 degrees, so their lane keeps its line and is only held (Grok). A wind-up that ends within 0.3 s of a turn counts as broken off: 1 of 58 fired all the same (Antigravity). A lane would stand for as long as a pose stayed drawn after the shot; that happened in none of the recordings.

# 259: Trials of the Gods in Asphodel and Elysium
Status: DONE (live check open)
Owner: Claude (lead)
## Finding
A Trial of the Gods gives one boon more than an ordinary boon room, and the god who was not chosen attacks him until its foes are dead. The door choice had it at 64, just below a boon (68), whatever it cost.

- HP lost to the spurned god alone (`info.heroDamage`, live110 to live116, five Trials, all in Asphodel or Elysium): 16, 163, 110, 127, 130.
- The rooms behind doors in Elysium since live090 (`runtime/analysis/258/doors.py`): Trials 174 HP in the mean (4 visits, 1 death); Hearts 86 (25), Hammers 85 (20), Hermes 69 (9), Poms 56 (12). In Asphodel 124 (2), in Tartarus 78 (1). Few Trials, so the means are rough; the spurned god's share is measured directly.
- In every room with a Trial door (live110 to live116) (20 with a choice made, 22 by Grok's count) there was another one, mostly a shop, gold or a Pom (`trialdoors.py`).
## The change (`agent/macro/rules.py`)
In Asphodel and Elysium a Trial counts 28 instead of 64: below a shop (38), gold (42) and a Pom (49, or 29 without an attack boon), above gems, keys and Darkness, which do nothing for the attempt. With no Death Defiance left it falls below Darkness, Nectar, keys and gems, and at half health or less below every known reward (never under 1): there the 110 to 163 HP can end the run. Tartarus stays as it was: one visit is no evidence.
## Not done
The choice of the god whose anger is easier to dodge. Ares and Dionysus did the damage; Artemis 16.
## Review (Antigravity and Grok: both merge after fixes)
Grok's points taken by the lead, tested, not re-reviewed: half health counts as low here (a mini-boss's boon scores 23 there, a Trial 28), no tie with gems, the test's Trial stands nearer so that a tie fails.
Taken: the floor, the Pom without an attack boon, tests for low health and no Death Defiance, the wording of the live check. Not changed: a mini-boss's gold in Asphodel can still rank below a Trial (its own penalty), which is meant. Boon rooms in Elysium cost 124 HP in the mean (22 visits, mini-bosses included), so the comparison above leaves them out. `live_scorecard.py`'s old shop rule uses the new score too; it is only a comparison.
## Live check
No Trial entered in Asphodel or Elysium with a shop, gold, Pom, Hermes, Hammer, Heart or boon door without a mini-boss lit beside it (`trialdoors.py`). Revert if he reaches Elysium with clearly fewer boons than before over three sessions.
